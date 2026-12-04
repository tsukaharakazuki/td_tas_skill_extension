-- Trino/presto SELECT; workflow writes with insert_into: gp_runs after final mart + QA insertion.
-- No atomic swap is claimed. Publish false records validated but not published.
-- The workflow's hard-fail gate must precede every global-table write.
WITH eligible AS (
  SELECT 1 AS ok
  WHERE NOT EXISTS (
    SELECT 1 FROM {{STAGE}}qa_release WHERE severity = 'hard' AND (status IS NULL OR status <> 'pass')
  )
  AND NOT EXISTS (
    SELECT 1 FROM {{MDB}}.gp_qa WHERE run_id = {{RUN_ID}} AND severity = 'hard' AND (status IS NULL OR status <> 'pass')
  )
  AND (SELECT COUNT(DISTINCT check_id) FROM {{STAGE}}qa_release
       WHERE severity = 'hard' AND status = 'pass' AND check_id IN
         ('rowcount_gp_order_paths','rowcount_gp_order_views','rowcount_gp_summary','rowcount_gp_pairs')) = 4
  AND (SELECT COUNT(*) FROM {{MDB}}.gp_order_paths WHERE run_id = {{RUN_ID}}) = (SELECT COUNT(*) FROM {{STAGE}}paths)
  AND (SELECT COUNT(*) FROM {{MDB}}.gp_order_views WHERE run_id = {{RUN_ID}}) = (SELECT COUNT(*) FROM {{STAGE}}views)
  AND (SELECT COUNT(*) FROM {{MDB}}.gp_summary WHERE run_id = {{RUN_ID}}) = (SELECT COUNT(*) FROM {{STAGE}}summary)
  AND (SELECT COUNT(*) FROM {{MDB}}.gp_pairs WHERE run_id = {{RUN_ID}}) = (SELECT COUNT(*) FROM {{STAGE}}pairs)
  AND NOT EXISTS (
    SELECT 1 FROM {{STAGE}}qa_release q
    WHERE NOT EXISTS (
      SELECT 1 FROM {{MDB}}.gp_qa g WHERE g.run_id = {{RUN_ID}} AND g.check_id = q.check_id AND g.scope = q.scope
        AND g.severity = q.severity AND g.status = q.status AND g.actual = q.actual AND g.expected = q.expected
    )
  )
  AND NOT EXISTS (
    SELECT 1 FROM {{MDB}}.gp_runs WHERE run_id = {{RUN_ID}}
      AND (config_digest IS DISTINCT FROM {{CONFIG_DIGEST}} OR source_snapshot IS DISTINCT FROM {{SOURCE_SNAPSHOT}}
           OR schema_version IS DISTINCT FROM 1)
  )
), states AS (
  SELECT CAST(4 AS BIGINT) AS state_sequence, 'validated' AS status
  UNION ALL SELECT CAST(5 AS BIGINT), 'published' WHERE {{PUBLISH}}
)
SELECT CAST({{END}} AS BIGINT) AS time, {{RUN_ID}} AS run_id, s.state_sequence, s.status,
       {{LOGICAL_SESSION}} AS logical_session, CAST({{END}} AS BIGINT) AS data_end,
       {{CONFIG_DIGEST}} AS config_digest, {{SOURCE_SNAPSHOT}} AS source_snapshot,
       CAST(1 AS BIGINT) AS schema_version, {{PUBLISH}} AS publish_requested,
       'All hard release QA passed; required artifacts persisted; sequence products use UTF-8 hex' AS message
FROM eligible e CROSS JOIN states s
WHERE NOT EXISTS (
  SELECT 1 FROM {{MDB}}.gp_runs r WHERE r.run_id = {{RUN_ID}} AND r.state_sequence = s.state_sequence
)
