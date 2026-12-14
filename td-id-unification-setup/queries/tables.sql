-- 標準列だけ。件数・容量・最終取込日時はこの問合せから推測しない。
-- 返却上限に達したらschema別のkeysetページで続行する。OFFSETによる重複にも注意。
SELECT table_schema, table_name, table_type
FROM information_schema.tables
WHERE table_schema <> 'information_schema'
ORDER BY table_schema, table_name
LIMIT 1000
