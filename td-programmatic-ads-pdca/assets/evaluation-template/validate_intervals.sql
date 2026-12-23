-- READ-ONLY example. Require violation_count=0 before either assignment query.
-- scope_key, deployment_id and feed_state_id are VARCHAR; boundaries are UTC
-- Unix seconds (BIGINT); confirmed is BOOLEAN; end NULL means currently open.
WITH src AS (
  SELECT * FROM ${measurement_database}.feed_applied_intervals
), duplicate_keys AS (
  SELECT COUNT(*) AS n FROM (
    SELECT scope_key, deployment_id FROM src
    GROUP BY scope_key, deployment_id HAVING COUNT(*) > 1
  ) d
), overlap_pairs AS (
  SELECT COUNT(*) AS n FROM src a JOIN src b
    ON a.scope_key = b.scope_key AND a.deployment_id < b.deployment_id
   AND a.effective_from < COALESCE(b.effective_to, 9223372036854775807)
   AND b.effective_from < COALESCE(a.effective_to, 9223372036854775807)
), bad_rows AS (
  SELECT COUNT(*) AS n FROM src
  WHERE scope_key IS NULL OR TRIM(scope_key) = ''
     OR deployment_id IS NULL OR TRIM(deployment_id) = ''
     OR feed_state_id IS NULL OR TRIM(feed_state_id) = ''
     OR effective_from IS NULL OR confirmed IS NULL
     OR (effective_to IS NOT NULL AND effective_to <= effective_from)
)
SELECT d.n + o.n + b.n + CASE WHEN (SELECT COUNT(*) FROM src) = 0 THEN 1 ELSE 0 END AS violation_count
FROM duplicate_keys d CROSS JOIN overlap_pairs o CROSS JOIN bad_rows b
