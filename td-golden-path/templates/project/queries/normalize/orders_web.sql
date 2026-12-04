-- Stage: one order per CV order id from the staged web events (Hive, web_only).
-- v1 limit: no order amount and no purchased-product list; completeness is always unknown.
SELECT
  MIN(w.time) AS time
  , MIN(w.time) AS purchase_time
  , w.web_order_key AS order_key
  , '{{ORDER_NAMESPACE}}' AS source_namespace
  , MAX(w.customer_key) AS customer_key
  , 'exact' AS order_key_quality
  , 'web' AS purchase_source
  , CAST(NULL AS DECIMAL(18,2)) AS order_amount
  , CAST(NULL AS STRING) AS currency
  , 'effective' AS order_status
  , 'unknown' AS purchase_completeness
  , {{HISTORY_COMPLETE_SQL}} AS history_complete_before_order
  , CAST(NULL AS BIGINT) AS source_updated_at
  , MAX(w.source_partition_time) AS source_partition_time
  , MIN(w.browser_key) AS browser_key
  , MIN(w.event_key) AS purchase_event_key
  , CAST(NULL AS BIGINT) AS purchase_event_order
FROM {{STAGE}}web_events w
WHERE w.web_order_key IS NOT NULL
GROUP BY w.web_order_key
