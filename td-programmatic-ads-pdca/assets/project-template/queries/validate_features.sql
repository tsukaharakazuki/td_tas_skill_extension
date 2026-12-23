-- One frozen snapshot; all rows remain at the agreed product grain.
-- Missing feature values are allowed and produce NULL scores / priority 0.
WITH src AS (
  SELECT product_key, eligible, sales_velocity_norm, freshness_norm
  FROM ${feature_database}.${feature_table}
  WHERE feature_as_of = ${as_of_epoch}
), stats AS (
  SELECT COUNT(*) AS n,
         COUNT(DISTINCT product_key) AS distinct_keys,
         COALESCE(SUM(CASE WHEN product_key IS NULL OR TRIM(product_key) = ''
                          OR eligible IS NULL THEN 1 ELSE 0 END), 0) AS bad_keys,
         COALESCE(SUM(CASE
           WHEN (sales_velocity_norm IS NOT NULL AND NOT (sales_velocity_norm BETWEEN 0.0 AND 1.0))
             OR (freshness_norm IS NOT NULL AND NOT (freshness_norm BETWEEN 0.0 AND 1.0))
           THEN 1 ELSE 0 END), 0) AS bad_features
  FROM src
)
SELECT CASE WHEN n = 0 THEN 1 ELSE 0 END
       + (n - distinct_keys) + bad_keys + bad_features AS violation_count,
       n AS row_count, bad_keys, bad_features
FROM stats
