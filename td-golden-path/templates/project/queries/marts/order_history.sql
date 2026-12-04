-- Hive. Read all retained effective history, not just the 90-day report range.
-- Same-second orders without real order evidence are deliberately not ranked.
WITH orders AS (
  SELECT * FROM {{NDB}}.gp_orders
  WHERE time < {{END}} AND purchase_time < {{END}} AND order_status = 'effective'
), timestamp_counts AS (
  SELECT customer_key, purchase_time, COUNT(*) AS simultaneous_orders,
         SUM(CASE WHEN order_key_quality = 'exact' THEN 1 ELSE 0 END) AS exact_orders
  FROM orders WHERE customer_key IS NOT NULL GROUP BY customer_key, purchase_time
), prior_counts AS (
  SELECT customer_key, purchase_time, simultaneous_orders,
         COALESCE(SUM(simultaneous_orders) OVER (
           PARTITION BY customer_key ORDER BY purchase_time ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
         ), 0) AS prior_orders,
         COALESCE(SUM(exact_orders) OVER (
           PARTITION BY customer_key ORDER BY purchase_time ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
         ), 0) AS prior_exact_orders
  FROM timestamp_counts
)
-- DIGDAG_INSERT_LINE
SELECT o.time, o.purchase_time, o.order_key, o.source_namespace, o.customer_key,
       o.order_key_quality, o.purchase_source, o.order_amount, o.currency,
       o.order_status, o.purchase_completeness,
       (COALESCE(o.history_complete_before_order, FALSE) OR {{LIFETIME_HISTORY}}) AS history_complete_before_order,
       o.source_updated_at, o.source_partition_time, o.browser_key,
       o.purchase_event_key, o.purchase_event_order,
       CASE WHEN o.customer_key IS NOT NULL AND p.simultaneous_orders = 1
            THEN p.prior_orders + 1 END AS observed_order_index,
       CASE WHEN o.customer_key IS NOT NULL AND p.simultaneous_orders = 1 AND o.order_key_quality = 'exact'
                  AND p.prior_orders = p.prior_exact_orders
                  AND (COALESCE(o.history_complete_before_order, FALSE) OR {{LIFETIME_HISTORY}})
            THEN p.prior_orders + 1 END AS order_index,
       CASE WHEN o.customer_key IS NULL THEN 'unknown'
            WHEN p.prior_exact_orders > 0 THEN 'existing'
            WHEN p.simultaneous_orders = 1 AND o.order_key_quality = 'exact'
                 AND p.prior_orders = 0 AND (COALESCE(o.history_complete_before_order, FALSE) OR {{LIFETIME_HISTORY}})
                 THEN 'new' ELSE 'unknown' END AS customer_status,
       COALESCE(p.prior_orders, CAST(0 AS BIGINT)) AS prior_observed_orders,
       COALESCE(p.simultaneous_orders, CAST(1 AS BIGINT)) AS simultaneous_orders
FROM orders o LEFT JOIN prior_counts p
  ON o.customer_key = p.customer_key AND o.purchase_time = p.purchase_time
