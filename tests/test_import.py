from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import database
from app.importer import HEADER, ImportFailed, import_csv
from app.main import app

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
SAMPLE = (SAMPLES / "trailside_campaigns.csv").read_bytes()
GOOD = "2026-11-02,Meta Ads,a,c,Name,USD,1.00,100,2,1,100.00"


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAILSIDE_DB", str(tmp_path / "test.db"))


def totals():
    with database.connect() as conn:
        return tuple(conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(spend_cents), 0) FROM campaign_daily").fetchone())


def csv_bytes(*lines, header=",".join(HEADER)):
    return "\n".join((header, *lines)).encode()


def with_field(name, value):
    fields = GOOD.split(",")
    fields[HEADER.index(name)] = value
    return ",".join(fields)


def test_reimport_and_correction():
    assert import_csv(SAMPLE) == {"added": 56, "updated": 0, "identical": 0}
    assert import_csv(SAMPLE) == {"added": 0, "updated": 0, "identical": 56}
    rows, spend = totals()
    assert spend == (2990 + 3425) * 100
    result = import_csv((SAMPLES / "corrected_row.csv").read_bytes())
    assert result == {"added": 0, "updated": 1, "identical": 0}
    assert totals() == (rows, spend + 1000)


def test_invalid_file_changes_nothing():
    import_csv(SAMPLE)
    before = totals()
    with pytest.raises(ImportFailed) as failure:
        import_csv((SAMPLES / "invalid.csv").read_bytes())
    assert failure.value.errors == ['Line 3: spend must be a number; received "abc"']
    assert totals() == before


@pytest.mark.parametrize("field,value", [
    ("date", "2026-13-01"), ("date", "20261102"), ("platform", "TikTok"),
    ("account_id", ""), ("campaign_id", "  "), ("currency", "EUR"),
    ("spend", "-1"), ("spend", "NaN"), ("spend", "1.005"), ("spend", "1e30"),
    ("revenue", "Infinity"), ("impressions", "1.5"), ("clicks", "-2"),
    ("purchases", ""), ("purchases", "9" * 30),
])
def test_rejects_bad_values(field, value):
    with pytest.raises(ImportFailed) as failure:
        import_csv(csv_bytes(with_field(field, value)))
    assert failure.value.errors[0].startswith(f"Line 2: {field} ")
    assert totals() == (0, 0)


def test_duplicate_key_names_both_lines():
    with pytest.raises(ImportFailed) as failure:
        import_csv(csv_bytes(GOOD, with_field("spend", "2.00")))
    assert "Line 3" in failure.value.errors[0] and "line 2" in failure.value.errors[0]


@pytest.mark.parametrize("data", [
    b"", csv_bytes(), b"\xff\xfe\x00", csv_bytes(GOOD, header="date,platform"),
    csv_bytes(GOOD + ",extra"), csv_bytes("2026-11-02,Meta Ads"),
    csv_bytes('"unclosed'),
])
def test_rejects_bad_files(data):
    with pytest.raises(ImportFailed):
        import_csv(data)


def test_trims_spaces_and_accepts_bom():
    spaced = " , ".join(GOOD.split(","))
    assert import_csv(b"\xef\xbb\xbf" + csv_bytes(spaced))["added"] == 1
    assert import_csv(csv_bytes(GOOD))["identical"] == 1


def test_web_flow():
    client = TestClient(app)
    assert "Load Trailside sample" in client.get("/").text
    assert "56 added" in client.post("/load-sample").text
    assert "56 identical" in client.post("/load-sample").text
    bad = client.post("/upload", files={"file": ("x.csv", (SAMPLES / "invalid.csv").read_bytes())})
    assert bad.status_code == 422
    assert "received &#34;abc&#34;" in bad.text
    assert "56 rows stored" in bad.text
    assert client.get("/sample.csv").content == SAMPLE


def test_upload_guards():
    client = TestClient(app)
    files = {"file": ("x.csv", SAMPLE)}
    assert client.post("/upload", files=files,
                       headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/upload", files={"file": ("x.csv", b"a" * 5_000_001)}).status_code == 422
    assert totals() == (0, 0)


def errors_for(data):
    with pytest.raises(ImportFailed) as failure:
        import_csv(data)
    return failure.value.errors


def test_long_decimal_is_not_rounded():
    errors = errors_for(csv_bytes(with_field("spend", "999." + "9" * 29)))
    assert errors[0].startswith("Line 2: spend cannot have more than 2 decimal places")
    assert totals() == (0, 0)


def test_oversized_amount_says_too_large():
    errors = errors_for(csv_bytes(with_field("spend", "1000000000000")))
    assert errors[0].startswith("Line 2: spend is too large")


def test_multiline_record_reports_first_line():
    record = '2026-11-02,Meta Ads,a,c,"Fall\nSale",USD,abc,100,2,1,1.00'
    assert errors_for(csv_bytes(record))[0].startswith("Line 2: spend ")


def test_space_before_quoted_field():
    assert import_csv(csv_bytes(with_field("campaign_name", ' "Fall, Sale"')))["added"] == 1
    with database.connect() as conn:
        assert conn.execute("SELECT campaign_name FROM campaign_daily").fetchone()[0] == "Fall, Sale"
