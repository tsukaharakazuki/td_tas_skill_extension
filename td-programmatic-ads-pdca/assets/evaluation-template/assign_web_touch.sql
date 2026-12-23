-- Run only after validate_intervals.sql has passed.
-- One row per selected paid touch, NOT one row per purchased item.
-- Carry this assignment to later CVs using the agreed touch attribution key.
-- Do not reassign a delayed CV using its conversion timestamp.
SELECT e.*,
       d.deployment_id,
       d.feed_state_id,
       CASE WHEN d.deployment_id IS NULL THEN 'unknown' ELSE 'confirmed_period' END AS feed_period_status
FROM ${measurement_database}.paid_touch_events e
LEFT JOIN ${measurement_database}.feed_applied_intervals d
  ON e.scope_key = d.scope_key
 AND d.confirmed = TRUE
 AND e.paid_touch_time >= d.effective_from
 AND (d.effective_to IS NULL OR e.paid_touch_time < d.effective_to)
