# Discover and Google News

Sources, read on 18 Dec 2026:

- 9216516: https://support.google.com/webmasters/answer/9216516 (Discover report)
- 7042828: https://support.google.com/webmasters/answer/7042828
- 12917991: https://support.google.com/webmasters/answer/12917991
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query

## Search types

| Type | What it is | Source |
|---|---|---|
| DISCOVER | Discover results | API reference, 12917991 |
| GOOGLE_NEWS | news.google.com and the Google News apps on Android and iOS | API reference |
| NEWS | the News tab in Google Search. A Google Search type, not Google News | API reference |

## Facts

| Fact | Source |
|---|---|
| Discover data is aggregated by page. Impressions are never aggregated by property | 9216516, 7042828 |
| Metrics go to the canonical URL, not the page the user lands on. Data shows only in the property that holds the canonical URL | 9216516 |
| Discover rows below an impression threshold are hidden but counted in the site totals | 9216516 |
| Export rows under the Discover threshold have `is_anonymized_discover` true and miss fields such as URL and country | 12917991 |
| No position: the API returns none for `discover` and `googleNews`. Google News position is not recorded | API reference, 7042828 |
| Google News impressions count only when the link is scrolled into view | 7042828 |
| Discover: the last 2 days may be preliminary. Data normally arrives in 2-3 days | 9216516 |
| Discover and Google News have no query dimension | Not verified. 9216516 lists only impressions, clicks and CTR |

## Conflict: Discover in the site table

- 12917991 lists `discover` and `googleNews` among the `search_type` values of `searchdata_site_impression`.
- 7042828 says Discover impressions are never aggregated by property. 9216516 says all Discover data is aggregated
  by page.
- **To be checked on real data.** Count DISCOVER and GOOGLE_NEWS rows in the site table of a property with Discover
  traffic. Until then, take Discover and Google News figures from the URL table only and say so.

```
SELECT search_type, COUNT(*) FROM searchdata_site_impression
WHERE search_type IN ('DISCOVER', 'GOOGLE_NEWS') GROUP BY 1;
```

## Rules

- Never add Discover or Google News to WEB figures. One search type per figure.
- Never report an average position for Discover or Google News.
- A fall on a Discover anomaly day is not a site change. Check [anomalies.md](anomalies.md).
