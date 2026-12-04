-- Trino only. Narrow table_schema/table_name to the approved source tables before running.
SELECT table_schema, table_name, column_name, data_type, ordinal_position
FROM information_schema.columns
WHERE table_schema = 'replace_source_database'
  AND table_name = 'replace_source_table'
ORDER BY ordinal_position
