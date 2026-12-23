-- Run only after validate_intervals.sql has passed.
-- ad_product_daily is one complete normalized API snapshot (not append SUM).
-- report_row_id is unique; scope_key maps the product/campaign to feed scope.
-- report_day_start_utc/end_utc are converted from the Ads account's IANA zone.
-- Require end > start and valid source keys before this query. Do not assume 24h.
WITH full_matches AS (
  SELECT a.report_row_id, COUNT(d.deployment_id) AS match_count,
         MIN(d.deployment_id) AS deployment_id,
         MIN(d.feed_state_id) AS feed_state_id
  FROM ${measurement_database}.ad_product_daily a
  LEFT JOIN ${measurement_database}.feed_applied_intervals d
    ON a.scope_key = d.scope_key
   AND d.confirmed = TRUE
   AND a.report_day_start_utc >= d.effective_from
   AND (d.effective_to IS NULL OR a.report_day_end_utc <= d.effective_to)
  GROUP BY a.report_row_id
)
SELECT a.*,
       CASE WHEN m.match_count = 1 THEN m.deployment_id ELSE NULL END AS deployment_id,
       CASE WHEN m.match_count = 1 THEN m.feed_state_id ELSE NULL END AS feed_state_id,
       CASE WHEN m.match_count = 1 THEN 'confirmed_full_day' ELSE 'mixed_or_unknown' END AS feed_period_status
FROM ${measurement_database}.ad_product_daily a
LEFT JOIN full_matches m ON a.report_row_id = m.report_row_id
