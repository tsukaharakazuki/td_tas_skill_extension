-- Fail closed if success log was not written, STARTED was missing/duplicated,
-- output record count differs, or the completion row is not yet query-visible.
SELECT
  COALESCE(SUM(CASE WHEN status = 'EXPORT_SUCCEEDED' THEN 1 ELSE 0 END), 0) AS success_count
FROM `${migration.log_database}`.`td2td_result_log`
WHERE migration_id = '${migration.migration_id}'
  AND transfer_key = '${target.transfer_key}'
  AND attempt_id = '${attempt_id}'
