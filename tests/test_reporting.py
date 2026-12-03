from datetime import date, timedelta
from pathlib import Path

import pytest

from app.importer import HEADER, import_csv
from app.reporting import report

SAMPLE = (Path(__file__).resolve().parent.parent / "samples" / "trailside_campaigns.csv").read_bytes()


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAILSIDE_DB", str(tmp_path / "test.db"))


def load(days, spend, revenue, purchases, campaign="c"):
    """Import one campaign with the same values on each day offset from Nov 2."""
    lines = [",".join(HEADER)]
    for offset in days:
        day = date(2026, 11, 2) + timedelta(offset)
        lines.append(f"{day},Meta Ads,a,{campaign},N,USD,{spend},100,10,{purchases},{revenue}")
    import_csv("\n".join(lines).encode())


def rules(result):
    return [(a["rule"], a["campaign_id"]) for a in result["alerts"]]


def test_sample_answer_sheet():
    import_csv(SAMPLE)
    result = report()
    assert result["periods"]["current"] == ("2026-11-09", "2026-11-15")
    assert result["periods"]["previous"] == ("2026-11-02", "2026-11-08")
    now = result["totals"]["current"]
    assert (now["spend_cents"], now["revenue_cents"], now["purchases"]) == (342500, 1140000, 114)
    assert round(now["roas"], 2) == 3.33
    assert round(now["cpa_cents"] / 100, 2) == 30.04
    assert now["days"] == 7
    assert result["totals"]["previous"]["spend_cents"] == 299000
    assert round(result["totals"]["change"]["spend_cents"], 2) == 14.55


def test_sample_alerts():
    import_csv(SAMPLE)
    result = report()
    assert rules(result) == [("roas_decline", "meta-prospecting"),
                             ("spend_no_purchases", "google-shopping-test")]
    decline, no_sales = result["alerts"]
    assert decline["current"]["roas"] == 2.0 and decline["previous"]["roas"] == 3.0
    assert round(decline["change"]["roas"], 1) == -33.3
    assert no_sales["current"]["spend_cents"] == 17500
    assert no_sales["current"]["purchases"] == 0
    assert no_sales["change"]["purchases"] == -100
    assert decline["id"] == "roas_decline:Meta Ads:ts-meta-001:meta-prospecting:2026-11-15"
    assert [a["id"] for a in report()["alerts"]] == [a["id"] for a in result["alerts"]]


def test_platform_filter():
    import_csv(SAMPLE)
    result = report(platform="Meta Ads")
    now = result["totals"]["current"]
    assert (now["spend_cents"], now["revenue_cents"]) == (290000, 860000)
    assert {c["platform"] for c in result["campaigns"]} == {"Meta Ads"}
    assert rules(result) == [("roas_decline", "meta-prospecting")]


def test_empty_database():
    result = report()
    assert result["periods"] is None
    assert result["campaigns"] == [] and result["alerts"] == []


def test_missing_previous_week_and_zero_purchases():
    load(range(5), "30.00", "0.00", 0)
    result = report()
    now = result["totals"]["current"]
    assert now["cpa_cents"] is None and now["days"] == 5
    assert result["totals"]["previous"]["roas"] is None
    assert set(result["totals"]["change"].values()) == {None}
    assert rules(result) == [("spend_no_purchases", "c")]


def two_weeks(previous_revenue, current_revenue, spend="40.00", days=range(14)):
    load([d for d in days if d < 7], spend, previous_revenue, 1)
    load([d for d in days if d >= 7], spend, current_revenue, 1)


@pytest.mark.parametrize("current_revenue,fires", [("80.00", True), ("80.01", False)])
def test_roas_decline_boundary_is_20_percent(current_revenue, fires):
    two_weeks("100.00", current_revenue)
    assert bool(report()["alerts"]) is fires


@pytest.mark.parametrize("kwargs", [
    {"days": [d for d in range(14) if d != 3]},   # previous week incomplete
    {"days": [d for d in range(14) if d != 10]},  # current week incomplete
    {"spend": "35.00"},                           # $245 a week, under $250
])
def test_roas_decline_needs_full_weeks_and_spend(kwargs):
    two_weeks("100.00", "10.00", **kwargs)
    assert report(end="2026-11-15")["alerts"] == []


def test_zero_previous_roas_does_not_fire():
    two_weeks("0.00", "0.00")
    assert report()["alerts"] == []


@pytest.mark.parametrize("spend,fires", [("100.00", True), ("99.99", False)])
def test_no_purchase_threshold(spend, fires):
    load([0], spend, "0.00", 0)
    assert bool(report()["alerts"]) is fires


def test_end_date_selects_window():
    import_csv(SAMPLE)
    result = report(end="2026-11-08")
    assert result["totals"]["current"]["spend_cents"] == 299000
    assert result["totals"]["previous"]["days"] == 0
    assert result["alerts"] == []


def test_campaign_only_in_one_week_still_listed():
    load([0], "10.00", "20.00", 1, campaign="old")
    load([7], "10.00", "20.00", 1, campaign="new")
    by_id = {c["campaign_id"]: c for c in report()["campaigns"]}
    assert by_id["old"]["current"]["days"] == 0
    assert by_id["old"]["change"]["spend_cents"] is None
    assert by_id["new"]["previous"]["days"] == 0


def test_finding_ids_do_not_collide_on_colons():
    rows = [f"2026-11-02,Meta Ads,{account},{campaign},N,USD,100.00,100,10,0,0.00"
            for account, campaign in (("x:y", "z"), ("x", "y:z"))]
    import_csv("\n".join([",".join(HEADER), *rows]).encode())
    assert len({a["id"] for a in report()["alerts"]}) == 2


@pytest.mark.parametrize("end", ["0001-01-05", "nonsense"])
def test_bad_end_date_raises_value_error(end):
    import_csv(SAMPLE)
    with pytest.raises(ValueError):
        report(end=end)


def test_only_prospecting_click_rate_drops():
    import_csv(SAMPLE)
    rates = {c["campaign_id"]: (round(c["previous"]["ctr"], 2), round(c["current"]["ctr"], 2))
             for c in report()["campaigns"]}
    assert rates.pop("meta-prospecting") == (2.0, 1.4)
    assert set(rates.values()) == {(2.0, 2.0)}


def test_click_rate_is_none_without_impressions():
    row = "2026-11-02,Meta Ads,a,c,N,USD,0.00,0,0,0,0.00"
    import_csv(f"{','.join(HEADER)}\n{row}".encode())
    assert report()["campaigns"][0]["current"]["ctr"] is None
