---
name: gsc-analysis
description: Runs and computes analyses of a site's Google Search Console (GSC) data with the Web Data Toolkit, from a local SQLite copy or the BigQuery bulk export, in a fixed and repeatable way - playbooks first, then named reports, then standard SQL, driven by a config file instead of ad hoc SQL. Use when the user wants numbers pulled or computed from their GSC data - organic traffic, clicks, impressions, CTR, rankings or average position, queries or pages over time, brand vs non-brand, year over year, reach, outlier days - or asks to run an analysis for questions such as impressions dropped, clicks fell, why are we down, did the update hit us. For interpreting the results or reviewing a conclusion, use seo-diagnosis.
---

# Search Console analysis

Goal: the same question gets the same query, the same rules and the same labelled answer every time, for any site.

## Read first
- The toolkit is in `toolkit/` of the Web Data Toolkit repository. `python3 -m toolkit.run list` shows the reports.
- A config file holds the property, host, engine, BigQuery project and dataset, segments, brand pattern, known
  breaks and events. Copy `toolkit/config.example.json` to `toolkit/config.json` (gitignored) and fill it for the
  site. Never hard-code its values in a query. Never commit a filled config.
- Use a named report. Do not retype SQL for a question a report already answers.

## Access
- If a BigQuery connection is blocked for the role, do not try to get around it. Use the `bq` command line, signed
  in as the user, read-only. The runner uses `bq` for `"engine": "bigquery"`.
- Only `SELECT`. Never create, change or delete anything in BigQuery.
- If `gcloud` fails, check its Python is 3.11 or newer.

## How to run a question
Prefer, in this order: a **playbook**, then a **named report**, then a standard `queries/` report via `sqlfile`. Use
custom SQL only when nothing fits. Say so and save it under `queries/custom/` with a header.

The question-to-command map is `docs/questions.md` in the repository: one table for every question, then the
companion article's questions. Use it to pick the playbook or report. All commands are `python3 -m toolkit.run ...`.

- Playbooks write `FINDINGS.md` and `findings.json` (numbered findings with sources, then limits). Report them in order,
  with numbers and units as written, limits next to the headline. `--json` gives machine-readable output. Every answer
  follows `kb/answer-contract.md`.
- `render <run folder>` makes `report.html` (charts follow the `search-charts` skill). Offer it.
- Before reporting new numbers for a site reported on before: `check` (known periods must not change).
- On BigQuery every query is dry-run first and stops above `cost_limit_gb`.
- Interpret the results with the `seo-diagnosis` skill (its triage checklist and shape table). Check data facts with the
  `search-console-data` skill.

## Rules that make the numbers comparable (the runner applies them)
- **Search type.** One default from the config, stated on every result. Do not mix web-only and all-type figures.
- **Per day.** Periods are compared as averages per day, so unequal lengths and excluded days are fair.
- **Excluded days.** Remove spike days only when named and justified (`--exclude`). Show the total with and without.
- **Year over year.** `--compare yoy` uses the same dates 364 days back (same weekdays), not calendar dates.
- **Position.** `1 + SUM(sum_position)/SUM(impressions)` (URL table) or `sum_top_position` (site table).
- **Anonymised queries.** Kept in totals. A separate class in query breakdowns. Dropped only for distinct counts.
- **Segments.** Always the config's order. Report each segment's share of the total change, not only its percentage.
- **Impressions versus click rate.** `contribution` and `query_classes` split each click change into both parts.
- **Reach.** Before saying visibility is unchanged, run `reach`. Flat impressions can hide a shrinking footprint.

## Rules that stop wrong conclusions
- **Seasonality needs three years.** With fewer than three comparable years, say seasonality cannot be settled.
- **Breaks in the series.** Read `known_breaks`. Do not compare position or impressions across a break silently.
- **Google updates are timing, not cause.** Show the dates next to the trend. Claim a cause only after checking which
  queries and pages moved inside the rollout window. Say where the dates came from.
- **Spread versus concentration.** If the top movers explain a small share of the change, say the loss is spread.
- **Do not state something as true that was not checked.** Say which table, filter and report each number came from.
- **Say when you leave the named reports** and write your own SQL.
- **Correct earlier statements openly** when new data contradicts them.

## Known traps
- Impressions and average position before mid-September 2025 are not comparable with later dates: industry analyses link
  the shift to Google ending the 100-results option. Google has not confirmed it, so say it is industry-reported.
- Site changes that alter status codes or remove pages shift page and query counts: record them in `site_events`.
- Distinct counts over long ranges scan a lot of data. Narrow the dates. The dry run shows the cost.
- `bq` can read a leading `--` line as a flag. The runner strips comment lines. Do the same by hand.
