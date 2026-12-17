---
name: gsc-analysis
description: Analyse a site's Google Search Console data (local SQLite copy or the BigQuery bulk export) in a fixed, repeatable way. Use for any question about clicks, impressions, position, queries or pages over time - why traffic changed, brand vs non-brand, Google update impact, year over year, seasonality, reach, outlier days. Runs the Search Console Stack playbooks and named reports, driven by a config file, instead of ad hoc SQL.
---

# Search Console analysis

Goal: the same question gets the same query, the same rules and the same labelled answer every time, for any site.

## Read first
- The toolkit is in `toolkit/` of the Search Console Stack repository. `python3 -m toolkit.run list` shows the reports.
- A config file holds the property, host, engine, BigQuery project and dataset, segments, brand pattern, known
  breaks and events. Copy `toolkit/config.example.json` to `toolkit/config.json` (gitignored) and fill it for the
  site. Never hard-code its values in a query, and never commit a filled config.
- Use a named report. Do not retype SQL for a question a report already answers.

## Access
- If a BigQuery connection is blocked for the role, do not try to get around it. Use the `bq` command line, signed
  in as the user, read-only. The runner uses `bq` for `"engine": "bigquery"`.
- Only `SELECT`. Never create, change or delete anything in BigQuery.
- If `gcloud` fails, check its Python is 3.11 or newer.

## How to run a question
Prefer, in this order: a **playbook**, then a **named report**, then a standard `queries/` report via `sqlfile`, and
custom SQL only when nothing fits (say so, and save it under `queries/custom/` with a header).

| Question | Command (`python3 -m toolkit.run ...`) |
|---|---|
| Why did clicks drop or rise? What drove it? | `ask traffic_change --start --end [--compare yoy]` |
| Did a Google update hit us? | `ask update_impact --start --end` (include weeks before the update) |
| How are we doing against last year? Is it seasonal? | `ask yoy_health --start --end` |
| Are we showing for fewer pages or searches? | `ask visibility --start --end` |
| What happened on one day? | `run outlier_days`, then `run outlier_drivers --day YYYY-MM-DD` |
| A single view | `run overview / contribution / query_classes / reach / weekly / yoy_monthly / seasonality / update_windows` |
| A standard SQL report | `sqlfile queries/... [--set OLD=NEW]` (property and BigQuery dates filled in) |

- Playbooks write `FINDINGS.md` and `findings.json` (numbered findings with sources, then limits). Report them in order,
  with numbers and units as written, limits next to the headline. `--json` gives machine-readable output.
- `render <run folder>` makes `report.html` (charts follow the `search-charts` skill). Offer it.
- Before reporting new numbers for a site reported on before: `check` (known periods must not change).
- On BigQuery every query is dry-run first and stops above `cost_limit_gb`.
- Interpret with the `seo-diagnosis` skill; check data facts with the `search-console-data` skill.

## Rules that make the numbers comparable (the runner applies them)
- **Search type.** One default from the config, stated on every result. Do not mix web-only and all-type figures.
- **Per day.** Periods are compared as averages per day, so unequal lengths and excluded days are fair.
- **Excluded days.** Remove spike days only when named and justified (`--exclude`). Show the total with and without.
- **Year over year.** `--compare yoy` uses the same dates 364 days back (same weekdays), not calendar dates.
- **Position.** `1 + SUM(sum_position)/SUM(impressions)` (URL table) or `sum_top_position` (site table).
- **Anonymised queries.** Kept in totals; a separate class in query breakdowns; dropped only for distinct counts.
- **Segments.** Always the config's order. Report each segment's share of the total change, not only its percentage.
- **Impressions versus click rate.** `contribution` and `query_classes` split each click change into both parts.
- **Reach.** Before saying visibility is unchanged, run `reach`. Flat impressions can hide a shrinking footprint.

## Rules that stop wrong conclusions
- **Seasonality needs three years.** With fewer than three comparable years, say seasonality cannot be settled.
- **Breaks in the series.** Read `known_breaks`. Do not compare position or impressions across a break silently.
- **Google updates are timing, not cause.** Show the dates next to the trend; claim a cause only after checking which
  queries and pages moved inside the rollout window. Say where the dates came from.
- **Spread versus concentration.** If the top movers explain a small share of the change, say the loss is spread.
- **Do not state something as true that was not checked.** Say which table, filter and report each number came from.
- **Say when you leave the named reports** and write your own SQL.
- **Correct earlier statements openly** when new data contradicts them.

## Known traps
- Average position before October 2025 is not comparable with later months (Google ended the 100-results option).
- Site changes that alter status codes or remove pages shift page and query counts: record them in `site_events`.
- Distinct counts over long ranges scan a lot of data. Narrow the dates; the dry run shows the cost.
- `bq` can read a leading `--` line as a flag: the runner strips comment lines; do the same by hand.
