from __future__ import annotations

from decimal import Decimal

import pytest

from emc_labops.importers import (
    ImportValidationError,
    get_importer,
    import_bytes,
    registry,
)

HEADER = "frequency_hz,level,unit,detector,polarization,height_cm,azimuth_deg"


def _csv(*rows: str, header: str = HEADER) -> bytes:
    return ("\n".join([header, *rows]) + "\n").encode()


def _errors(data: bytes, name: str = "x.csv") -> list[tuple[int, str]]:
    with pytest.raises(ImportValidationError) as ei:
        import_bytes(name, data)
    return [(e.row, e.column) for e in ei.value.errors]


def test_valid_csv_with_optional_columns() -> None:
    res = import_bytes(
        "run.csv",
        _csv(
            "30000000,31.5,dBuV/m,PK,H,100,0,120000,0",
            "30100000,32,dBuV/m,PK,H,,,120000,",
            header=HEADER + ",rbw_hz,correction_db",
        ),
    )
    assert res.importer == "standard_csv" and len(res.points) == 2
    assert res.points[0].level == Decimal("31.5") and res.points[0].rbw_hz == 120000
    assert res.points[1].height_cm is None
    assert len(res.sha256) == 64


def test_bom_and_registry() -> None:
    res = import_bytes("run.csv", b"\xef\xbb\xbf" + _csv("150000,50,dBuV,QP,L1,,"))
    assert res.points[0].polarization == "L1"
    assert {"standard_csv", "sim_instrument"} <= set(registry())
    with pytest.raises(LookupError):
        get_importer("nope")


@pytest.mark.parametrize(
    ("row", "column"),
    [
        ("abc,31,dBuV/m,PK,H,,", "frequency_hz"),
        ("30000000,,dBuV/m,PK,H,,", "level"),
        ("30000000,31,dBm,PK,H,,", "unit"),
        ("30000000,31,dBuV/m,RMS,H,,", "detector"),
        ("30000000,31,dBuV/m,PK,X,,", "polarization"),
        ("30000000,31,dBuV/m,PK,H,5000,", "height_cm"),
        ("30000000,31,dBuV/m,PK,H,,400", "azimuth_deg"),
        ("1000,31,dBuV/m,PK,H,,", "frequency_hz"),
        ("30000000,500,dBuV/m,PK,H,,", "level"),
        ("30000000,inf,dBuV/m,PK,H,,", "level"),
        ("30000000,31,dBuV/m,PK,H,,,extra", "*"),
    ],
)
def test_row_errors_report_row_and_column(row: str, column: str) -> None:
    assert _errors(_csv("29000000,30,dBuV/m,PK,V,,", row)) == [(3, column)]


def test_non_increasing_and_unit_mix_all_reported() -> None:
    errs = _errors(
        _csv(
            "30000000,30,dBuV/m,PK,H,,",
            "30000000,30,dBuV/m,PK,H,,",  # not increasing
            "29000000,30,dBuV/m,PK,V,,",  # other trace: fine
            "31000000,30,dBuV,PK,H,,",  # unit mismatch
        )
    )
    assert errs == [(3, "frequency_hz"), (5, "unit")]


def test_missing_and_unknown_columns() -> None:
    assert _errors(_csv("1,2", header="frequency_hz,level")) == [
        (1, "unit,detector,polarization,height_cm,azimuth_deg")
    ]
    assert _errors(_csv("30000000,30,dBuV/m,PK,H,,,1", header=HEADER + ",foo"))[0] == (1, "foo")


def test_empty_file_and_message() -> None:
    with pytest.raises(ImportValidationError, match="no data rows"):
        import_bytes("x.csv", _csv())


def test_many_errors_truncated_message() -> None:
    rows = [f"{30_000_000 + i},bad,dBuV/m,PK,H,," for i in range(80)]
    with pytest.raises(ImportValidationError) as ei:
        import_bytes("x.csv", _csv(*rows))
    assert len(ei.value.errors) == 50
    assert "more" in str(ei.value)


def test_unrecognised_and_non_utf8() -> None:
    assert _errors(b"hello,world\n1,2\n", "x.bin") == [(1, "*")]
    assert _errors(b"\xff\xfe\x00", "x.csv") == [(0, "*")]


SIM = """Type;SIM-EMI-RX;
Version;1.0;
Unit;dBuV;
Trace;1;
Detector;QP;
Polarization;L1;
RBW;9000;Hz
Values;2;
150000;50.1;
200000;48.0;
"""


def test_sim_instrument_ok_and_detect_by_content() -> None:
    res = import_bytes("trace.txt", SIM.encode())
    assert res.importer == "sim_instrument"
    assert [p.level for p in res.points] == [Decimal("50.1"), Decimal("48.0")]
    assert res.points[0].rbw_hz == 9000
    # wrong extension still detected by content sniffing
    assert import_bytes("trace.csv", SIM.encode()).importer == "sim_instrument"
    assert import_bytes("t.bin", SIM.encode(), importer="sim_instrument").points


@pytest.mark.parametrize(
    ("text", "column"),
    [
        (SIM.replace("Values;2;", "Values;3;"), "Values"),
        (SIM.replace("Unit;dBuV;", "Unit;V;"), "Unit"),
        (SIM.replace("Version;1.0;", "Bogus;1;"), "Bogus"),
        (SIM.replace("200000;48.0;", "200000"), "frequency;level"),
        (SIM.replace("200000;48.0;", "x;48.0;"), "frequency"),
        (SIM.replace("Unit;dBuV;\n", ""), "Unit/Detector"),
    ],
)
def test_sim_instrument_errors(text: str, column: str) -> None:
    errs = _errors(text.encode(), "t.dat")
    assert column in [c for _, c in errs]
