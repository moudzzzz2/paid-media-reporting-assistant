from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.importer import HEADER, import_csv
from app.main import app

SAMPLE = (Path(__file__).resolve().parent.parent / "samples" / "trailside_campaigns.csv").read_bytes()
client = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAILSIDE_DB", str(tmp_path / "test.db"))


def get(url, status=200):
    response = client.get(url)
    assert response.status_code == status
    return " ".join(unescape(response.text).split())


def test_sample_dashboard():
    import_csv(SAMPLE)
    page = get("/dashboard")
    for text in ("$3,425", "Previous $2,990", "+14.5%", "3.33×", "$30.04", "114",
                 "$11,400", "Platform-reported", "Nov 9 – Nov 15, 2026", "Nov 2 – Nov 8, 2026",
                 "7 of 7 days",
                 "<th>CTR</th>", "1.40%", "was 2.00%",
                 "Meta Prospecting ROAS fell from 3.00× to 2.00×. Spend increased from $1,800 "
                 "to $2,200 while purchases fell from 54 to 44.",
                 "Google Shopping Test spent $175 with zero platform-reported purchases.",
                 'href="#campaign-1"', 'id="campaign-1"',
                 "/report?end=2026-11-15&platform="):
        assert text in page, text


def test_filters_carry_through():
    import_csv(SAMPLE)
    page = get("/dashboard?end=2026-11-15&platform=Meta+Ads")
    assert "$2,900" in page and "$8,600" in page
    assert "Shopping Test" not in page
    assert "/report?end=2026-11-15&platform=Meta+Ads" in page
    report_page = get("/report?end=2026-11-15&platform=Meta+Ads")
    assert "Meta Ads" in report_page and "Nov 9 – Nov 15, 2026" in report_page


def test_empty_database():
    assert "No data yet" in get("/dashboard")
    assert "No data yet" in get("/report")


def test_partial_week_and_dashes():
    row = "2026-11-02,Meta Ads,a,c,<script>x</script>,USD,5.00,100,2,0,0.00"
    import_csv(f"{','.join(HEADER)}\n{row}".encode())
    response = client.get("/dashboard")
    assert "<script>x" not in response.text
    page = " ".join(unescape(response.text).split())
    assert "1 of 7 days" in page
    assert "Previous — · —" in page
    assert "No campaigns met the alert thresholds" in page


@pytest.mark.parametrize("query", ["end=nonsense", "end=0001-01-02", "platform=TikTok"])
def test_bad_filters(query):
    import_csv(SAMPLE)
    assert "Check the filters" in get(f"/dashboard?{query}", 400)
    get(f"/report?{query}", 400)


def test_blank_filters_use_defaults():
    import_csv(SAMPLE)
    assert "$3,425" in get("/dashboard?end=&platform=")
