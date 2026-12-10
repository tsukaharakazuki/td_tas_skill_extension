-- Read-only. Replace {{database_literal}} with a safely quoted SQL string literal, or remove the filter for all accessible schemas.
SELECT
  table_catalog,
  table_schema,
  table_name,
  table_type
FROM information_schema.tables
WHERE table_schema <> 'information_schema'
  AND table_schema = {{database_literal}}
ORDER BY table_schema, table_name
