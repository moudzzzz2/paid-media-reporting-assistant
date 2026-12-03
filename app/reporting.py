"""Metrics, comparisons and alerts. Dashboard and report writer both call report()."""
import sqlite3
from datetime import date, timedelta
from urllib.parse import quote

from app import database

ROAS_MIN_SPEND_CENTS = 250_00  # each week
NO_PURCHASE_MIN_SPEND_CENTS = 100_00
SUMS = ("spend_cents", "revenue_cents", "purchases")


def _metrics(rows):
    """Period totals; ratios come from the totals, never from averaged daily values."""
    spend, revenue, purchases = (sum(row[name] for row in rows) for name in SUMS)
    impressions, clicks = (sum(row[name] for row in rows) for name in ("impressions", "clicks"))
    return {
        "ctr": clicks / impressions * 100 if impressions else None,
        "spend_cents": spend,
        "revenue_cents": revenue,
        "purchases": purchases,
        "roas": revenue / spend if spend else None,
        "cpa_cents": spend / purchases if purchases else None,
        "days": len({row["date"] for row in rows}),
    }


def _compare(current_rows, previous_rows):
    current, previous = _metrics(current_rows), _metrics(previous_rows)
    change = {}
    for name in (*SUMS, "roas", "cpa_cents"):
        now, before = current[name], previous[name]
        missing = not current["days"] or now is None or not before
        change[name] = None if missing else (now - before) / before * 100
    return {"current": current, "previous": previous, "change": change}


def _alerts(campaign, end):
    now, before = campaign["current"], campaign["previous"]
    fired = []
    if (now["days"] == before["days"] == 7
            and min(now["spend_cents"], before["spend_cents"]) >= ROAS_MIN_SPEND_CENTS
            and before["revenue_cents"] > 0
            # current ROAS <= 80% of previous, in integers so exactly 20% counts
            and now["revenue_cents"] * before["spend_cents"] * 5
            <= before["revenue_cents"] * now["spend_cents"] * 4):
        fired.append("roas_decline")
    if now["spend_cents"] >= NO_PURCHASE_MIN_SPEND_CENTS and now["purchases"] == 0:
        fired.append("spend_no_purchases")
    key = (campaign["platform"], campaign["account_id"], campaign["campaign_id"])
    # parts are escaped so a ":" inside an ID cannot make two findings collide
    return [{"id": ":".join(quote(part, safe=" ") for part in (rule, *key, end)), "rule": rule, **campaign} for rule in fired]


def report(end=None, platform=None):
    """Compare the 7 days ending on `end` (default: latest imported date) with the 7 before.

    `end` is YYYY-MM-DD; a bad value raises ValueError. Money is in cents.
    None means "not computable" and should be shown as a dash.
    """
    with database.connect() as conn:
        conn.row_factory = sqlite3.Row
        end = end or conn.execute("SELECT MAX(date) FROM campaign_daily").fetchone()[0]
        if end is None:
            return {"periods": None, "platform": platform, "totals": _compare([], []),
                    "campaigns": [], "alerts": []}
        last = date.fromisoformat(end)
        end = last.isoformat()
        try:
            start, previous_end, previous_start = [
                (last - timedelta(days)).isoformat() for days in (6, 7, 13)]
        except OverflowError:
            raise ValueError("end date is too early") from None
        rows = conn.execute(
            "SELECT * FROM campaign_daily WHERE date BETWEEN ? AND ? "
            "AND (? IS NULL OR platform = ?) ORDER BY date",
            (previous_start, end, platform, platform)).fetchall()

    def split(subset):
        return _compare([r for r in subset if r["date"] >= start],
                        [r for r in subset if r["date"] < start])

    grouped = {}
    for row in rows:
        grouped.setdefault((row["platform"], row["account_id"], row["campaign_id"]), []).append(row)
    campaigns = [
        {"platform": key[0], "account_id": key[1], "campaign_id": key[2],
         "campaign_name": group[-1]["campaign_name"],  # latest name wins
         **split(group)}
        for key, group in grouped.items()]
    campaigns.sort(key=lambda c: c["current"]["spend_cents"], reverse=True)
    alerts = [alert for campaign in campaigns for alert in _alerts(campaign, end)]
    alerts.sort(key=lambda a: a["rule"])
    return {"periods": {"current": (start, end), "previous": (previous_start, previous_end)},
            "platform": platform, "totals": split(rows), "campaigns": campaigns,
            "alerts": alerts}


# Display formatting, shared by the dashboard and the report writer. None renders as a dash.
DASH = "—"
RULE_LABELS = {"roas_decline": "ROAS decline", "spend_no_purchases": "Spend without purchases"}


def money(cents):
    if cents is None:
        return DASH
    cents = round(cents)
    return f"${cents // 100:,}" if cents % 100 == 0 else f"${cents / 100:,.2f}"


def ratio(value):
    return DASH if value is None else f"{value:.2f}×"


def rate(value):
    return DASH if value is None else f"{value:.2f}%"


def count(value):
    return DASH if value is None else f"{value:,}"


def percent(value):
    return DASH if value is None else f"{value:+.1f}%"


def date_range(period):
    first, last = (date.fromisoformat(day) for day in period)
    return f"{first:%b} {first.day} – {last:%b} {last.day}, {last.year}"


def display_name(name):
    # one line only: a name must not be able to add lines or headings to a report
    return " ".join(name.replace(" · ", " ").split())


def alert_text(alert):
    name, now, before = display_name(alert["campaign_name"]), alert["current"], alert["previous"]
    if alert["rule"] == "spend_no_purchases":
        partial = f" ({now['days']} of 7 days imported)" if now["days"] < 7 else ""
        return (f"{name} spent {money(now['spend_cents'])} with zero platform-reported "
                f"purchases{partial}.")

    def moved(field, show, up, down):
        old, new = before[field], now[field]
        if old == new:
            return f"held at {show(new)}"
        return f"{up if new > old else down} from {show(old)} to {show(new)}"

    return (f"{name} ROAS fell from {ratio(before['roas'])} to {ratio(now['roas'])}. "
            f"Spend {moved('spend_cents', money, 'increased', 'decreased')} while purchases "
            f"{moved('purchases', count, 'rose', 'fell')}.")
