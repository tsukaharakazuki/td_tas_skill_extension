-- Stage: valid purchase lines in the replacement window (Hive, purchase_join only).
-- One output row per source line. Identical legitimate lines are kept (line_key comes from the source line id).
SELECT
  CAST({{PURCHASE_TIME_EXPR}} AS BIGINT) AS time
  , CONCAT('{{ORDER_NAMESPACE}}', ':', CAST({{PURCHASE_ORDER_ID_EXPR}} AS STRING)) AS order_key
  , CONCAT('{{ORDER_NAMESPACE}}', ':', CAST({{PURCHASE_ORDER_ID_EXPR}} AS STRING), ':', CAST({{PURCHASE_LINE_ID_EXPR}} AS STRING)) AS line_key
  , CAST({{PURCHASE_CUSTOMER_EXPR}} AS STRING) AS customer_key
  , CAST({{PURCHASE_PRODUCT_EXPR}} AS STRING) AS product_key
  , CAST(NULL AS STRING) AS category_key
  , CAST({{PURCHASE_QUANTITY_SQL}} AS DECIMAL(18,6)) AS quantity
  , CAST({{PURCHASE_LINE_AMOUNT_SQL}} AS DECIMAL(18,2)) AS line_amount
  , CAST({{PURCHASE_ORDER_AMOUNT_SQL}} AS DECIMAL(18,2)) AS order_amount
  , CAST('{{CURRENCY}}' AS STRING) AS currency
  , CAST(src.time AS BIGINT) AS source_partition_time
  , CAST(NULL AS BIGINT) AS source_updated_at
  , CASE WHEN {{PURCHASE_PRODUCT_EXPR}} IS NULL THEN 'unmapped' ELSE 'matched' END AS product_mapping_status
FROM {{PURCHASE_TABLE}} src
WHERE TD_TIME_RANGE(src.time, '${replace_start}', '${replace_end}', '{{TZ}}')
  AND ({{PURCHASE_VALID_LINE_SQL}})
  AND ({{PURCHASE_VALID_ORDER_SQL}})
