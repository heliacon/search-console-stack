-- The number of different queries and pages for each month.
-- A rising count shows more topic reach, often before the clicks increase.
-- The query count includes only real query strings (not the anonymised-query rows).
-- The page count, the clicks and the impressions include all rows, so they are complete.
-- For BigQuery, change strftime to FORMAT_DATE('%Y-%m', data_date).
SELECT strftime('%Y-%m', data_date) AS year_month,
       COUNT(DISTINCT CASE WHEN is_anonymized_query = FALSE THEN NULLIF(query, '') END) AS queries,
       COUNT(DISTINCT NULLIF(url, '')) AS pages,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions
FROM searchdata_url_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2024-01-01' AND '2026-09-30'
  AND search_type = 'WEB'
GROUP BY 1
ORDER BY 1;
