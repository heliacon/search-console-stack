-- The queries for which Google showed more than one of your pages.
-- For each such query, this query lists every page. Two pages for one query are often
-- correct, for example a page and its section. They compete only if they cover the same
-- need and their positions move against each other over time.
-- This query removes the anonymised-query rows.
WITH page_query AS (
  SELECT query, url,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_position)/NULLIF(SUM(impressions),0)+1 AS avg_position
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query, url
),
shared AS (
  SELECT query
  FROM page_query
  GROUP BY query
  HAVING COUNT(*) > 1 AND SUM(impressions) >= 100
)
SELECT page_query.query,
       page_query.url,
       page_query.clicks,
       page_query.impressions,
       ROUND(page_query.avg_position, 2) AS avg_position
FROM page_query
JOIN shared ON shared.query = page_query.query
ORDER BY page_query.query, page_query.impressions DESC
LIMIT 200;
