-- td.last_job_id must still refer to the immediately preceding send_data job.
-- Do not insert another td> task between send_data and this query.
-- This event means the export job returned success, NOT destination count equality.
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
  MAX(source_record_count) AS source_record_count,
  CAST('${td.last_job.num_records}' AS BIGINT) AS export_record_count,
  '${td.last_job_id}' AS export_job_id,
  CAST(unix_timestamp() AS BIGINT) AS completed_at,
  TD_TIME_FORMAT(CAST(unix_timestamp() AS BIGINT), 'yyyy-MM-dd HH:mm:ss', 'JST') AS completed_at_jst,
  CASE WHEN MAX(source_record_count) = CAST('${td.last_job.num_records}' AS BIGINT)
       THEN 'EXPORT_SUCCEEDED' ELSE 'EXPORT_COUNT_MISMATCH' END AS status,
  '${session_uuid}' AS session_uuid,
  '${attempt_id}' AS attempt_id,
  'Export job succeeded; source count copied from STARTED; destination validation pending' AS note
FROM `${migration.log_database}`.`td2td_result_log`
WHERE migration_id = '${migration.migration_id}'
  AND transfer_key = '${target.transfer_key}'
  AND attempt_id = '${attempt_id}'
  AND status = 'STARTED'
HAVING COUNT(*) = 1
