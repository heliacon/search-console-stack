-- The top Bing queries by clicks for a range of weeks. Runs on the local copy only.
-- Bing reports queries by week, so the dates are week dates. CTR is clicks divided by impressions.
-- Bing's position fields are its own measures. Do not compare them with Google's average position.
-- Edit the site_url and the date range.
SELECT query,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       ROUND(SUM(avg_impression_position*impressions)/NULLIF(SUM(impressions),0), 2) AS avg_impression_position
FROM bing_query_weekly
WHERE site_url = 'https://www.example.com/'
  AND week_date BETWEEN '2026-09-01' AND '2026-11-30'
GROUP BY query
ORDER BY clicks DESC
LIMIT 100;
