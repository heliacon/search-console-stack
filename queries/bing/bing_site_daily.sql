-- The daily Bing clicks, impressions and CTR for the site. Runs on the local copy only.
-- Edit the site_url and the date range.
SELECT data_date, clicks, impressions, ROUND(1.0*clicks/NULLIF(impressions,0), 4) AS ctr
FROM bing_site_daily
WHERE site_url = 'https://www.example.com/'
  AND data_date BETWEEN '2026-09-01' AND '2026-11-30'
ORDER BY data_date;
