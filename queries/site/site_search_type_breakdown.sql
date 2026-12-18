-- The totals for each search type: WEB, IMAGE, VIDEO, NEWS, DISCOVER and GOOGLE_NEWS.
-- There is no search_type filter, so all the surfaces count.
-- For DISCOVER and GOOGLE_NEWS the avg_position value is not a search rank.
SELECT search_type,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       ROUND(SUM(sum_top_position)/NULLIF(SUM(impressions),0)+1, 2) AS avg_position
FROM searchdata_site_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
GROUP BY search_type
ORDER BY clicks DESC;
