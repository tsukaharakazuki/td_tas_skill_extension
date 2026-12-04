-- Hive. Per-browser sessionization; member identity never defines a session.
-- SDK session IDs are assumed verified by the adapter. The first observed SDK
-- session is conservatively left-censored; inactivity sessions need a full gap.
WITH scanned AS (
  SELECT event_time, event_key, browser_key, customer_key, source_session_id,
         event_kind, event_order, page_host, page_path, product_key, category_key,
         source, medium, campaign, channel, channel_rule_version, web_order_key,
         identity_quality, product_mapping_status,
         LAG(event_time) OVER (PARTITION BY browser_key ORDER BY event_time, event_key) AS previous_time,
         MIN(event_time) OVER (PARTITION BY browser_key) AS browser_first_time
  FROM {{NDB}}.gp_web_events
  WHERE time >= {{WEB_SCAN_START}} AND time < {{END}}
    AND event_time >= {{WEB_SCAN_START}} AND event_time < {{END}}
    AND browser_key IS NOT NULL
), boundaries AS (
  SELECT *, CASE WHEN previous_time IS NULL OR event_time - previous_time >= {{SESSION_TIMEOUT}}
                 THEN 1 ELSE 0 END AS new_session
  FROM scanned
), numbered AS (
  SELECT *, SUM(new_session) OVER (
    PARTITION BY browser_key ORDER BY event_time, event_key ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
  ) AS inactivity_session
  FROM boundaries
), keyed AS (
  SELECT *, CONCAT(CAST(LENGTH(browser_key) AS STRING), ':', browser_key,
     CASE WHEN source_session_id IS NOT NULL
          THEN CONCAT(':sdk:', CAST(LENGTH(source_session_id) AS STRING), ':', source_session_id)
          ELSE CONCAT(':gap:', CAST(inactivity_session AS STRING)) END) AS session_key
  FROM numbered
), starts AS (
  SELECT session_key, MIN(event_time) AS session_start_time,
         MIN(CASE WHEN event_kind = 'page_view' THEN event_time END) AS session_landing_time,
         MAX(CASE WHEN source_session_id IS NOT NULL AND event_time = browser_first_time THEN 1
                  WHEN source_session_id IS NULL AND event_time = browser_first_time
                    AND event_time < {{WEB_SCAN_START}} + {{SESSION_TIMEOUT}} THEN 1 ELSE 0 END) AS censored
  FROM keyed GROUP BY session_key
), landing_candidates AS (
  SELECT k.* FROM keyed k JOIN starts s ON k.session_key = s.session_key
  WHERE k.event_kind = 'page_view' AND k.event_time = s.session_landing_time
), landing_order AS (
  SELECT session_key, MIN(event_order) AS first_order,
         CASE WHEN COUNT(event_order) = COUNT(*) AND COUNT(DISTINCT event_order) = COUNT(*)
              THEN 1 ELSE 0 END AS ordered_second
  FROM landing_candidates GROUP BY session_key
), landing AS (
  -- Honor proven first-second order; otherwise do not invent a landing URL.
  SELECT k.session_key,
         CASE WHEN COUNT(DISTINCT k.page_path) = 1 THEN MAX(k.page_path) END AS session_landing_path,
         CASE WHEN COUNT(DISTINCT k.product_key) = 1 AND COUNT(k.product_key) = COUNT(*)
              THEN MAX(k.product_key) END AS session_landing_product_key,
         CASE WHEN COUNT(DISTINCT k.channel) = 1 THEN MAX(k.channel) END AS session_landing_channel,
         CASE WHEN COUNT(DISTINCT k.source) = 1 THEN MAX(k.source) END AS session_landing_source,
         CASE WHEN COUNT(DISTINCT k.medium) = 1 THEN MAX(k.medium) END AS session_landing_medium,
         CASE WHEN COUNT(DISTINCT k.campaign) = 1 THEN MAX(k.campaign) END AS session_landing_campaign
  FROM landing_candidates k JOIN landing_order q ON k.session_key = q.session_key
  WHERE q.ordered_second = 0 OR k.event_order = q.first_order
  GROUP BY k.session_key
)
-- DIGDAG_INSERT_LINE
SELECT k.event_time AS time, k.event_time, k.event_key, k.browser_key, k.customer_key,
       k.event_order, k.event_kind, k.web_order_key, k.product_key, k.category_key,
       k.product_mapping_status, k.identity_quality, k.page_host, k.page_path,
       k.source, k.medium, k.campaign, k.channel, k.channel_rule_version,
       k.session_key, s.session_start_time, s.censored = 1 AS session_left_censored,
       s.session_landing_time, l.session_landing_path, l.session_landing_product_key,
       l.session_landing_channel, l.session_landing_source, l.session_landing_medium,
       l.session_landing_campaign
FROM keyed k JOIN starts s ON k.session_key = s.session_key
LEFT JOIN landing l ON k.session_key = l.session_key
