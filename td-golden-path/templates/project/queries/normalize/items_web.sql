-- Stage: empty item table for web_only (v1 has no item-level purchase source). Keeps the schema identical.
SELECT
  CAST(NULL AS BIGINT) AS time
  , CAST(NULL AS BIGINT) AS purchase_time
  , CAST(NULL AS STRING) AS order_key
  , CAST(NULL AS STRING) AS line_key
  , CAST(NULL AS STRING) AS product_key
  , CAST(NULL AS STRING) AS category_key
  , CAST(NULL AS DECIMAL(18,6)) AS quantity
  , CAST(NULL AS DECIMAL(18,2)) AS line_amount
  , 'unmapped' AS product_mapping_status
FROM {{STAGE}}web_events w
WHERE 1 = 0
