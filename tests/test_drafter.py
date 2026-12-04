import json
from html import unescape
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import drafter
from app.importer import HEADER, import_csv
from app.main import app
from app.reporting import report

SAMPLE = (Path(__file__).resolve().parent.parent / "samples" / "trailside_campaigns.csv").read_bytes()
client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAILSIDE_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


def model_returns(monkeypatch, checks):
    """Replace the network call; checks is a list of (finding_id, text) or an exception."""
    def fake(payload):
        if isinstance(checks, Exception):
            raise checks
        return drafter.Checks(next_checks=[
            drafter.Check(finding_id=i, suggested_check=text) for i, text in checks])
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(drafter, "_call_model", fake)


def sample(**filters):
    import_csv(SAMPLE)
    return report(**filters)


def test_rule_based_sample_report():
    text, mode = drafter.draft(sample())
    assert mode == "rule-based"
    for expected in (
        "Trailside spent $3,425 this week, up $435, while platform-reported revenue fell by "
        "$500 to $11,400. Meta Prospecting accounted for $400 of the additional spend and "
        "recorded $1,000 less revenue. Meta Retargeting gained $700 in revenue on the same spend.",
        "- Review the Meta Prospecting breakdown by creative and placement to see where "
        "purchases declined.",
        "- Check purchase tracking and search-term relevance for Google Shopping Test, which "
        "spent $175 with zero recorded purchases.",
        "Nov 9 – Nov 15, 2026", "All platforms",
    ):
        assert expected in text, expected


def test_meta_filter_contains_only_meta():
    text, _ = drafter.draft(sample(platform="Meta Ads"))
    assert "$2,900" in text and "$8,600" in text
    assert "Google" not in text and "$3,425" not in text


def test_uneventful_week():
    row = "2026-11-15,Meta Ads,a,c,N,USD,5.00,100,2,1,100.00"
    import_csv(f"{','.join(HEADER)}\n{row}".encode())
    text, _ = drafter.draft(report())
    assert "No campaigns met the configured alert thresholds" in text
    assert "1 of 7 days" in text and "$5" in text
    assert "Trailside" not in text


def test_payload_matches_filters():
    payload = drafter.findings_payload(sample(platform="Google Ads"))
    assert [f["rule"] for f in payload] == ["spend_no_purchases"]
    assert payload[0]["finding_id"].startswith("spend_no_purchases:Google Ads:")
    assert payload[0]["period"] == ["2026-11-09", "2026-11-15"]


def test_ai_orders_dedupes_and_ignores_unknown_ids(monkeypatch):
    data = sample()
    roas, none = (a["id"] for a in data["alerts"])
    model_returns(monkeypatch, [
        (none, "Is the purchase event still firing?"), ("made-up", "Ignore me?"),
        (none, "Duplicate?"), (roas, "Did one creative stop converting?")])
    text, mode = drafter.draft(data, use_ai=True)
    assert mode == "AI"
    assert text.index("Is the purchase event") < text.index("Did one creative")
    assert "Ignore me" not in text and "Duplicate" not in text
    assert "Meta Prospecting ROAS fell from 3.00× to 2.00×" in text


def test_ai_skipped_finding_gets_preset_check(monkeypatch):
    data = sample()
    model_returns(monkeypatch, [(data["alerts"][0]["id"], "Did one creative stop converting?")])
    text, mode = drafter.draft(data, use_ai=True)
    assert mode == "AI" and "Check purchase tracking" in text


@pytest.mark.parametrize("checks", [
    TimeoutError("slow"), ValueError("bad json"), [],
    [("made-up", "Unknown id only?")],
])
def test_ai_failure_falls_back(monkeypatch, checks):
    model_returns(monkeypatch, checks)
    text, mode = drafter.draft(sample(), use_ai=True)
    assert mode == "rule-based (AI unavailable)"
    assert "Review the Meta Prospecting breakdown" in text


@pytest.mark.parametrize("bad", ["Revenue fell $9,999, why?", "Is CTR down 40%?", "x" * 301, ""])
def test_ai_text_with_figures_or_junk_is_rejected(monkeypatch, bad):
    data = sample()
    model_returns(monkeypatch, [(data["alerts"][0]["id"], bad)])
    assert drafter.draft(data, use_ai=True)[1] == "rule-based (AI unavailable)"


def test_report_page_and_export():
    import_csv(SAMPLE)
    page = unescape(client.get("/report?end=2026-11-15&platform=Meta+Ads").text)
    assert "Rule-based mode" in page and "<textarea" in page
    assert "Draft with AI</button>" not in page  # no key configured
    response = client.post("/report/export",
                           data={"end": "2026-11-15", "text": "My edit\r\nsecond line"})
    assert response.status_code == 200
    assert response.headers["content-disposition"] == \
        'attachment; filename="trailside-week-ending-2026-11-15.md"'
    assert response.text == "My edit\nsecond line"


