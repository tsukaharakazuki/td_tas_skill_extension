-- Read-only. Run with Trino in the current TD catalog.
SELECT
  catalog_name,
  schema_name
FROM information_schema.schemata
WHERE schema_name <> 'information_schema'
ORDER BY schema_name
