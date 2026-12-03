# Paid Media Reporting Assistant

**All data here is simulated.** Trailside is a fictional brand selling insulated bottles.

Status: Milestone 4 of 6 (sample data, importer, reporting engine, dashboard). The report draft is not built yet.

## Run

Tested with Python 3.14 on macOS.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app
```

Open http://127.0.0.1:8000 and click **Load Trailside sample**, then **View dashboard**. No credentials needed.

Imports are all or nothing. Rows are matched on platform, account_id, campaign_id and date; each upload reports added, updated and identical rows.

## Alert rules

The 7 days ending on the selected date are compared with the 7 days before. Revenue and purchases are platform-reported.

| Rule | Fires when |
|---|---|
| ROAS decline | Both weeks have 7 days of campaign data, each week spent at least $250, previous ROAS is above zero, and ROAS fell 20% or more |
| Spend without purchases | Spend in the current week reached $100 with zero purchases (a partial week counts) |

## Sample data

```bash
python3 scripts/generate_sample.py
.venv/bin/python -m pytest
```

| File | Purpose |
|---|---|
| `samples/trailside_campaigns.csv` | 56 rows: 4 campaigns, Nov 2–15 2026, USD |
| `samples/corrected_row.csv` | One existing row with spend +$10 |
| `samples/invalid.csv` | A valid changed row, then a row with `abc` as spend |

Week of Nov 9–15 against Nov 2–8: spend $3,425 (+$435), platform-reported revenue $11,400 (−$500).
