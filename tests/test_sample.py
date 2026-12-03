import csv
import subprocess
import sys
import unittest
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ("date,platform,account_id,campaign_id,campaign_name,currency,"
          "spend,impressions,clicks,purchases,revenue").split(",")
KEY = ("platform", "account_id", "campaign_id", "date")

# Answer sheet: (campaign, week) -> (spend, revenue, purchases)
EXPECTED = {
    ("Meta · Prospecting", "previous"): (1800, 5400, 54),
    ("Meta · Prospecting", "current"): (2200, 4400, 44),
    ("Meta · Retargeting", "previous"): (700, 3500, 35),
    ("Meta · Retargeting", "current"): (700, 4200, 42),
    ("Google · Brand Search", "previous"): (350, 2800, 28),
    ("Google · Brand Search", "current"): (350, 2800, 28),
    ("Google · Shopping Test", "previous"): (140, 200, 2),
    ("Google · Shopping Test", "current"): (175, 0, 0),
}


def read(name):
    with open(ROOT / "samples" / name, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def key(row):
    return tuple(row[k] for k in KEY)


class SampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_sample.py")], check=True)
        cls.header, cls.rows = read("trailside_campaigns.csv")

    def test_shape(self):
        self.assertEqual(self.header, HEADER)
        self.assertEqual(len(self.rows), 56)
        self.assertEqual(len({key(r) for r in self.rows}), 56)
        dates = sorted({r["date"] for r in self.rows})
        self.assertEqual(dates, [f"2026-11-{d:02d}" for d in range(2, 16)])
        self.assertEqual({r["currency"] for r in self.rows}, {"USD"})
        self.assertEqual(len({r["campaign_id"] for r in self.rows}), 4)

    def test_weekly_totals(self):
        totals = defaultdict(lambda: [Decimal(0), Decimal(0), 0])
        for r in self.rows:
            week = "previous" if r["date"] <= "2026-11-08" else "current"
            t = totals[r["campaign_name"], week]
            t[0] += Decimal(r["spend"])
            t[1] += Decimal(r["revenue"])
            t[2] += int(r["purchases"])
        self.assertEqual({k: tuple(v) for k, v in totals.items()}, EXPECTED)

    def test_daily_rules(self):
        for r in self.rows:
            self.assertEqual(Decimal(r["revenue"]), int(r["purchases"]) * 100)
            self.assertGreaterEqual(Decimal(r["spend"]), 0)
            self.assertLessEqual(int(r["purchases"]), int(r["clicks"]))
            self.assertLessEqual(int(r["clicks"]), int(r["impressions"]))

    def test_corrected_row(self):
        header, rows = read("corrected_row.csv")
        self.assertEqual(header, HEADER)
        self.assertEqual(len(rows), 1)
        original = next(r for r in self.rows if key(r) == key(rows[0]))
        changed = [c for c in HEADER if original[c] != rows[0][c]]
        self.assertEqual(changed, ["spend"])
        self.assertEqual(Decimal(rows[0]["spend"]) - Decimal(original["spend"]), 10)

    def test_invalid_file(self):
        header, rows = read("invalid.csv")
        self.assertEqual(header, HEADER)
        self.assertEqual(len(rows), 2)
        # First row differs from the sample, so a partial import would be visible.
        original = next(r for r in self.rows if key(r) == key(rows[0]))
        self.assertNotEqual(original["spend"], rows[0]["spend"])
        Decimal(rows[0]["spend"])
        self.assertEqual(rows[1]["spend"], "abc")


if __name__ == "__main__":
    unittest.main()
