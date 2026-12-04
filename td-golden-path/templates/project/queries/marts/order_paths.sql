-- Hive. One row per ALL target orders x configured windows, including unknowns.
-- Sequence JSON uses products_utf8_hex (reversible UTF-8 hex), not unescaped IDs.
WITH windows AS (
  {{WINDOW_VALUES}}
), targets AS (
  SELECT o.*, CAST(w.window_days AS BIGINT) AS window_days
  FROM {{STAGE}}history o CROSS JOIN windows w
  WHERE o.purchase_time >= {{ANALYSIS_START}} AND o.purchase_time < {{END}}
), facts AS (
  SELECT l.*, t.window_days
  FROM targets t JOIN {{STAGE}}links l ON t.order_key = l.order_key
  WHERE l.accepted AND l.event_time >= t.purchase_time - t.window_days * 86400
), ambiguous AS (
  SELECT t.order_key, t.window_days, MAX(CASE WHEN l.identity_ambiguous THEN 1 ELSE 0 END) AS has_ambiguity
  FROM targets t JOIN {{STAGE}}links l ON t.order_key = l.order_key
  WHERE l.event_time IS NULL OR l.event_time >= t.purchase_time - t.window_days * 86400
  GROUP BY t.order_key, t.window_days
), fact_counts AS (
  SELECT order_key, window_days, COUNT(*) AS linked_event_count,
         MIN(event_time) AS first_page_time,
         MAX(CASE link_method WHEN 'order_id' THEN 3 WHEN 'member_id' THEN 2
                              WHEN 'session_unique' THEN 1 ELSE 0 END) AS method_rank,
         COUNT(DISTINCT CASE WHEN product_mapping_status = 'matched' THEN product_key END) AS distinct_view_products
  FROM facts GROUP BY order_key, window_days
), entry AS (
  SELECT f.order_key, f.window_days,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_key) END AS entry_session,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_path) END AS landing_path,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_channel) END AS channel,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_source) END AS source,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_medium) END AS medium,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_campaign) END AS campaign,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_time) END AS landing_time,
         CASE WHEN COUNT(DISTINCT f.session_key) = 1 THEN MAX(f.session_landing_product_key) END AS landing_product,
         MAX(CASE WHEN f.session_left_censored THEN 1 ELSE 0 END) AS left_censored
  FROM facts f JOIN fact_counts c ON f.order_key = c.order_key AND f.window_days = c.window_days
  WHERE f.event_time = c.first_page_time GROUP BY f.order_key, f.window_days
), product_facts AS (
  SELECT * FROM facts WHERE product_key IS NOT NULL AND product_mapping_status = 'matched'
), time_order AS (
  -- event_order is only comparable inside one browser. Any missing/duplicated
  -- order, or concurrent browsers, makes that second an unordered tie group.
  SELECT order_key, window_days, event_time,
         CASE WHEN COUNT(DISTINCT browser_key) = 1 AND COUNT(event_order) = COUNT(*)
                    AND COUNT(DISTINCT event_order) = COUNT(*) THEN 1 ELSE 0 END AS ordered_second
  FROM product_facts GROUP BY order_key, window_days, event_time
), grouped_products AS (
  SELECT DISTINCT f.order_key, f.window_days, f.event_time,
         CASE WHEN t.ordered_second = 1 THEN f.event_order ELSE CAST(0 AS BIGINT) END AS step_order,
         f.product_key
  FROM product_facts f JOIN time_order t
    ON f.order_key = t.order_key AND f.window_days = t.window_days AND f.event_time = t.event_time
), steps AS (
  SELECT order_key, window_days, event_time, step_order, COUNT(*) AS product_count,
         MAX(product_key) AS singleton_product,
         CONCAT('[', CONCAT_WS(',', SORT_ARRAY(COLLECT_SET(CONCAT('"', HEX(product_key), '"')))), ']') AS products_json
  FROM grouped_products GROUP BY order_key, window_days, event_time, step_order
), ranked_steps AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY order_key, window_days ORDER BY event_time, step_order) AS first_rank,
         LAG(products_json) OVER (PARTITION BY order_key, window_days ORDER BY event_time, step_order) AS previous_products
  FROM steps
), interest AS (
  SELECT order_key, window_days, event_time AS interest_time,
         CASE WHEN product_count = 1 THEN singleton_product END AS interest_product_key,
         product_count > 1 AS interest_tie
  FROM ranked_steps WHERE first_rank = 1
), collapsed AS (
  SELECT *, CONCAT('{"time":', CAST(event_time AS STRING), ',"products_utf8_hex":', products_json,
                   ',"order_known":', CASE WHEN product_count = 1 THEN 'true' ELSE 'false' END, '}') AS step_json
  FROM ranked_steps WHERE previous_products IS NULL OR previous_products <> products_json
), sequences AS (
  -- The window ORDER BY defines aggregation order; unordered collect_list is
  -- never used as an event sequence. No Top-N truncation or product-set proxy.
  SELECT order_key, window_days,
         CONCAT('[', CONCAT_WS(',', COLLECT_LIST(step_json) OVER (
           PARTITION BY order_key, window_days ORDER BY event_time, step_order
           ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)), ']') AS sequence_json,
         COUNT(*) OVER (PARTITION BY order_key, window_days) AS sequence_steps,
         MAX(CASE WHEN product_count > 1 THEN 1 ELSE 0 END) OVER (PARTITION BY order_key, window_days) AS has_ties,
         ROW_NUMBER() OVER (PARTITION BY order_key, window_days ORDER BY event_time, step_order) AS sequence_rank
  FROM collapsed
), purchase_products AS (
  SELECT DISTINCT order_key, product_key FROM {{NDB}}.gp_order_items
  WHERE time >= {{ANALYSIS_START}} AND time < {{END}}
    AND product_key IS NOT NULL AND product_mapping_status = 'matched'
), purchase_counts AS (
  SELECT order_key, COUNT(*) AS purchase_product_count FROM purchase_products GROUP BY order_key
), assembled AS (
  SELECT t.*, COALESCE(a.has_ambiguity, 0) = 1 AS identity_ambiguous,
         COALESCE(c.linked_event_count, CAST(0 AS BIGINT)) AS linked_event_count,
         COALESCE(c.distinct_view_products, CAST(0 AS BIGINT)) AS distinct_view_products,
         c.method_rank, e.entry_session, e.landing_path, e.channel, e.source, e.medium, e.campaign,
         e.landing_time, e.landing_product, e.left_censored,
         i.interest_product_key, i.interest_time, COALESCE(i.interest_tie, FALSE) AS interest_tie,
         COALESCE(pc.purchase_product_count, CAST(0 AS BIGINT)) AS purchase_product_count,
         pp.product_key IS NOT NULL AS interest_purchased,
         COALESCE(s.sequence_json, '[]') AS sequence_json,
         COALESCE(s.sequence_steps, CAST(0 AS BIGINT)) AS sequence_steps, COALESCE(s.has_ties, 0) = 1 AS sequence_has_ties
  FROM targets t
  LEFT JOIN ambiguous a ON t.order_key = a.order_key AND t.window_days = a.window_days
  LEFT JOIN fact_counts c ON t.order_key = c.order_key AND t.window_days = c.window_days
  LEFT JOIN entry e ON t.order_key = e.order_key AND t.window_days = e.window_days
  LEFT JOIN interest i ON t.order_key = i.order_key AND t.window_days = i.window_days
  LEFT JOIN purchase_counts pc ON t.order_key = pc.order_key
  LEFT JOIN purchase_products pp ON t.order_key = pp.order_key AND i.interest_product_key = pp.product_key
  LEFT JOIN sequences s ON t.order_key = s.order_key AND t.window_days = s.window_days AND s.sequence_rank = 1
), classified AS (
  SELECT *, CASE WHEN identity_ambiguous THEN 'identity_ambiguous'
                 WHEN linked_event_count = 0 THEN 'no_web_path'
                 WHEN COALESCE(purchase_completeness, 'unknown') = 'unknown' OR purchase_product_count = 0 THEN 'purchase_unknown'
                 WHEN purchase_completeness <> 'complete' THEN 'purchase_partial'
                 WHEN interest_tie THEN 'interest_tie'
                 WHEN interest_product_key IS NULL THEN 'no_interest' END AS unclassified_reason
  FROM assembled
)
-- DIGDAG_INSERT_LINE
SELECT purchase_time AS time, {{RUN_ID}} AS run_id, order_key, window_days, purchase_time,
       customer_key, order_key_quality, purchase_source, order_amount, currency,
       purchase_completeness, customer_status, observed_order_index, order_index,
       history_complete_before_order,
       CASE WHEN identity_ambiguous THEN 'ambiguous' WHEN method_rank = 3 THEN 'order_id'
            WHEN method_rank = 2 THEN 'member_id' WHEN method_rank = 1 THEN 'session_unique' ELSE 'none' END AS link_method,
       identity_ambiguous, linked_event_count > 0 AS web_linked, linked_event_count,
       entry_session, landing_path, COALESCE(channel, '__unknown__') AS channel,
       source, medium, campaign,
       CASE WHEN landing_time IS NOT NULL THEN landing_time < purchase_time - window_days * 86400 ELSE FALSE END AS entry_before_window,
       COALESCE(left_censored, 0) = 1 AS session_left_censored,
       interest_product_key,
       CASE WHEN interest_tie THEN 'ambiguous_first_product'
            WHEN interest_product_key IS NULL THEN 'none'
            WHEN interest_product_key = landing_product AND interest_time = landing_time
                 AND landing_time >= purchase_time - window_days * 86400 THEN 'session_landing'
            ELSE 'first_reliable_product' END AS interest_basis,
       interest_tie, distinct_view_products,
       CASE WHEN distinct_view_products = 1 THEN 'single_product' WHEN distinct_view_products > 1 THEN 'multi_product'
            ELSE 'no_observed_product' END AS browse_type,
       purchase_product_count,
       CASE WHEN unclassified_reason IS NOT NULL THEN 'unclassified'
            WHEN interest_purchased AND purchase_product_count = 1 THEN 'interest_only'
            WHEN interest_purchased THEN 'interest_plus_other' ELSE 'other_only' END AS purchase_outcome,
       unclassified_reason, sequence_json AS view_product_sequence_json, sequence_steps, sequence_has_ties
FROM classified
