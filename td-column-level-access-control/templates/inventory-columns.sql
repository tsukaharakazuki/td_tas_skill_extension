-- Read-only metadata. Replace {{database_literal}} with a safely quoted SQL string literal.
-- Save the full result to a file; terminal output may be truncated.
SELECT
  table_catalog,
  table_schema,
  table_name,
  column_name,
  ordinal_position,
  data_type,
  is_nullable
FROM information_schema.columns
WHERE table_schema = {{database_literal}}
ORDER BY table_schema, table_name, ordinal_position
