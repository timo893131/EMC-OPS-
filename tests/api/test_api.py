from __future__ import annotations

from fastapi.testclient import TestClient

HDR = "frequency_hz,level,unit,detector,polarization,height_cm,azimuth_deg\n"
META = b"""run_id: UP-1
product: Upload Demo
build: EVT
test_type: CE
standard: CISPR 32
class: B
date: 2026-12-01
"""


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["database"]["runs"] >= 21
    assert body["limit_tables"] == 5


def test_list_and_get_runs(client: TestClient) -> None:
    runs = client.get("/runs").json()
    assert {"AUR-EVT-RE", "AUR-EVT-RE-R1"} <= {r["run_id"] for r in runs}
    ce = client.get("/runs", params={"test_type": "ce"}).json()
    assert ce and all(r["test_type"] == "CE" for r in ce)
    r = client.get("/runs/AUR-EVT-RE").json()
    assert len(r["source_sha256"]) == 64 and r["tool_version"]
    assert client.get("/runs/NOPE").status_code == 404


def test_analysis(client: TestClient) -> None:
    a = client.get("/runs/AUR-EVT-RE/analysis").json()
    assert a["verdict"] == "FAIL" and a["min_margin_db"] == -3.7
    assert len(a["worst"]) == 10 and a["worst"][0]["kind"] == "final"
    assert "需以正式標準核對" in a["limit_table"]["verify_notice"]
    n = client.get("/runs/AUR-DVT-RE/analysis", params={"top_n": 3}).json()
    assert n["verdict"] == "NEEDS_QP" and len(n["worst"]) == 3
    assert n["needs_final_measurement"][0]["limit_detector"] == "QP"
    g = client.get("/runs/AUR-PVT-RE/analysis", params={"guard_band_db": 1}).json()
    assert g["verdict"] == "PASS"
    assert client.get("/runs/AUR-PVT-RE/analysis", params={"guard_band_db": -1}).status_code == 422


def test_harmonics(client: TestClient) -> None:
    h = client.get("/runs/AUR-EVT-RE/harmonics").json()
    assert h["speculative"] is True
    first = h["hints"][0]["candidates"]
    assert first[0]["clock"] == "USB2 PLL ref" and first[0]["order"] == 1
    assert all(c["clock"] != "DC-DC VCORE switching" for c in first)  # CE-only clock
    one = client.get("/runs/AUR-EVT-RE/harmonics", params={"freq_hz": 336e6}).json()
    assert one["hints"][0]["candidates"][0]["order"] == 7


def test_compare(client: TestClient) -> None:
    r = client.get("/compare", params={"before": "AUR-EVT-RE", "after": "AUR-EVT-RE-R1"})
    c = r.json()
    assert c["before_min_margin_db"] == -3.7 and c["after_min_margin_db"] == 2.57
    assert c["worst_margin_change_db"] == 6.27 and c["deltas"] is None
    assert "-3.70 dB -> +2.57 dB" in c["summary"]
    d = client.get(
        "/compare",
        params={"before": "AUR-EVT-RE", "after": "AUR-EVT-RE-R1", "include_deltas": True},
    ).json()
    assert len(d["deltas"]) == d["aligned_points"] > 9000
    bad = client.get("/compare", params={"before": "AUR-EVT-RE", "after": "AUR-EVT-CE"})
    assert bad.status_code == 400 and "different limit tables" in bad.json()["detail"]


def test_trend(client: TestClient) -> None:
    t = client.get("/trend", params={"product": "Borealis-M2 Server Node"}).json()
    re = next(s for s in t if s["test_type"] == "RE")
    assert [p["build"] for p in re["points"]] == ["EVT", "DVT", "PVT"]
    margins = [p["min_margin_db"] for p in re["points"]]
    assert margins == sorted(margins)


def test_reports(client: TestClient) -> None:
    h = client.get("/runs/AUR-EVT-RE/report.html")
    assert h.status_code == 200 and "<svg" in h.text and "SHA-256" in h.text
    p = client.get("/runs/AUR-EVT-RE/report.pdf")
    assert p.content.startswith(b"%PDF") and p.headers["content-type"] == "application/pdf"
    x = client.get("/runs/AUR-EVT-RE/peaks.xlsx")
    assert x.content[:2] == b"PK"
    cp = client.get(
        "/compare/report.pdf", params={"before": "AUR-EVT-RE", "after": "AUR-EVT-RE-R1"}
    )
    assert cp.content.startswith(b"%PDF")
    ch = client.get(
        "/compare/report.html", params={"before": "AUR-EVT-RE", "after": "AUR-EVT-RE-R1"}
    )
    assert "Rework verification" in ch.text


