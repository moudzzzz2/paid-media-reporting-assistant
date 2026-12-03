# Paid Media Reporting Assistant

**All data here is simulated.** Trailside is a fictional brand selling insulated bottles.

Status: Milestone 1 of 6 (sample data). The app itself is not built yet.

## Sample data

```bash
python3 scripts/generate_sample.py
python3 -m unittest discover -s tests
```

| File | Purpose |
|---|---|
| `samples/trailside_campaigns.csv` | 56 rows: 4 campaigns, Nov 2–15 2026, USD |
| `samples/corrected_row.csv` | One existing row with spend +$10 |
| `samples/invalid.csv` | A valid changed row, then a row with `abc` as spend |

Week of Nov 9–15 against Nov 2–8: spend $3,425 (+$435), platform-reported revenue $11,400 (−$500).