def test_report_ai_button_and_fallback(monkeypatch):
    import_csv(SAMPLE)
    model_returns(monkeypatch, TimeoutError("down"))
    assert "Draft with AI</button>" in client.get("/report").text
    page = client.post("/report/ai", data={"end": "2026-11-15", "platform": ""}).text
    assert "AI unavailable" in page and "<textarea" in page


@pytest.mark.parametrize("path,data", [
    ("/report/export", {"end": '2026-11-15"\r\nX: y', "text": "a"}),
    ("/report/ai", {"end": "nonsense", "platform": ""}),
])
def test_report_posts_validate_input(path, data):
    import_csv(SAMPLE)
    assert client.post(path, data=data).status_code == 400
    assert client.post(path, data=data, headers={"origin": "https://evil.example"}).status_code == 403


def two_week_rows(campaigns):
    """campaigns: (name, previous (spend, revenue), current (spend, revenue)), one day each week."""
    lines = [",".join(HEADER)]
    for index, (name, before, now) in enumerate(campaigns):
        for day, (spend, revenue) in (("2026-11-08", before), ("2026-11-15", now)):
            lines.append(f'{day},Meta Ads,a,c{index},"{name}",USD,{spend},100,2,0,{revenue}')
    import_csv("\n".join(lines).encode())
    return report()


def test_share_of_additional_spend_never_exceeds_total_increase():
    data = two_week_rows([("Alpha", (100, 1000), (600, 500)), ("Beta", (500, 100), (300, 100))])
    text, _ = drafter.draft(data)
    assert "of the additional spend" not in text
    assert "Alpha spent $500 more and recorded $500 less revenue." in text


def test_campaign_name_cannot_add_report_lines():
    data = two_week_rows([("Sale  2026\n## Approved", (0, 0), (200, 0))])
    text, _ = drafter.draft(data)
    assert "\n## Approved" not in text
    assert "Sale 2026 ## Approved" in text


def test_numeric_campaign_name_does_not_let_model_figures_through(monkeypatch):
    data = two_week_rows([("40%", (0, 0), (200, 0))])
    model_returns(monkeypatch, [(data["alerts"][0]["id"], "Did conversion drop 40%?")])
    assert drafter.draft(data, use_ai=True)[1] == "rule-based (AI unavailable)"


def test_committed_example_report_is_current():
    example = Path(__file__).resolve().parent.parent / "samples" / "example_report.md"
    assert example.read_text(encoding="utf-8") == drafter.draft(sample())[0]


def fake_openrouter(monkeypatch, reply, stop_reason="end_turn"):
    seen = {}

    def client(**kwargs):
        seen["client"] = kwargs

        def create(**request):
            seen["request"] = request
            return SimpleNamespace(stop_reason=stop_reason,
                                   content=[SimpleNamespace(type="text", text=reply)])
        return SimpleNamespace(messages=SimpleNamespace(create=create))

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-be-sent")
    monkeypatch.setattr(drafter.anthropic, "Anthropic", client)
    return seen


@pytest.mark.parametrize("wrap", ["{}", "```json\n{}\n```"])
def test_openrouter_request_and_reply(monkeypatch, wrap):
    data = sample()
    body = json.dumps({"next_checks": [
        {"finding_id": data["alerts"][0]["id"], "suggested_check": "Did one creative stall?"}]})
    seen = fake_openrouter(monkeypatch, wrap.format(body))
    text, mode = drafter.draft(data, use_ai=True)
    assert mode == "AI" and "Did one creative stall?" in text
    assert seen["client"]["base_url"] == "https://openrouter.ai/api"
    assert seen["client"]["auth_token"] == "test-not-a-real-key"
    assert seen["client"]["api_key"] is None  # the Anthropic key never goes to OpenRouter
    assert seen["request"]["model"] == "google/gemini-3.5-flash-lite"
    assert "betas" not in seen["request"]


@pytest.mark.parametrize("reply,stop", [
    ("not json", "end_turn"), ('{"other": 1}', "end_turn"), ('{"next_checks": []}', "max_tokens")])
def test_openrouter_bad_reply_falls_back(monkeypatch, reply, stop):
    fake_openrouter(monkeypatch, reply, stop)
    assert drafter.draft(sample(), use_ai=True)[1] == "rule-based (AI unavailable)"


def test_provider_name_is_shown_before_sending(monkeypatch):
    import_csv(SAMPLE)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-not-a-real-key")
    assert "to OpenRouter" in client.get("/report").text


def test_report_prints_click_rates():
    text, _ = drafter.draft(sample())
    assert "- CTR: 1.63% (previous 2.00%)" in text
    assert "- Meta Prospecting CTR: 1.40% (previous 2.00%)" in text
    assert "- Google Shopping Test CTR: 2.00% (previous 2.00%)" in text
