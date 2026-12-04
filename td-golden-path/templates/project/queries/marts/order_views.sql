-- Hive. Distinct order/window/product facts, not order amounts over products.
WITH facts AS (
  SELECT p.order_key, p.window_days, p.purchase_time, l.event_time, l.event_order,
         l.browser_key, l.product_key
  FROM {{STAGE}}paths p JOIN {{STAGE}}links l ON p.order_key = l.order_key
  WHERE l.accepted AND l.product_key IS NOT NULL AND l.product_mapping_status = 'matched'
    AND l.event_time >= p.purchase_time - p.window_days * 86400
), second_quality AS (
  SELECT order_key, window_days, event_time,
         CASE WHEN COUNT(DISTINCT product_key) = 1 THEN TRUE
              WHEN COUNT(DISTINCT browser_key) = 1 AND COUNT(event_order) = COUNT(*)
                   AND COUNT(DISTINCT event_order) = COUNT(*) THEN TRUE ELSE FALSE END AS order_known
  FROM facts GROUP BY order_key, window_days, event_time
), products AS (
  SELECT order_key, window_days, MAX(purchase_time) AS purchase_time, product_key,
         MIN(event_time) AS first_view_time, MAX(event_time) AS last_view_time, COUNT(*) AS view_count
  FROM facts GROUP BY order_key, window_days, product_key
)
-- DIGDAG_INSERT_LINE
SELECT p.purchase_time AS time, {{RUN_ID}} AS run_id, p.order_key, p.window_days, p.product_key,
       p.first_view_time, p.last_view_time, p.view_count, q.order_known AS first_order_known
FROM products p JOIN second_quality q
  ON p.order_key = q.order_key AND p.window_days = q.window_days AND p.first_view_time = q.event_time
