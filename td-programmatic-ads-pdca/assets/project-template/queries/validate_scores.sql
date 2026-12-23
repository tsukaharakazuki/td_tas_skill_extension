WITH src AS (
  SELECT product_key FROM ${feature_database}.${feature_table}
  WHERE feature_as_of = ${as_of_epoch}
), out AS (
  SELECT * FROM ${output_database}.${candidate_table}
), checks AS (
  SELECT
    COUNT(*) AS output_rows,
    COUNT(DISTINCT product_key) AS distinct_keys,
    COALESCE(SUM(CASE
      WHEN product_key IS NULL OR TRIM(product_key) = '' OR eligible IS NULL
        OR growth_priority IS NULL OR growth_priority NOT IN (0, 1)
        OR (growth_score IS NOT NULL AND NOT (growth_score BETWEEN 0.0 AND 1.0))
        OR (growth_priority = 1 AND (NOT eligible OR growth_score IS NULL OR growth_score < ${priority_threshold}))
        OR (growth_score IS NULL AND growth_priority <> 0)
        OR growth_reason IS NULL
        OR growth_reason NOT IN ('ineligible', 'insufficient_features', 'below_threshold', 'capacity_limit', 'selected')
        OR (growth_priority = 1 AND growth_reason <> 'selected')
        OR (growth_priority = 0 AND growth_reason = 'selected')
        OR policy_version IS NULL OR policy_version <> '${policy_version}'
        OR feature_as_of IS NULL OR feature_as_of <> ${as_of_epoch}
      THEN 1 ELSE 0 END), 0) AS bad_rows,
    COALESCE(SUM(CASE WHEN eligible THEN 1 ELSE 0 END), 0) AS eligible_count,
    COALESCE(SUM(growth_priority), 0) AS selected_count
  FROM out
), key_difference AS (
  SELECT COUNT(*) AS mismatch_count
  FROM src s FULL OUTER JOIN out o ON s.product_key = o.product_key
  WHERE s.product_key IS NULL OR o.product_key IS NULL
)
SELECT c.bad_rows + (c.output_rows - c.distinct_keys)
       + ABS(c.output_rows - (SELECT COUNT(*) FROM src))
       + k.mismatch_count
       + CASE WHEN c.selected_count > FLOOR(CAST(c.eligible_count AS DECIMAL(20,0)) * CAST('${max_priority_share}' AS DECIMAL(18,17))) THEN 1 ELSE 0 END
       AS violation_count,
       c.output_rows, c.selected_count
FROM checks c CROSS JOIN key_difference k
