-- Trino/presto. Order sets are DISTINCT before joins. Every marginal and N
-- uses exactly the same channel/customer-status universe as its joint count.
-- This is association among purchased orders, never visitor conversion rate.
WITH purchase_products AS (
  SELECT DISTINCT order_key, product_key FROM {{NDB}}.gp_order_items
  WHERE time >= {{ANALYSIS_START}} AND time < {{END}}
    AND product_key IS NOT NULL AND product_mapping_status = 'matched'
), eligible_views AS (
  SELECT p.order_key, p.window_days, p.channel, p.customer_status
  FROM {{STAGE}}paths p
  WHERE p.web_linked AND p.distinct_view_products > 0 AND p.purchase_completeness = 'complete'
), view_universe AS (
  SELECT order_key, window_days, channel, customer_status FROM eligible_views
  UNION ALL
  SELECT order_key, window_days, '__all__', '__all__' FROM eligible_views
), view_keys AS (
  SELECT DISTINCT u.order_key, u.window_days, u.channel, u.customer_status, v.product_key
  FROM view_universe u JOIN {{STAGE}}views v ON u.order_key = v.order_key AND u.window_days = v.window_days
), view_purchase_keys AS (
  SELECT u.order_key, u.window_days, u.channel, u.customer_status, p.product_key
  FROM view_universe u JOIN purchase_products p ON u.order_key = p.order_key
), view_n AS (
  SELECT window_days, channel, customer_status, COUNT(*) AS universe_orders
  FROM view_universe GROUP BY window_days, channel, customer_status
), view_a AS (
  SELECT window_days, channel, customer_status, product_key, COUNT(*) AS antecedent_orders
  FROM view_keys GROUP BY window_days, channel, customer_status, product_key
), view_b AS (
  SELECT window_days, channel, customer_status, product_key, COUNT(*) AS consequent_orders
  FROM view_purchase_keys GROUP BY window_days, channel, customer_status, product_key
), view_joint AS (
  SELECT a.window_days, a.channel, a.customer_status, a.product_key AS product_a,
         b.product_key AS product_b, COUNT(*) AS joint_orders
  FROM view_keys a JOIN view_purchase_keys b
    ON a.order_key = b.order_key AND a.window_days = b.window_days
      AND a.channel = b.channel AND a.customer_status = b.customer_status
  GROUP BY a.window_days, a.channel, a.customer_status, a.product_key, b.product_key
), co_universe AS (
  -- No 7/30 duplication. ALL complete orders, including orders with no Web path.
  SELECT order_key, '__all__' AS customer_status FROM {{STAGE}}history
  WHERE purchase_time >= {{ANALYSIS_START}} AND purchase_time < {{END}}
    AND purchase_completeness = 'complete'
), co_keys AS (
  SELECT u.order_key, u.customer_status, p.product_key
  FROM co_universe u JOIN purchase_products p ON u.order_key = p.order_key
), co_n AS (
  SELECT customer_status, COUNT(*) AS universe_orders FROM co_universe GROUP BY customer_status
), co_marginal AS (
  SELECT customer_status, product_key, COUNT(*) AS product_orders
  FROM co_keys GROUP BY customer_status, product_key
), co_joint AS (
  SELECT a.customer_status, a.product_key AS product_a, b.product_key AS product_b, COUNT(*) AS joint_orders
  FROM co_keys a JOIN co_keys b ON a.order_key = b.order_key AND a.product_key < b.product_key
  GROUP BY a.customer_status, a.product_key, b.product_key
), counts AS (
  SELECT 'view_purchase' AS pair_type, j.window_days, j.channel, j.customer_status,
         j.product_a, j.product_b, j.joint_orders, a.antecedent_orders, b.consequent_orders, n.universe_orders
  FROM view_joint j
  JOIN view_a a ON j.window_days = a.window_days AND j.channel = a.channel
    AND j.customer_status = a.customer_status AND j.product_a = a.product_key
  JOIN view_b b ON j.window_days = b.window_days AND j.channel = b.channel
    AND j.customer_status = b.customer_status AND j.product_b = b.product_key
  JOIN view_n n ON j.window_days = n.window_days AND j.channel = n.channel AND j.customer_status = n.customer_status
  UNION ALL
  SELECT 'co_purchase', CAST(0 AS BIGINT), '__all__', j.customer_status, j.product_a, j.product_b,
         j.joint_orders, a.product_orders, b.product_orders, n.universe_orders
  FROM co_joint j
  JOIN co_marginal a ON j.customer_status = a.customer_status AND j.product_a = a.product_key
  JOIN co_marginal b ON j.customer_status = b.customer_status AND j.product_b = b.product_key
  JOIN co_n n ON j.customer_status = n.customer_status
)
SELECT CAST({{END}} AS BIGINT) AS time, {{RUN_ID}} AS run_id, pair_type, window_days, channel,
       customer_status, product_a, product_b, joint_orders, antecedent_orders, consequent_orders, universe_orders,
       CAST(joint_orders AS DOUBLE) / NULLIF(universe_orders, 0) AS support,
       CAST(joint_orders AS DOUBLE) / NULLIF(antecedent_orders, 0) AS confidence,
       CAST(joint_orders AS DOUBLE) / NULLIF(consequent_orders, 0) AS reverse_confidence,
       (CAST(joint_orders AS DOUBLE) / NULLIF(antecedent_orders, 0)) /
         NULLIF(CAST(consequent_orders AS DOUBLE) / NULLIF(universe_orders, 0), 0.0) AS lift,
       joint_orders < {{MIN_SUPPORT}} AS low_support
FROM counts
