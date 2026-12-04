-- Hive. Accepted page-view evidence plus rejected ambiguous evidence. There is
-- no cross-session anonymous-cookie stitching. Membership evidence is bounded
-- at the purchase, never MAX(member) over a future-complete session.
WITH targets AS (
  SELECT * FROM {{STAGE}}history
  WHERE purchase_time >= {{ANALYSIS_START}} AND purchase_time < {{END}}
), cv_pairs AS (
  -- Separate equality joins avoid an OR/non-equi join requirement in Hive.
  SELECT o.order_key, s.event_key FROM targets o JOIN {{STAGE}}sessions s ON s.web_order_key = o.order_key
  WHERE {{ORDER_LINK}} AND s.event_kind = 'purchase_signal' AND s.event_time <= o.purchase_time
  UNION
  SELECT o.order_key, s.event_key FROM targets o JOIN {{STAGE}}sessions s ON s.event_key = o.purchase_event_key
  WHERE o.purchase_source = 'web' AND s.event_kind = 'purchase_signal' AND s.event_time <= o.purchase_time
), cv_evidence AS (
  SELECT o.order_key, o.purchase_time, s.event_key, s.session_key, s.browser_key,
         s.event_time, s.event_order, s.customer_key, s.identity_quality,
         CASE WHEN o.customer_key IS NOT NULL AND s.customer_key IS NOT NULL
                    AND o.customer_key <> s.customer_key THEN 1 ELSE 0 END AS member_conflict
  FROM cv_pairs p JOIN targets o ON p.order_key = o.order_key
  JOIN {{STAGE}}sessions s ON p.event_key = s.event_key
), reverse_cv AS (
  SELECT event_key, COUNT(DISTINCT order_key) AS order_count FROM cv_evidence GROUP BY event_key
), cv_stats AS (
  SELECT c.order_key, COUNT(DISTINCT c.session_key) AS cv_sessions,
         MIN(c.session_key) AS cv_session,
         MAX(CASE WHEN c.member_conflict = 1 OR c.identity_quality = 'ambiguous' OR r.order_count > 1
                  THEN 1 ELSE 0 END) AS cv_conflict,
         CASE WHEN MIN(c.event_time) = MAX(c.event_time) AND MAX(c.event_time) = MAX(c.purchase_time)
                    AND COUNT(c.event_order) = COUNT(*)
              THEN MIN(c.event_order) END AS cv_cutoff_order
  FROM cv_evidence c JOIN reverse_cv r ON c.event_key = r.event_key GROUP BY c.order_key
), member_sessions AS (
  SELECT DISTINCT o.order_key, s.session_key
  FROM targets o JOIN {{STAGE}}sessions s ON o.customer_key = s.customer_key
  WHERE {{MEMBER_LINK}} AND o.customer_key IS NOT NULL
    AND s.event_time >= o.purchase_time - {{LOOKBACK_MAX}} * 86400
    AND (s.event_time < o.purchase_time OR
         (s.event_time = o.purchase_time AND s.browser_key = o.browser_key
          AND s.event_order IS NOT NULL AND o.purchase_event_order IS NOT NULL
          AND s.event_order <= o.purchase_event_order))
), candidate_keys AS (
  SELECT order_key, session_key FROM member_sessions
  UNION
  SELECT order_key, session_key FROM cv_evidence
), session_browsers AS (
  SELECT session_key, MIN(browser_key) AS browser_key FROM {{STAGE}}sessions GROUP BY session_key
), contexts AS (
  SELECT k.order_key, k.session_key, o.purchase_time, o.customer_key,
         CASE WHEN c.cv_sessions = 1 AND c.cv_session = k.session_key THEN TRUE ELSE FALSE END AS is_cv_session,
         CASE WHEN c.cv_sessions > 1 OR c.cv_conflict = 1 THEN TRUE ELSE FALSE END AS cv_ambiguous,
         CASE WHEN o.browser_key = b.browser_key AND o.purchase_event_order IS NOT NULL
              THEN o.purchase_event_order
              WHEN c.cv_sessions = 1 AND c.cv_session = k.session_key THEN c.cv_cutoff_order END AS cutoff_order
  FROM candidate_keys k JOIN targets o ON k.order_key = o.order_key
  JOIN session_browsers b ON k.session_key = b.session_key
  LEFT JOIN cv_stats c ON k.order_key = c.order_key
), membership AS (
  SELECT c.order_key, c.session_key, COUNT(DISTINCT s.customer_key) AS member_count,
         MAX(s.customer_key) AS session_member,
         MAX(CASE WHEN s.identity_quality = 'ambiguous' THEN 1
                  WHEN c.customer_key IS NOT NULL AND s.customer_key IS NOT NULL
                       AND c.customer_key <> s.customer_key THEN 1 ELSE 0 END) AS member_conflict
  FROM contexts c JOIN {{STAGE}}sessions s ON c.session_key = s.session_key
  WHERE s.event_time < c.purchase_time
     OR (s.event_time = c.purchase_time AND s.event_order IS NOT NULL
         AND c.cutoff_order IS NOT NULL AND s.event_order <= c.cutoff_order)
     OR (s.event_time = c.purchase_time AND c.is_cv_session AND s.event_kind = 'purchase_signal'
         AND s.web_order_key = c.order_key)
  GROUP BY c.order_key, c.session_key
), candidates AS (
  SELECT c.order_key, c.purchase_time, s.event_key, s.event_time, s.event_order,
         c.cutoff_order AS purchase_cutoff_order, s.browser_key, s.customer_key AS event_customer_key, s.session_key,
         s.product_key, s.category_key, s.product_mapping_status, s.page_path,
         s.session_landing_time, s.session_landing_path, s.session_landing_product_key,
         s.session_landing_channel, s.session_landing_source, s.session_landing_medium,
         s.session_landing_campaign, s.session_left_censored,
         CASE WHEN c.cv_ambiguous OR COALESCE(m.member_conflict, 0) = 1 OR COALESCE(m.member_count, 0) > 1
                    OR s.identity_quality = 'ambiguous' THEN 'ambiguous'
              WHEN c.is_cv_session THEN 'order_id'
              WHEN {{MEMBER_LINK}} AND c.customer_key = s.customer_key THEN 'member_id'
              WHEN {{MEMBER_LINK}} AND {{SESSION_ENRICH}} AND m.member_count = 1
                   AND m.session_member = c.customer_key AND s.customer_key IS NULL THEN 'session_unique'
              ELSE 'none' END AS link_method
  FROM contexts c JOIN {{STAGE}}sessions s ON c.session_key = s.session_key
  LEFT JOIN membership m ON c.order_key = m.order_key AND c.session_key = m.session_key
  WHERE s.event_kind = 'page_view'
    AND s.event_time >= c.purchase_time - {{LOOKBACK_MAX}} * 86400
    AND (s.event_time < c.purchase_time OR
         (s.event_time = c.purchase_time AND s.event_order IS NOT NULL
          AND c.cutoff_order IS NOT NULL AND s.event_order < c.cutoff_order))
)
-- DIGDAG_INSERT_LINE
SELECT purchase_time AS time, order_key, purchase_time, event_key, event_time, event_order,
       purchase_cutoff_order, browser_key, event_customer_key, session_key, product_key, category_key,
       product_mapping_status, page_path, session_landing_time, session_landing_path,
       session_landing_product_key, session_landing_channel, session_landing_source,
       session_landing_medium, session_landing_campaign, session_left_censored,
       link_method, link_method NOT IN ('ambiguous', 'none') AS accepted,
       link_method = 'ambiguous' AS identity_ambiguous
FROM candidates WHERE link_method <> 'none'
UNION ALL
-- A rejected order-ID match must remain visible even when it has no candidate PV.
SELECT o.purchase_time, o.order_key, o.purchase_time,
       CAST(NULL AS STRING), CAST(NULL AS BIGINT), CAST(NULL AS BIGINT), CAST(NULL AS BIGINT),
       CAST(NULL AS STRING), CAST(NULL AS STRING), CAST(NULL AS STRING),
       CAST(NULL AS STRING), CAST(NULL AS STRING), CAST(NULL AS STRING), CAST(NULL AS STRING),
       CAST(NULL AS BIGINT), CAST(NULL AS STRING), CAST(NULL AS STRING), CAST(NULL AS STRING),
       CAST(NULL AS STRING), CAST(NULL AS STRING), CAST(NULL AS STRING), FALSE,
       'ambiguous', FALSE, TRUE
FROM targets o JOIN cv_stats c ON o.order_key = c.order_key
WHERE c.cv_sessions > 1 OR c.cv_conflict = 1
