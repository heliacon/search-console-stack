---
name: search-console-data
description: Facts about Google Search Console data needed to compute anything correctly from it - the BigQuery bulk export tables and columns, the API and how it differs, average position maths, anonymised queries, search types, Discover and Google News, site-level vs URL-level aggregation, data lag, row limits and known breaks in the series. Use whenever reading, querying, loading or explaining Search Console numbers, whatever the tool.
---

# Search Console data: what the numbers are

Get these right before any analysis. Most wrong Search Console numbers come from one of them.

## Two tables, two aggregations
- `searchdata_site_impression`: **property-level** aggregation. Position column `sum_top_position`.
- `searchdata_url_impression`: **URL-level** aggregation. Position column `sum_position`.
- Google counts impressions differently in the two (a result with two of your URLs is one site impression, two URL
  impressions). Impression totals therefore differ by several percent; clicks should agree within about 1%. Report
  which table a number came from, and never mix them in one calculation.

## Average position
- The export stores a **sum of zero-based positions**. Average position = `SUM(sum_*position) / SUM(impressions) + 1`.
- Always weight by impressions. Never average a column of averages (an `AVG(position)` over rows is wrong).
- A lower number is higher on the page. Say so when presenting.

## Anonymised queries
- Google hides rare queries for privacy. In the export they are rows with `is_anonymized_query = TRUE` and a NULL query.
- **Keep them in totals** (clicks, impressions, pages). **Drop them only for query-level counts and lists**, and say so.
- In query breakdowns treat them as their own group ("anonymised"); they are often a large share of a change.

## API versus bulk export
- The Search Analytics API returns at most **50,000 rows per day per search type per property** and only the top rows;
  it omits anonymised queries when the query dimension is requested; its position is a rounded average.
- The bulk export is complete (subject to privacy filtering) and exact. When both exist for a day, the export wins.
- The export can be **revised** for a past day (ExportLog `epoch_version` goes up); re-import revised days.

## Search types and surfaces
- `search_type`: WEB, IMAGE, VIDEO, NEWS, DISCOVER, GOOGLE_NEWS. **Pick one per figure and label it.** Mixing types
  mixes different user behaviour; the Search Console web tab is WEB.
- Discover and Google News have **no query dimension** and appear at URL level only.
- Search appearance (`is_*` columns, rich results) exists in the export only; flags overlap, so do not add them up.

## Time
- Dates are Pacific time (`data_date`). Data lags about 2-3 days; the newest days can still change.
- Compare periods **per day** (unequal lengths, missing days). Count the days that actually have data.
- Year over year: compare the same dates **364 days** back so the weekday mix matches (not the same calendar dates).
- Weeks: group by the week's Monday (`DATE_TRUNC(data_date, WEEK(MONDAY))`), never by week number, which splits a
  week at the year end.

## Known breaks in the series
- **September-October 2025:** average position falls and impressions change across the board, matching Google ending
  the 100-results-per-page option. Position before October 2025 is not comparable with later months.
- Site changes (migrations, status-code changes, removed pages, tracking changes) shift page and query counts from
  that date. Record them and state them next to any trend that crosses them.

## SQLite and BigQuery
- A local SQLite mirror stores `data_date` as ISO text and booleans as 0/1. BigQuery uses DATE and BOOL.
- Date functions differ: `strftime('%Y-%m', d)` -> `FORMAT_DATE('%Y-%m', d)`; `DATE(d, '-6 days', 'weekday 1')` ->
  `DATE_TRUNC(d, WEEK(MONDAY))`. BigQuery rejects a bare `UNION` (use `UNION ALL`). `bq` can read a leading `--`
  comment line as a flag: strip comments before piping SQL to it.
- Keep a `data_date` filter in every BigQuery query: the tables are partitioned by date and the filter limits cost.
