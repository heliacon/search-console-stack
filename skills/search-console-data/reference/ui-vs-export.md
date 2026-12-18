# Search Console UI, API and bulk export: why the numbers differ

Sources, read on 18 Dec 2026:

- 7576553: https://support.google.com/webmasters/answer/7576553
- 7042828: https://support.google.com/webmasters/answer/7042828
- 9216516: https://support.google.com/webmasters/answer/9216516
- 12917991: https://support.google.com/webmasters/answer/12917991
- 2022 deep dive: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query

## Aggregation by view

| Where | Aggregated by | Source |
|---|---|---|
| Performance chart and its totals | property | 7576553 |
| Table: Queries, Countries, Devices, Dates | property | 7576553 |
| Table: Pages, Search appearance | page | 7576553 |
| Discover report | page, never property | 9216516, 7042828 |
| Export `searchdata_site_impression` | property | 12917991 |
| Export `searchdata_url_impression` | page | 12917991 |

7042828 also says the report's filters decide whether impressions are counted by property or by page.

By property, one result element with several of your links is 1 impression. By page, each page shown counts 1, so
the element gives N impressions. Several links to the same page count once for that page (7042828).

## Why totals disagree

| Comparison | Why | Source |
|---|---|---|
| Chart total vs Pages table total | chart by property, table by page | 7576553 |
| Chart total vs sum of Queries table rows | the table has no row for anonymised queries. The chart counts them unless you filter by query | 2022 deep dive |
| Filter A plus filter not A vs chart total | any filter drops anonymised queries | 2022 deep dive. Its example: 175 + 275 = 450 clicks against a chart total of 550 |
| UI export vs full data | the UI exports at most 1,000 rows | 2022 deep dive |
| API vs bulk export | the API returns top rows only, at most 50,000 per day per site per search type | 2022 deep dive (the API reference gives 25,000 rows per request) |
| Today vs the same day read later | the newest data is preliminary and can change | 7576553 |
| Site table vs URL table in the export | property vs page aggregation | 12917991, 7042828 |

## Choosing a view

| Question | Use |
|---|---|
| Site totals, trends, CTR, position | site table, or the chart |
| Which pages gained or lost | URL table, or the Pages tab. Never add page impressions up to a site total |
| Query lists | site table without anonymised rows, said so. Totals keep them |
| Match a number someone took from the UI | find the tab and filters first, then the matching table |

An exact match between a UI figure and an export query is not verified by any Google page read here.