def test_upload_with_yaml_and_form_override(client: TestClient) -> None:
    csv = (HDR + "150000,50,dBuV,QP,L1,,\n150000,40,dBuV,AV,L1,,\n").encode()
    r = client.post(
        "/runs",
        files={"scan": ("../../etc/scan.csv", csv), "meta": ("meta.yaml", META)},
        data={"notes": "via form"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["run_id"] == "UP-1" and body["notes"] == "via form"
    assert body["source_filename"] == "scan.csv"  # directory part stripped
    assert client.get("/runs/UP-1/analysis").json()["verdict"] == "PASS"
    dup = client.post("/runs", files={"scan": ("scan.csv", csv), "meta": ("m.yaml", META)})
    assert dup.status_code == 409


def test_upload_form_fields_only(client: TestClient) -> None:
    csv = (HDR + "30000000,45,dBuV/m,QP,H,100,0\n").encode()
    r = client.post(
        "/runs",
        files={"scan": ("x.csv", csv)},
        data={
            "run_id": "UP-2",
            "product": "P",
            "build": "EVT",
            "test_type": "RE",
            "standard": "CISPR 32",
            "class": "B",
            "distance_m": "3",
            "date": "2026-12-02",
        },
    )
    assert r.status_code == 201, r.text
    assert client.get("/runs/UP-2/analysis").json()["verdict"] == "FAIL"


def test_upload_validation_errors(client: TestClient) -> None:
    meta = META.replace(b"UP-1", b"UP-3")
    bad = (HDR + "150000,50,dBuV,QP,L1,,\nabc,50,dBuV,QP,L1,,\n").encode()
    r = client.post("/runs", files={"scan": ("x.csv", bad), "meta": ("m.yaml", meta)})
    assert r.status_code == 422
    assert r.json()["errors"] == [
        {"row": 3, "column": "frequency_hz", "reason": "not a number: 'abc'"}
    ]


def test_upload_rejections(client: TestClient) -> None:
    ok = (HDR + "150000,50,dBuV,QP,L1,,\n").encode()
    assert (
        client.post("/runs", files={"scan": ("x.exe", ok), "meta": ("m.yaml", META)}).status_code
        == 415
    )
    assert (
        client.post("/runs", files={"scan": ("x.csv", ok), "meta": ("m.json", META)}).status_code
        == 415
    )
    big = HDR.encode() + b"0" * (1024 * 1024 + 10)
    assert (
        client.post("/runs", files={"scan": ("x.csv", big), "meta": ("m.yaml", META)}).status_code
        == 413
    )
    assert client.post("/runs", files={"scan": ("x.csv", ok)}).status_code == 422  # no metadata
    assert (
        client.post(
            "/runs", files={"scan": ("x.csv", ok), "meta": ("m.yaml", b"[1, 2]")}
        ).status_code
        == 422
    )
    assert (
        client.post("/runs", files={"scan": ("x.csv", ok), "meta": ("m.yaml", b"a: [")}).status_code
        == 422
    )
    no_table = META.replace(b"UP-1", b"UP-9").replace(b"CISPR 32", b"EN 55011")
    assert (
        client.post(
            "/runs", files={"scan": ("x.csv", ok), "meta": ("m.yaml", no_table)}
        ).status_code
        == 404
    )


def test_cases(client: TestClient) -> None:
    assert len(client.get("/cases").json()) >= 12
    hits = client.get("/cases/search", params={"q": "USB3 2.4GHz"}).json()
    assert hits[0]["case"]["case_id"] == "CASE-004"
    r = client.post(
        "/cases",
        json={
            "title": "Test case",
            "symptom": "zzzunique peak",
            "test_type": "RE",
            "freq_hz_list": [1e8],
        },
    )
    assert r.status_code == 201 and r.json()["case_id"].startswith("CASE-")
    assert client.get("/cases/search", params={"q": "zzzunique"}).json()[0]["case"]["title"] == (
        "Test case"
    )
    assert (
        client.post("/cases", json={"title": "x", "symptom": "y", "test_type": "XX"}).status_code
        == 422
    )
    r = client.post(
        "/cases",
        json={
            "title": "Zh case",
            "symptom": "qqqpeak",
            "test_type": "CE",
            "summary_zh": "測試摘要甲乙",
        },
    )
    assert r.status_code == 201 and r.json()["summary_zh"] == "測試摘要甲乙"
    assert client.get("/cases/search", params={"q": "測試摘要甲乙"}).json()[0]["case"]["title"] == (
        "Zh case"
    )


def test_openapi(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for p in [
        "/runs",
        "/runs/{run_id}",
        "/runs/{run_id}/analysis",
        "/compare",
        "/runs/{run_id}/harmonics",
        "/cases",
        "/cases/search",
        "/ask",
        "/health",
    ]:
        assert p in paths


def test_empty_db_health(empty_client: TestClient) -> None:
    assert empty_client.get("/health").json()["database"]["runs"] == 0
    assert "尚無資料" in empty_client.get("/").text


def test_ask(client: TestClient) -> None:
    r = client.post("/ask", json={"question": "展頻時脈對 QP 與 PK 讀值的影響"})
    assert r.status_code == 200
    body = r.json()
    assert not body["refused"] and body["citations"]
    assert body["citations"][0]["source"] == "notes/spread-spectrum.md"
    assert body["generator"] == "extractive" and body["mode"] in {"bm25", "hybrid"}
    no = client.post("/ask", json={"question": "How do I bake a chocolate cake?"}).json()
    assert no["refused"] and no["answer"] == "資料庫中找不到依據" and no["citations"] == []
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.get("/health").json()["index"]["status"] == "ready"
