-- Hive report. Replace the migration ID literal before executing.
SELECT
  migration_id,
  transfer_key,
  source_region,
  source_account_id,
  source_database,
  source_table,
  destination_region,
  destination_account_id,
  destination_database,
  destination_table,
  MAX(source_record_count) AS source_record_count_before_export,
  MAX(export_record_count) AS export_job_output_record_count,
  MAX(CASE WHEN status IN ('EXPORT_SUCCEEDED', 'EXPORT_CONFIRMED') THEN completed_at END) AS completed_at,
  MAX(CASE WHEN status IN ('EXPORT_SUCCEEDED', 'EXPORT_CONFIRMED') THEN completed_at_jst END) AS completed_at_jst,
  MAX(CASE WHEN status IN ('EXPORT_SUCCEEDED', 'EXPORT_CONFIRMED') THEN export_job_id END) AS export_job_id,
  CASE WHEN SUM(CASE WHEN status IN ('EXPORT_SUCCEEDED', 'EXPORT_CONFIRMED') THEN 1 ELSE 0 END) > 0
       THEN 'export_succeeded_destination_verification_required'
       ELSE 'started_unresolved_do_not_resend' END AS migration_status
FROM td2td_result_log
WHERE migration_id = 'REPLACE_MIGRATION_ID'
  AND transfer_key IS NOT NULL
GROUP BY migration_id, transfer_key, source_region, source_account_id, source_database, source_table,
  destination_region, destination_account_id, destination_database, destination_table
