-- Trino/presto. Mutually exclusive order-level cells; no item/pair revenue join.
SELECT CAST({{END}} AS BIGINT) AS time, {{RUN_ID}} AS run_id, window_days,
       COALESCE(channel, '__unknown__') AS channel, customer_status,
       COALESCE(interest_product_key, '__unknown__') AS interest_key,
       purchase_outcome, browse_type, COALESCE(currency, '__unknown__') AS currency,
       COUNT(*) AS order_count, CAST(SUM(order_amount) AS DECIMAL(38,2)) AS order_amount_sum,
       COUNT(order_amount) AS amount_known_count, COUNT(DISTINCT customer_key) AS unique_customers
FROM {{STAGE}}paths
GROUP BY window_days, COALESCE(channel, '__unknown__'), customer_status,
         COALESCE(interest_product_key, '__unknown__'), purchase_outcome, browse_type,
         COALESCE(currency, '__unknown__')
