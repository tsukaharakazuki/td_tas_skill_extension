-- Trino only. Export the entire accessible inventory (avoid CLI's 40-row truncation).
SELECT *
FROM information_schema.tables
WHERE table_schema NOT IN ('information_schema', 'sys', 'system')
ORDER BY table_schema, table_name
