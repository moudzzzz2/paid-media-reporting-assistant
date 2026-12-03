"""Write the simulated Trailside sample files. Deterministic: reruns are identical."""
import csv
from datetime import date, timedelta
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
HEADER = ("date,platform,account_id,campaign_id,campaign_name,currency,"
          "spend,impressions,clicks,purchases,revenue").split(",")
WEEKS = (date(2026, 11, 2), date(2026, 11, 9))  # previous, current

# platform, account_id, campaign_id, name, then (spend USD, purchases) per week
CAMPAIGNS = (
    ("Meta Ads", "ts-meta-001", "meta-prospecting", "Meta · Prospecting", (1800, 54), (2200, 44)),
    ("Meta Ads", "ts-meta-001", "meta-retargeting", "Meta · Retargeting", (700, 35), (700, 42)),
    ("Google Ads", "ts-google-001", "google-brand-search", "Google · Brand Search", (350, 28), (350, 28)),
    ("Google Ads", "ts-google-001", "google-shopping-test", "Google · Shopping Test", (140, 2), (175, 0)),
)


# (impressions per dollar, clicks per 1,000 impressions); the same everywhere except
# current-week Prospecting, which gets a higher CPM and a lower click rate to investigate.
TRAFFIC = (80, 20)
TRAFFIC_OVERRIDES = {("meta-prospecting", 1): (70, 14)}


def split(total):
    """Seven whole-number shares; the remainder goes on the last day."""
    share = total // 7
    return [share] * 6 + [total - share * 6]


def money(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def build_rows():
    rows = []
    for week, start in enumerate(WEEKS):
        for platform, account, campaign, name, *weekly in CAMPAIGNS:
            spend, purchases = weekly[week]
            per_dollar, per_thousand = TRAFFIC_OVERRIDES.get((campaign, week), TRAFFIC)
            for day, (cents, bought) in enumerate(zip(split(spend * 100), split(purchases))):
                impressions = cents * per_dollar // 100
                rows.append(dict(zip(HEADER, (
                    (start + timedelta(day)).isoformat(), platform, account, campaign, name, "USD",
                    money(cents), impressions, impressions * per_thousand // 1000,
                    bought, money(bought * 100 * 100),  # $100 per purchase
                ))))
    return rows


def write(name, rows):
    with open(SAMPLES / name, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def add_dollars(row, dollars):
    cents = int(row["spend"].replace(".", "")) + dollars * 100
    return {**row, "spend": money(cents)}


if __name__ == "__main__":
    rows = build_rows()
    SAMPLES.mkdir(exist_ok=True)
    write("trailside_campaigns.csv", rows)
    write("corrected_row.csv", [add_dollars(rows[-1], 10)])
    # Row 1 is valid but changed, so a partial import would show up in the totals.
    write("invalid.csv", [add_dollars(rows[0], 5), {**rows[1], "spend": "abc"}])
