from __future__ import annotations

from fastapi.testclient import TestClient


def test_pages_render(client: TestClient) -> None:
    for url, needle in [
        ("/", "AUR-EVT-RE"),
        ("/ui/runs/AUR-EVT-RE", "Plotly.newPlot"),
        ("/ui/runs/AUR-DVT-RE", "NEEDS_QP"),
        ("/ui/compare", "改善前"),
        ("/ui/compare?before=AUR-EVT-RE&after=AUR-EVT-RE-R1", "-3.70 dB → +2.57 dB"),
        ("/ui/compare?before=AUR-EVT-RE&after=AUR-EVT-CE", "different limit tables"),
        ("/ui/dashboard", "Worst margin by build"),
        ("/ui/cases", "CASE-001"),
        ("/ui/cases?q=snubber", "CASE-003"),
        ("/ui/ask?q=USB3 2.4 GHz", "CASE-004"),
        ("/ui/ask?q=展頻時脈的原理", "notes/spread-spectrum.md"),
        ("/ui/ask?q=qwertyuiop", "資料庫中找不到依據"),
        ("/ui/upload", "上傳並分析"),
        ("/?test_type=CE", "CIR-EVT-CE"),
    ]:
        r = client.get(url)
        assert needle in r.text, url


def test_plotly_served_locally(client: TestClient) -> None:
    r = client.get("/static/plotly.min.js")
    assert r.status_code == 200 and len(r.content) > 1_000_000
    assert client.get("/static/style.css").status_code == 200


def test_upload_page_flow(client: TestClient) -> None:
    csv = (
        b"frequency_hz,level,unit,detector,polarization,height_cm,azimuth_deg\n"
        b"150000,50,dBuV,QP,L1,,\n"
    )
    form = {
        "run_id": "WEB-1",
        "product": "Web",
        "build": "EVT",
        "test_type": "CE",
        "standard": "CISPR 32",
        "class": "B",
        "date": "2026-12-03",
    }
    r = client.post("/ui/upload", files={"scan": ("w.csv", csv)}, data=form, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/ui/runs/WEB-1"
    again = client.post("/ui/upload", files={"scan": ("w.csv", csv)}, data=form)
    assert again.status_code == 409 and "already exists" in again.text
    bad = client.post(
        "/ui/upload",
        files={"scan": ("w.csv", csv + b"x,1,dBuV,QP,L1,,\n")},
        data={**form, "run_id": "WEB-2"},
    )
    assert bad.status_code == 422 and "frequency_hz" in bad.text
    ext = client.post("/ui/upload", files={"scan": ("w.exe", csv)}, data=form)
    assert ext.status_code == 415


def test_case_form(client: TestClient) -> None:
    r = client.post(
        "/ui/cases/new",
        data={
            "title": "Form case",
            "symptom": "s",
            "test_type": "CE",
            "freqs_mhz": "0.4, 1.2",
            "result_delta_db": "3.5",
            "tags": "a, b",
        },
        follow_redirects=True,
    )
    assert "Form case" in r.text and "已新增" in r.text
    bad = client.post("/ui/cases/new", data={"title": "", "symptom": "s", "test_type": "CE"})
    assert "新增失敗" in bad.text
