-- The weekly totals for a page or a folder. Edit the url pattern.
-- A week starts on Monday, also across the end of a year.
-- A week at either end of the date range can be part of a week.
-- For BigQuery, change DATE(data_date, '-6 days', 'weekday 1') to
-- DATE_TRUNC(data_date, WEEK(MONDAY)).
SELECT DATE(data_date, '-6 days', 'weekday 1') AS week_start,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       ROUND(SUM(sum_position)/NULLIF(SUM(impressions),0)+1, 2) AS avg_position
FROM searchdata_url_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2024-01-01' AND '2026-09-30'
  AND search_type = 'WEB'
  AND url LIKE 'https://example.com/blog/%'
GROUP BY 1
ORDER BY 1;
