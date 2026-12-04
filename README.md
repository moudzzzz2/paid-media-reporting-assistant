# Paid Media Reporting Assistant

Upload campaign data, spot a performance change, check the numbers behind it, and export an editable weekly client report.

**All data here is simulated.** Trailside is a fictional brand selling insulated bottles.

![Dashboard showing week-over-week totals and the Meta Prospecting ROAS alert](docs/dashboard.jpg)

Video walkthrough: not recorded yet.

## Quick start

Needs Python 3. No credentials or accounts.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app
```

Open http://127.0.0.1:8000, then:

1. Click **Load Trailside sample**, then **View dashboard**.
2. Read the Meta Prospecting alert and open its figures.
3. Click **Draft weekly report**, edit the text, then **Download Markdown**.

## What the sample shows

Week of Nov 9–15 against Nov 2–8: spend $3,425 (+$435), platform-reported revenue $11,400 (−$500). Meta Prospecting spent $400 more and recorded $1,000 less revenue; Meta Retargeting gained $700 on the same spend. In the campaign table, Prospecting's click-through rate (CTR) falls from 2.00% to 1.40% while other campaigns hold at 2.00%. [Example exported report](samples/example_report.md).

## Imports

CSV header (UTF-8, one row per campaign per day, USD, platform `Meta Ads` or `Google Ads`):

```
date,platform,account_id,campaign_id,campaign_name,currency,spend,impressions,clicks,purchases,revenue
```

An import is all or nothing. Rows are matched on platform, account_id, campaign_id and date, and each upload reports added, updated and identical rows.

## Alert rules

The 7 days ending on the selected date are compared with the 7 days before. Revenue and purchases are platform-reported.

| Rule | Fires when |
|---|---|
| ROAS decline | Both weeks have 7 days of campaign data, each week spent at least $250, previous ROAS is above zero, and ROAS fell 20% or more |
| Spend without purchases | Spend in the current week reached $100 with zero purchases (a partial week counts) |

## Weekly report

From the dashboard, click **Draft weekly report**, edit the text, then **Download Markdown**.

The default is rule-based and needs no key. To enable the **Draft with AI** button, copy `.env.example` to `.env`, add an OpenRouter or Anthropic key (OpenRouter wins if both are set), and start the app with the file loaded. `.env` is ignored by git.

```bash
set -a; source .env; set +a; .venv/bin/python -m uvicorn app.main:app
```

Each click is a billed call, so set a spending cap on the key.

The model only orders the findings and suggests questions. Figures come from the app, and model text containing figures is rejected. If the call fails or times out, the rule-based draft is used and labelled. AI mode sends campaign names and metrics for the flagged campaigns to the chosen provider (through OpenRouter, to OpenRouter and the model host). Through OpenRouter the app uses `google/gemini-3.5-flash-lite`, checked live once on the sample data; the direct Anthropic path is untested live.

## Sample files

| File | Purpose |
|---|---|
| `samples/trailside_campaigns.csv` | 56 rows: 4 campaigns, Nov 2–15 2026 |
| `samples/corrected_row.csv` | One existing row with spend +$10 (reports 1 updated) |
| `samples/invalid.csv` | A valid changed row, then `abc` as spend (nothing is imported) |
| `samples/example_report.md` | Rule-based report exported from the sample |

Regenerate the CSVs with `python3 scripts/generate_sample.py`.

## Tests

```bash
.venv/bin/python -m pytest
```

Tested with Python 3.14 on macOS and the versions pinned in `requirements.txt`. A Starlette deprecation warning about `httpx` is expected.

## Limits

- Local, single-user tool with no sign-in. Do not expose it to a network.
- One currency (USD) and two platforms.
- The database is `trailside.db` in the project folder; delete it to start fresh.
