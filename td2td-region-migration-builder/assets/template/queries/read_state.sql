-- Full control-log scan is intentional: never lose an old completion checkpoint.
SELECT
  COALESCE(SUM(CASE WHEN status IN ('EXPORT_SUCCEEDED', 'EXPORT_CONFIRMED') THEN 1 ELSE 0 END), 0) AS success_count,
  COALESCE(SUM(CASE WHEN status = 'STARTED' THEN 1 ELSE 0 END), 0) AS started_count
FROM `${migration.log_database}`.`td2td_result_log`
WHERE migration_id = '${migration.migration_id}'
  AND transfer_key = '${target.transfer_key}'
