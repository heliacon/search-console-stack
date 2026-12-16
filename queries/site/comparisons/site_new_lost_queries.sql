-- The new queries and the lost queries between two periods, by clicks.
-- A new query has clicks now and no clicks before: it had no impressions before, or
-- impressions with no clicks. A lost query is the opposite. A lost query can be an
-- early sign of content decay. The impression columns show if the query is still seen.
-- Edit the two date ranges (each appears twice) and the outer date range.
-- This query removes the anonymised-query rows.
WITH by_query AS (
  SELECT query,
         SUM(CASE WHEN data_date BETWEEN '2026-09-01' AND '2026-09-30' THEN clicks ELSE 0 END) AS clicks_now,
         SUM(CASE WHEN data_date BETWEEN '2026-08-01' AND '2026-08-31' THEN clicks ELSE 0 END) AS clicks_prev,
         SUM(CASE WHEN data_date BETWEEN '2026-09-01' AND '2026-09-30' THEN impressions ELSE 0 END) AS impressions_now,
         SUM(CASE WHEN data_date BETWEEN '2026-08-01' AND '2026-08-31' THEN impressions ELSE 0 END) AS impressions_prev
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-08-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query
)
SELECT CASE WHEN clicks_prev = 0 THEN 'new' ELSE 'lost' END AS status,
       query, clicks_now, clicks_prev, impressions_now, impressions_prev
FROM by_query
WHERE (clicks_now > 0 AND clicks_prev = 0)
   OR (clicks_now = 0 AND clicks_prev > 0)
ORDER BY status, clicks_prev DESC, clicks_now DESC
LIMIT 200;
