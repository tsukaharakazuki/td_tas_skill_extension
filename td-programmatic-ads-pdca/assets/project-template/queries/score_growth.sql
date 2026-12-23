-- TD Trino via td> engine: presto. SELECT only; td> adds the output DDL.
-- An example of ONE objective. Generate independent score/flag/rank for each
-- additional objective, and compare against score_reference.py on the same data.
WITH src AS (
  SELECT product_key, eligible, sales_velocity_norm, freshness_norm
  FROM ${feature_database}.${feature_table}
  WHERE feature_as_of = ${as_of_epoch}
), scored AS (
  SELECT product_key, eligible,
    CASE WHEN sales_velocity_norm IS NULL OR freshness_norm IS NULL THEN CAST(NULL AS DOUBLE)
         ELSE (CAST(sales_velocity_norm AS DOUBLE) * ${sales_weight}
               + CAST(freshness_norm AS DOUBLE) * ${freshness_weight})
              / (${sales_weight} + ${freshness_weight})
    END AS growth_score
  FROM src
), population AS (
  SELECT COUNT(*) AS eligible_count FROM scored WHERE eligible
), qualified AS (
  SELECT product_key,
         ROW_NUMBER() OVER (ORDER BY growth_score DESC, product_key ASC) AS priority_order
  FROM scored
  WHERE eligible AND growth_score >= ${priority_threshold}
), combined AS (
  SELECT s.*, q.priority_order,
    CAST(FLOOR(CAST(p.eligible_count AS DECIMAL(20,0))
      * CAST('${max_priority_share}' AS DECIMAL(18,17))) AS BIGINT) AS capacity
  FROM scored s
  CROSS JOIN population p
  LEFT JOIN qualified q ON s.product_key = q.product_key
)
SELECT ${as_of_epoch} AS time,
       ${as_of_epoch} AS feature_as_of,
       '${policy_version}' AS policy_version,
       product_key,
       eligible,
       growth_score,
       CASE WHEN eligible AND priority_order <= capacity THEN 1 ELSE 0 END AS growth_priority,
       CASE WHEN growth_score IS NULL THEN 'insufficient_features'
            WHEN NOT eligible THEN 'ineligible'
            WHEN growth_score < ${priority_threshold} THEN 'below_threshold'
            WHEN priority_order <= capacity THEN 'selected'
            ELSE 'capacity_limit' END AS growth_reason
FROM combined
