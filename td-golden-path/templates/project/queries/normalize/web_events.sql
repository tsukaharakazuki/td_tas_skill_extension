-- Stage: web events in the replacement window (Hive, SELECT only; the dig writes it with create_table).
-- Tokens are filled by scripts/compile_project.py. Each placeholder is evaluated against the source row (src).
-- Requires: src.time is the business (event) time of the row. Replacement window is [${replace_start}, ${replace_end}).
SELECT
  o.time
  , o.time AS event_time
  , o.event_key
  , '{{WEB_NAMESPACE}}' AS source_namespace
  , o.source_partition_time
  , CAST(NULL AS BIGINT) AS source_updated_at
  , o.browser_key
  , o.customer_key
  , o.source_session_id
  , CASE WHEN o.is_cv = 1 THEN 'purchase_signal' WHEN o.is_pv = 1 THEN 'page_view' ELSE 'other' END AS event_kind
  , CAST(NULL AS BIGINT) AS event_order
  , o.page_host
  , o.page_path
  , CASE WHEN o.is_pv = 1 THEN o.product_key ELSE NULL END AS product_key
  , CASE WHEN o.is_pv = 1 THEN o.category_key ELSE NULL END AS category_key
  , CASE
      WHEN o.utm_source <> '' THEN LOWER(o.utm_source)
      WHEN o.has_gclid THEN 'google'
      WHEN o.ref_host <> '' AND o.ref_host IN ({{INTERNAL_HOSTS_SQL}}) THEN NULL
      WHEN o.ref_host <> '' AND o.ref_host IN ({{EXCLUDED_REFERRER_HOSTS_SQL}}) THEN NULL
      WHEN o.ref_host <> '' THEN o.ref_host
      ELSE '(direct)'
    END AS source
  , CASE
      WHEN o.utm_source <> '' AND o.utm_medium <> '' THEN LOWER(o.utm_medium)
      WHEN o.utm_source <> '' THEN '(none)'
      WHEN o.has_gclid THEN 'cpc'
      WHEN o.ref_host <> '' AND o.ref_host IN ({{INTERNAL_HOSTS_SQL}}) THEN NULL
      WHEN o.ref_host <> '' AND o.ref_host IN ({{EXCLUDED_REFERRER_HOSTS_SQL}}) THEN NULL
      WHEN o.ref_host <> '' THEN 'referral'
      ELSE '(none)'
    END AS medium
  , CASE WHEN o.utm_campaign <> '' THEN o.utm_campaign ELSE NULL END AS campaign
  , CONCAT_WS(' / ',
      CASE WHEN o.utm_source <> '' THEN LOWER(o.utm_source) WHEN o.has_gclid THEN 'google' ELSE o.ref_host END,
      CASE WHEN o.utm_source <> '' THEN LOWER(o.utm_medium) WHEN o.has_gclid THEN 'cpc' ELSE 'referral' END
    ) AS channel
  , '{{CHANNEL_RULE_VERSION}}' AS channel_rule_version
  , o.web_order_key
  , CASE WHEN o.customer_key IS NULL THEN 'browser_only' ELSE 'member_observed' END AS identity_quality
  , CASE WHEN o.product_key IS NULL THEN 'not_applicable' ELSE 'matched' END AS product_mapping_status
FROM (
  SELECT
    r.time
    , r.event_key
    , r.source_partition_time
    , r.browser_key
    , r.customer_key
    , r.source_session_id
    , r.is_cv
    , r.is_pv
    , r.page_host
    , r.page_path
    , r.product_key
    , r.category_key
    , r.web_order_key
    , COALESCE(r.utm_source, '') AS utm_source
    , COALESCE(r.utm_medium, '') AS utm_medium
    , COALESCE(r.utm_campaign, '') AS utm_campaign
    , r.has_gclid
    , COALESCE(r.ref_host, '') AS ref_host
  FROM (
    SELECT
      CAST({{WEB_EVENT_TIME_EXPR}} AS BIGINT) AS time
      , CAST({{WEB_EVENT_ID_EXPR}} AS STRING) AS event_key
      , CAST(src.time AS BIGINT) AS source_partition_time
      , CAST({{WEB_BROWSER_EXPR}} AS STRING) AS browser_key
      , CAST({{WEB_CUSTOMER_EXPR}} AS STRING) AS customer_key
      , CAST({{WEB_SESSION_EXPR}} AS STRING) AS source_session_id
      , CASE WHEN ({{CV_CONDITION_SQL}}) THEN 1 ELSE 0 END AS is_cv
      , CASE WHEN ({{PAGEVIEW_CONDITION_SQL}}) THEN 1 ELSE 0 END AS is_pv
      , parse_url(CAST({{WEB_URL_EXPR}} AS STRING), 'HOST') AS page_host
      , parse_url(CAST({{WEB_URL_EXPR}} AS STRING), 'PATH') AS page_path
      , {{PRODUCT_KEY_SQL}} AS product_key
      , {{CATEGORY_KEY_SQL}} AS category_key
      , CASE WHEN ({{CV_CONDITION_SQL}}) THEN CONCAT('{{ORDER_NAMESPACE}}', ':', CAST({{CV_ORDER_ID_SQL}} AS STRING)) ELSE NULL END AS web_order_key
      , parse_url(CAST({{WEB_URL_EXPR}} AS STRING), 'QUERY', 'utm_source') AS utm_source
      , parse_url(CAST({{WEB_URL_EXPR}} AS STRING), 'QUERY', 'utm_medium') AS utm_medium
      , parse_url(CAST({{WEB_URL_EXPR}} AS STRING), 'QUERY', 'utm_campaign') AS utm_campaign
      , (parse_url(CAST({{WEB_URL_EXPR}} AS STRING), 'QUERY', 'gclid') IS NOT NULL) AS has_gclid
      , parse_url(CAST({{WEB_REFERRER_EXPR}} AS STRING), 'HOST') AS ref_host
    FROM {{WEB_TABLE}} src
    WHERE TD_TIME_RANGE(src.time, '${replace_start}', '${replace_end}', '{{TZ}}')
      AND ({{WEB_VALID_CONDITION_SQL}})
  ) r
) o
