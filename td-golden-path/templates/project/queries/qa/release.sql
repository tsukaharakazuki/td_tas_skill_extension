-- Trino/presto. Create {{STAGE}}qa_release, inspect ALL hard rows, then append
-- final global mart tables. A zero-row candidate is valid when inputs are empty.
WITH windows AS (
  {{WINDOW_VALUES}}
), target_orders AS (
  SELECT * FROM {{STAGE}}history
  WHERE purchase_time >= {{ANALYSIS_START}} AND purchase_time < {{END}}
), expected_keys AS (
  SELECT o.order_key, CAST(w.window_days AS BIGINT) AS window_days FROM target_orders o CROSS JOIN windows w
), actual_keys AS (
  SELECT order_key, window_days FROM {{STAGE}}paths GROUP BY order_key, window_days
), expected_views AS (
  SELECT p.order_key, p.window_days, l.product_key
  FROM {{STAGE}}paths p JOIN {{STAGE}}links l ON p.order_key = l.order_key
  WHERE l.accepted AND l.product_key IS NOT NULL AND l.product_mapping_status = 'matched'
    AND l.event_time >= p.purchase_time - p.window_days * 86400
  GROUP BY p.order_key, p.window_days, l.product_key
), expected_summary AS (
  SELECT window_days, COALESCE(channel, '__unknown__') AS channel, customer_status,
         COALESCE(interest_product_key, '__unknown__') AS interest_key, purchase_outcome, browse_type,
         COALESCE(currency, '__unknown__') AS currency, COUNT(*) AS order_count,
         CAST(SUM(order_amount) AS DECIMAL(38,2)) AS order_amount_sum,
         COUNT(order_amount) AS amount_known_count, COUNT(DISTINCT customer_key) AS unique_customers
  FROM {{STAGE}}paths GROUP BY window_days, COALESCE(channel, '__unknown__'), customer_status,
       COALESCE(interest_product_key, '__unknown__'), purchase_outcome, browse_type, COALESCE(currency, '__unknown__')
), summary_diff AS (
  SELECT 1 AS mismatch FROM expected_summary e FULL OUTER JOIN {{STAGE}}summary s
    ON e.window_days = s.window_days AND e.channel = s.channel AND e.customer_status = s.customer_status
       AND e.interest_key = s.interest_key AND e.purchase_outcome = s.purchase_outcome
       AND e.browse_type = s.browse_type AND e.currency = s.currency
  WHERE e.order_count IS DISTINCT FROM s.order_count OR e.order_amount_sum IS DISTINCT FROM s.order_amount_sum
     OR e.amount_known_count IS DISTINCT FROM s.amount_known_count OR e.unique_customers IS DISTINCT FROM s.unique_customers
), view_universes AS (
  SELECT window_days, channel, customer_status, COUNT(*) AS n FROM {{STAGE}}paths
  WHERE web_linked AND distinct_view_products > 0 AND purchase_completeness = 'complete'
  GROUP BY window_days, channel, customer_status
  UNION ALL
  SELECT window_days, '__all__', '__all__', COUNT(*) FROM {{STAGE}}paths
  WHERE web_linked AND distinct_view_products > 0 AND purchase_completeness = 'complete'
  GROUP BY window_days
), purchase_products AS (
  SELECT DISTINCT order_key, product_key FROM {{NDB}}.gp_order_items
  WHERE time >= {{ANALYSIS_START}} AND time < {{END}}
    AND product_key IS NOT NULL AND product_mapping_status = 'matched'
), pair_view_members AS (
  SELECT v.order_key, v.window_days, p.channel, p.customer_status, v.product_key
  FROM expected_views v JOIN {{STAGE}}paths p ON v.order_key = p.order_key AND v.window_days = p.window_days
  WHERE p.web_linked AND p.distinct_view_products > 0 AND p.purchase_completeness = 'complete'
  UNION ALL
  SELECT v.order_key, v.window_days, '__all__', '__all__', v.product_key
  FROM expected_views v JOIN {{STAGE}}paths p ON v.order_key = p.order_key AND v.window_days = p.window_days
  WHERE p.web_linked AND p.distinct_view_products > 0 AND p.purchase_completeness = 'complete'
), expected_pairs AS (
  SELECT 'view_purchase' AS pair_type, v.window_days, v.channel, v.customer_status,
         v.product_key AS product_a, b.product_key AS product_b, COUNT(*) AS joint_orders
  FROM pair_view_members v JOIN purchase_products b ON v.order_key = b.order_key
  GROUP BY v.window_days, v.channel, v.customer_status, v.product_key, b.product_key
  UNION ALL
  SELECT 'co_purchase', CAST(0 AS BIGINT), '__all__', '__all__', a.product_key, b.product_key, COUNT(*)
  FROM target_orders o JOIN purchase_products a ON o.order_key = a.order_key
  JOIN purchase_products b ON o.order_key = b.order_key AND a.product_key < b.product_key
  WHERE o.purchase_completeness = 'complete' GROUP BY a.product_key, b.product_key
), pair_key_diff AS (
  SELECT 1 AS mismatch FROM expected_pairs e FULL OUTER JOIN {{STAGE}}pairs p
    ON e.pair_type = p.pair_type AND e.window_days = p.window_days AND e.channel = p.channel
      AND e.customer_status = p.customer_status AND e.product_a = p.product_a AND e.product_b = p.product_b
  WHERE e.joint_orders IS DISTINCT FROM p.joint_orders
), view_key_diff AS (
  SELECT 1 AS mismatch FROM expected_views e FULL OUTER JOIN {{STAGE}}views v
    ON e.order_key = v.order_key AND e.window_days = v.window_days AND e.product_key = v.product_key
  WHERE e.product_key IS NULL OR v.product_key IS NULL
), metrics AS (
  SELECT 'rowcount_gp_order_paths' AS check_id, 'gp_order_paths' AS scope, 'hard' AS severity,
         CAST((SELECT COUNT(*) FROM {{STAGE}}paths) AS DOUBLE) AS actual,
         CAST((SELECT COUNT(*) FROM expected_keys) AS DOUBLE) AS expected,
         'All effective target orders x windows retained' AS message
  UNION ALL SELECT 'rowcount_gp_order_views', 'gp_order_views', 'hard',
    CAST((SELECT COUNT(*) FROM {{STAGE}}views) AS DOUBLE), CAST((SELECT COUNT(*) FROM expected_views) AS DOUBLE), 'Distinct known-view product facts'
  UNION ALL SELECT 'rowcount_gp_summary', 'gp_summary', 'hard',
    CAST((SELECT COUNT(*) FROM {{STAGE}}summary) AS DOUBLE), CAST((SELECT COUNT(*) FROM expected_summary) AS DOUBLE), 'Exclusive summary cells'
  UNION ALL SELECT 'rowcount_gp_pairs', 'gp_pairs', 'hard',
    CAST((SELECT COUNT(*) FROM {{STAGE}}pairs) AS DOUBLE), CAST((SELECT COUNT(*) FROM expected_pairs) AS DOUBLE), 'Expected association cells; empty pair sets are permitted when no qualifying pair exists'
  UNION ALL SELECT 'pair_key_reconciliation', 'release', 'hard', CAST((SELECT COUNT(*) FROM pair_key_diff) AS DOUBLE),
    0.0, 'No missing/extra pair or incorrect joint count'
  UNION ALL SELECT 'view_key_reconciliation', 'release', 'hard', CAST((SELECT COUNT(*) FROM view_key_diff) AS DOUBLE),
    0.0, 'No missing/extra order/window/product key'
  UNION ALL SELECT 'missing_order_windows', 'release', 'hard', CAST((
    SELECT COUNT(*) FROM expected_keys e LEFT JOIN actual_keys a ON e.order_key = a.order_key AND e.window_days = a.window_days
    WHERE a.order_key IS NULL) AS DOUBLE), 0.0, 'No target order/window may disappear'
  UNION ALL SELECT 'unexpected_order_windows', 'release', 'hard', CAST((
    SELECT COUNT(*) FROM actual_keys a LEFT JOIN expected_keys e ON e.order_key = a.order_key AND e.window_days = a.window_days
    WHERE e.order_key IS NULL) AS DOUBLE), 0.0, 'No extra order/window may appear'
  UNION ALL SELECT 'duplicate_paths', 'release', 'hard', CAST((
    SELECT COUNT(*) FROM {{STAGE}}paths) - (SELECT COUNT(*) FROM actual_keys) AS DOUBLE), 0.0, 'Unique order/window grain'
  UNION ALL SELECT 'duplicate_views', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}views) - (
    SELECT COUNT(*) FROM (SELECT order_key, window_days, product_key FROM {{STAGE}}views GROUP BY 1,2,3) x) AS DOUBLE), 0.0, 'Unique order/window/product grain'
  UNION ALL SELECT 'duplicate_pairs', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}pairs) - (
    SELECT COUNT(*) FROM (SELECT pair_type, window_days, channel, customer_status, product_a, product_b
      FROM {{STAGE}}pairs GROUP BY 1,2,3,4,5,6) x) AS DOUBLE), 0.0, 'Unique pair grain'
  UNION ALL SELECT 'mixed_runs', 'release', 'hard', CAST((SELECT COUNT(*) FROM (
    SELECT run_id FROM {{STAGE}}paths UNION ALL SELECT run_id FROM {{STAGE}}views
    UNION ALL SELECT run_id FROM {{STAGE}}summary UNION ALL SELECT run_id FROM {{STAGE}}pairs) r
    WHERE run_id IS NULL OR run_id <> {{RUN_ID}}) AS DOUBLE), 0.0, 'One immutable run across all outputs'
  UNION ALL SELECT 'purchase_after_event', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}links
    WHERE accepted AND (event_key IS NULL OR event_time IS NULL OR purchase_time IS NULL OR event_time > purchase_time OR
      (event_time = purchase_time AND (event_order IS NULL OR purchase_cutoff_order IS NULL OR event_order >= purchase_cutoff_order)))) AS DOUBLE),
    0.0, 'Same-second page views require proven pre-purchase order'
  UNION ALL SELECT 'invalid_view_times', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}views v
    LEFT JOIN {{STAGE}}paths p ON v.order_key = p.order_key AND v.window_days = p.window_days
    WHERE p.order_key IS NULL OR v.first_view_time IS NULL OR v.last_view_time IS NULL OR v.view_count IS NULL
      OR v.first_view_time < p.purchase_time - p.window_days * 86400
      OR v.last_view_time > p.purchase_time OR v.first_view_time > v.last_view_time OR v.view_count <= 0) AS DOUBLE),
    0.0, 'Views confined to their purchase window'
  UNION ALL SELECT 'outcome_partition', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths
    WHERE purchase_outcome IS NULL OR purchase_outcome NOT IN ('interest_only','interest_plus_other','other_only','unclassified')
       OR (purchase_outcome = 'unclassified' AND unclassified_reason IS NULL)
       OR (purchase_outcome <> 'unclassified' AND unclassified_reason IS NOT NULL)) AS DOUBLE), 0.0, 'Exactly three classified outcomes plus unknown'
  UNION ALL SELECT 'partial_purchase_classified', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths
    WHERE purchase_outcome <> 'unclassified' AND (purchase_completeness <> 'complete' OR interest_product_key IS NULL
      OR interest_tie OR identity_ambiguous OR NOT web_linked OR purchase_product_count = 0)) AS DOUBLE),
    0.0, 'No incomplete or ambiguous order in a definite outcome'
  UNION ALL SELECT 'complete_purchase_without_products', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths
    WHERE purchase_completeness = 'complete' AND purchase_product_count = 0) AS DOUBLE), 0.0, 'Complete purchase sets require known products'
  UNION ALL SELECT 'path_source_headers', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths p
    JOIN target_orders o ON p.order_key = o.order_key
    WHERE p.purchase_time IS DISTINCT FROM o.purchase_time OR p.time IS DISTINCT FROM o.purchase_time
       OR p.order_amount IS DISTINCT FROM o.order_amount OR p.currency IS DISTINCT FROM o.currency
       OR p.customer_key IS DISTINCT FROM o.customer_key OR p.purchase_completeness IS DISTINCT FROM o.purchase_completeness
       OR p.customer_status IS DISTINCT FROM o.customer_status OR p.order_index IS DISTINCT FROM o.order_index) AS DOUBLE),
    0.0, 'Order amounts, time, completeness, identity, and history are unchanged across windows'
  UNION ALL SELECT 'estimated_cv_frequency', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths
    WHERE order_key_quality <> 'exact' AND order_index IS NOT NULL) AS DOUBLE),
    0.0, 'Estimated CVs do not claim real lifetime order frequency'
  UNION ALL SELECT 'outcome_product_membership', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths p
    LEFT JOIN purchase_products b ON p.order_key = b.order_key AND p.interest_product_key = b.product_key
    WHERE p.purchase_outcome <> 'unclassified' AND p.purchase_outcome IS DISTINCT FROM
      CASE WHEN b.product_key IS NULL THEN 'other_only' WHEN p.purchase_product_count = 1 THEN 'interest_only'
        ELSE 'interest_plus_other' END) AS DOUBLE), 0.0, 'Outcome agrees with distinct complete purchase set'
  UNION ALL SELECT 'path_view_product_counts', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths p
    LEFT JOIN (SELECT order_key, window_days, COUNT(*) AS n FROM expected_views GROUP BY 1,2) v
      ON p.order_key = v.order_key AND p.window_days = v.window_days
    WHERE p.distinct_view_products IS DISTINCT FROM COALESCE(v.n,0)) AS DOUBLE),
    0.0, 'Distinct product counts reconcile to eligible known views'
  UNION ALL SELECT 'browse_partition', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}paths
    WHERE browse_type IS DISTINCT FROM CASE WHEN distinct_view_products = 0 THEN 'no_observed_product'
      WHEN distinct_view_products = 1 THEN 'single_product' ELSE 'multi_product' END) AS DOUBLE), 0.0, 'Browse type uses observed products, not basket size'
  UNION ALL SELECT 'summary_reconciliation', 'release', 'hard', CAST((SELECT COUNT(*) FROM summary_diff) AS DOUBLE),
    0.0, 'Counts, known amounts, currency-separated revenue, and exact cell customers reconcile'
  UNION ALL SELECT 'pair_count_bounds', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}pairs
    WHERE joint_orders <= 0 OR joint_orders > antecedent_orders OR joint_orders > consequent_orders
      OR antecedent_orders > universe_orders OR consequent_orders > universe_orders OR universe_orders <= 0) AS DOUBLE),
    0.0, 'Joint <= both marginals <= same-universe N'
  UNION ALL SELECT 'pair_ratio_consistency', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}pairs
    WHERE support IS NULL OR confidence IS NULL OR reverse_confidence IS NULL OR lift IS NULL
      OR ABS(support - CAST(joint_orders AS DOUBLE) / NULLIF(universe_orders,0)) > 0.000000001
      OR ABS(confidence - CAST(joint_orders AS DOUBLE) / NULLIF(antecedent_orders,0)) > 0.000000001
      OR ABS(reverse_confidence - CAST(joint_orders AS DOUBLE) / NULLIF(consequent_orders,0)) > 0.000000001
      OR ABS(lift - (CAST(joint_orders AS DOUBLE) / NULLIF(antecedent_orders,0)) /
        NULLIF(CAST(consequent_orders AS DOUBLE) / NULLIF(universe_orders,0),0.0)) > 0.000000001
      OR low_support IS DISTINCT FROM (joint_orders < {{MIN_SUPPORT}})) AS DOUBLE), 0.0, 'Association ratios independently checked from counts'
  UNION ALL SELECT 'pair_universe', 'release', 'hard', CAST((SELECT COUNT(*) FROM {{STAGE}}pairs p
    LEFT JOIN view_universes u ON p.window_days = u.window_days AND p.channel = u.channel AND p.customer_status = u.customer_status
    WHERE (p.pair_type = 'view_purchase' AND (u.n IS NULL OR p.universe_orders <> u.n))
       OR (p.pair_type = 'co_purchase' AND (p.window_days <> 0 OR p.channel <> '__all__' OR p.customer_status <> '__all__'
           OR p.product_a >= p.product_b OR p.universe_orders <> (SELECT COUNT(*) FROM target_orders WHERE purchase_completeness = 'complete')))
       OR p.pair_type NOT IN ('view_purchase','co_purchase')) AS DOUBLE), 0.0, 'Separate Web-positive and all-complete-order universes'
  UNION ALL SELECT 'low_support_pairs', 'release', 'warning', CAST((SELECT COUNT(*) FROM {{STAGE}}pairs WHERE low_support) AS DOUBLE),
    0.0, 'Small pair support is a warning, not evidence of causal or incremental effect'
  UNION ALL SELECT 'identity_ambiguous_orders', 'release', 'warning', CAST((SELECT COUNT(*) FROM {{STAGE}}paths WHERE identity_ambiguous) AS DOUBLE),
    0.0, 'Ambiguous identity evidence was blocked'
  UNION ALL SELECT 'left_censored_paths', 'release', 'warning', CAST((SELECT COUNT(*) FROM {{STAGE}}paths WHERE session_left_censored) AS DOUBLE),
    0.0, 'Session beginning may precede scanned context'
  UNION ALL SELECT 'interest_ties', 'release', 'warning', CAST((SELECT COUNT(*) FROM {{STAGE}}paths WHERE interest_tie) AS DOUBLE),
    0.0, 'First-product order is unresolvable; known view sets remain usable'
  UNION ALL SELECT 'unknown_customer_status', 'release', 'warning', CAST((SELECT COUNT(*) FROM {{STAGE}}paths WHERE customer_status = 'unknown') AS DOUBLE),
    0.0, 'Absent prior orders alone do not prove a new customer'
)
SELECT CAST({{END}} AS BIGINT) AS time, {{RUN_ID}} AS run_id, check_id, scope, severity, actual, expected,
       CASE WHEN actual = expected THEN 'pass' WHEN severity = 'hard' THEN 'fail' ELSE 'warn' END AS status, message
FROM metrics
