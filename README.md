# Paid Media Reporting Assistant

## What it is

A small web app that runs on your own computer and turns daily Meta Ads and Google Ads results into a weekly performance report. It is for the person who manages paid ads and has to tell a client what changed.

## What it does

1. **Imports** daily campaign results from a CSV, rejecting the whole file if any row is wrong.
2. **Compares** the latest 7 days with the 7 days before, in total and per campaign.
3. **Flags** campaigns that cross a written, fixed rule, such as spending money with no purchases.
4. **Drafts** a report you can edit and download as Markdown. AI help is optional.

It does not connect to ad accounts or change campaigns, and it does not prove why results moved. It shows where to look.

## Why

Each week someone running paid ads has to answer three questions: what changed, which campaign caused it, and what to check first. Doing that by hand means exporting from Meta and Google, lining up two weeks in a spreadsheet and writing up the result. This tool does the comparison the same way every time and leaves the judgement to the person.

**All data here is simulated.** Trailside is a fictional brand selling insulated bottles.

![Dashboard showing week-over-week totals and the Meta Prospecting ROAS alert](docs/dashboard.jpg)

## Quick start

Needs Python 3. No credentials or accounts.

```bash
git clone https://github.com/moudzzzz2/paid-media-reporting-assistant.git
cd paid-media-reporting-assistant
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app
```

Open http://127.0.0.1:8000, then:

1. Click **Load Trailside sample**, then **View dashboard**.
2. Read the Meta Prospecting alert and open its figures.
3. Click **Draft weekly report**, edit the text, then **Download Markdown**.

Press Ctrl+C to stop the app.

## The three pages

| Page | What you do there |
|---|---|
| Import (`/`) | Load the sample or upload a CSV, and see what is stored |
| Dashboard (`/dashboard`) | Pick the week ending date and platform; read totals, flagged campaigns and the campaign table |
| Report (`/report`) | Edit the drafted text, see the evidence behind it, download it |

The week ending date defaults to the latest imported date. The platform filter carries through to the report.

## What the sample shows

Week of Nov 9–15 against Nov 2–8: spend $3,425 (+$435), platform-reported revenue $11,400 (−$500). Meta Prospecting spent $400 more and recorded $1,000 less revenue; Meta Retargeting gained $700 on the same spend. In the campaign table, Prospecting's click-through rate (CTR) falls from 2.00% to 1.40% while other campaigns hold at 2.00%. [Example exported report](samples/example_report.md).

One way to read it: spend rose while revenue fell, mostly in Prospecting. Its lower CTR makes creative fatigue or audience a reasonable first thing to check. Google Shopping Test spent money with no purchases, so tracking and search terms are worth a look. These are leads to investigate, not proven causes.

## Metrics

| Metric | Calculation | Plain meaning |
|---|---|---|
| Spend | Sum of `spend` | Money paid for ads |
| Revenue | Sum of `revenue` | Sales the platform credits to the ads |
| Purchases | Sum of `purchases` | Orders the platform credits to the ads |
| ROAS | Revenue ÷ spend | Money back per dollar; 2.00× is $2 per $1 |
| CPA | Spend ÷ purchases | Cost of one purchase |
| CTR | Clicks ÷ impressions × 100 | Share of ad views that were clicked |

Ratios are calculated from the period totals, not by averaging daily ratios. A value that cannot be calculated (such as CPA with no purchases) shows as `—`. "Platform-reported" means Meta's or Google's own attribution, which can differ from a store's real sales and can count one order twice across platforms.

## Imports

CSV header (UTF-8, one row per campaign per day, USD, platform `Meta Ads` or `Google Ads`):

```
date,platform,account_id,campaign_id,campaign_name,currency,spend,impressions,clicks,purchases,revenue
```

| Column | Accepted values |
|---|---|
| `date` | `YYYY-MM-DD` |
| `platform` | `Meta Ads` or `Google Ads` |
| `account_id`, `campaign_id`, `campaign_name` | Any non-empty text |
| `currency` | `USD` |
| `spend`, `revenue` | 0 or more, at most 2 decimal places, no `$` or thousands separators |
| `impressions`, `clicks`, `purchases` | Whole numbers, 0 or more |

Files are limited to 5 MB. Errors are listed with line numbers (the first 20). Two rows for the same campaign and day in one file are an error. Re-uploading a corrected row replaces the stored one.

An import is all or nothing. Rows are matched on platform, account_id, campaign_id and date, and each upload reports added, updated and identical rows.

## Alert rules

The 7 days ending on the selected date are compared with the 7 days before. Revenue and purchases are platform-reported.

| Rule | Fires when |
|---|---|
| ROAS decline | Both weeks have 7 days of campaign data, each week spent at least $250, previous ROAS is above zero, and ROAS fell 20% or more |
| Spend without purchases | Spend in the current week reached $100 with zero purchases (a partial week counts) |

## Weekly report

From the dashboard, click **Draft weekly report**, edit the text, then **Download Markdown**.

The report has the period and filters, a short summary, total spend, revenue, purchases, ROAS, CPA and CTR, CTR for each flagged campaign, and a list of next checks. Edits are not saved in the app, so download before leaving the page.

The default is rule-based and needs no key. To enable the **Draft with AI** button, copy `.env.example` to `.env`, add an OpenRouter or Anthropic key (OpenRouter wins if both are set), and start the app with the file loaded. `.env` is ignored by git.

```bash
set -a; source .env; set +a; .venv/bin/python -m uvicorn app.main:app
```

Each click is a billed call, so set a spending cap on the key.

The model only orders the findings and suggests questions. Figures come from the app, and model text containing figures is rejected. If the call fails or times out, the rule-based draft is used and labelled. AI mode sends campaign names and metrics for the flagged campaigns to the chosen provider (through OpenRouter, to OpenRouter and the model host). Through OpenRouter the app uses `google/gemini-3.5-flash-lite`, checked live once on the sample data; the direct Anthropic path is untested live.

## How it works

```
CSV ──> importer.py ──> SQLite ──> reporting.py ──┬──> dashboard
        (validate all)             (metrics,      └──> drafter.py ──> editable report
                                    alerts)             (optional AI)
```

| Path | Contents |
|---|---|
| `app/importer.py` | CSV validation and the all-or-nothing import |
| `app/database.py` | One SQLite table, one row per campaign per day |
| `app/reporting.py` | Week-over-week metrics, alert rules, number formatting |
| `app/drafter.py` | Report text, AI call and checks on the model's reply |
| `app/main.py` | FastAPI routes |
| `app/templates/`, `app/static/` | HTML pages and styles |
| `scripts/generate_sample.py` | Builds the sample CSVs |
| `tests/` | Tests for the sample, import, metrics, dashboard and report |

Design choices:

- **Money is stored as whole cents,** so totals do not drift from rounding.
- **The dashboard and report use the same calculation,** so their figures agree.
- **AI is optional and limited.** It never calculates, and the report works without it.
- **Rules are fixed and visible,** so you can say why a campaign was flagged.

Safety measures: the app answers only to `localhost` and `127.0.0.1`, blocks form posts from other websites, escapes campaign names in pages, and makes an AI call only when you click **Draft with AI**.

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
- No connection to ad accounts: data arrives by CSV, and the tool never changes campaigns or budgets.
- Compares only two 7-day periods; no longer trends or seasonality.
- Two alert rules. A campaign without an alert is not necessarily healthy.
- The database is `trailside.db` in the project folder; delete it to start fresh.
