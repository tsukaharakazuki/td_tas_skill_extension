-- Trino only, API/Workflow engine name: presto. Read metadata, not user table data.
-- Inspect actual result field names before mapping vendor-specific fields.
SELECT *
FROM information_schema.tables
LIMIT 5
