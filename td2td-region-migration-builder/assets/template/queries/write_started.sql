-- Source must be frozen: this exact COUNT and the subsequent export are not atomic.
-- Intentionally count the entire table. MAX(time) is not the last import date.
SELECT
  CAST(unix_timestamp() AS BIGINT) AS time,
  '${migration.migration_id}' AS migration_id,
  '${batch.batch_id}' AS batch_id,
  '${target.transfer_key}' AS transfer_key,
  '${migration.source_region}' AS source_region,
  '${migration.source_account_id}' AS source_account_id,
  '${target.source_database}' AS source_database,
  '${target.source_table}' AS source_table,
  '${migration.destination_region}' AS destination_region,
  '${migration.destination_account_id}' AS destination_account_id,
  '${target.destination_database}' AS destination_database,
  '${target.destination_table}' AS destination_table,
  '${migration.result_connection}' AS result_connection,
  COUNT(*) AS source_record_count,
  CAST(NULL AS BIGINT) AS export_record_count,
  CAST(NULL AS STRING) AS export_job_id,
  CAST(NULL AS BIGINT) AS completed_at,
  CAST(NULL AS STRING) AS completed_at_jst,
  'STARTED' AS status,
  '${session_uuid}' AS session_uuid,
  '${attempt_id}' AS attempt_id,
  'Source count before export; not destination-verified' AS note
FROM `${target.source_database}`.`${target.source_table}`
