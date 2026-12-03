# Paid Media Reporting Assistant

**All data here is simulated.** Trailside is a fictional brand selling insulated bottles.

Status: Milestone 5 of 6. Remaining: reviewer polish (screenshot, video, example report, clean-clone test).

## Run

Tested with Python 3.14 on macOS.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app
```

Open http://127.0.0.1:8000 and click **Load Trailside sample**, then **View dashboard**. No credentials needed.

Imports are all or nothing. Rows are matched on platform, account_id, campaign_id and date; each upload reports added, updated and identical rows.

## Weekly report

From the dashboard, click **Draft weekly report**, edit the text, then **Download Markdown**.

The default is rule-based and needs no key. To enable the **Draft with AI** button, set a key in the shell before starting the app (see `.env.example`; keep real keys out of git):

```bash
export ANTHROPIC_API_KEY=your-key
```

The model only orders the findings and suggests questions. Figures come from the app, and model text containing figures is rejected. If the call fails or times out, the rule-based draft is used and labelled. AI mode sends campaign names and metrics for the flagged campaigns to Anthropic. It has been tested with a stubbed model only, not against the live API.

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
