-- Stage: one row per order from the staged lines (Hive). Amount policy is fixed by config purchase.order_amount_policy.
SELECT
  MAX(l.time) AS time
  , MAX(l.time) AS purchase_time
  , l.order_key
  , '{{ORDER_NAMESPACE}}' AS source_namespace
  , MAX(l.customer_key) AS customer_key
  , 'exact' AS order_key_quality
  , 'separate_purchase' AS purchase_source
  , {{ORDER_AMOUNT_AGG_SQL}} AS order_amount
  , MAX(l.currency) AS currency
  , 'effective' AS order_status
  , CASE
      WHEN SUM(CASE WHEN l.product_key IS NULL THEN 1 ELSE 0 END) = 0 THEN 'complete'
      WHEN SUM(CASE WHEN l.product_key IS NULL THEN 1 ELSE 0 END) = COUNT(*) THEN 'unknown'
      ELSE 'partial'
    END AS purchase_completeness
  , {{HISTORY_COMPLETE_SQL}} AS history_complete_before_order
  , MAX(l.source_updated_at) AS source_updated_at
  , MAX(l.source_partition_time) AS source_partition_time
  , CAST(NULL AS STRING) AS browser_key
  , CAST(NULL AS STRING) AS purchase_event_key
  , CAST(NULL AS BIGINT) AS purchase_event_order
FROM {{STAGE}}lines l
GROUP BY l.order_key
