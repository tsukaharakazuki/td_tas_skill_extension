-- 読み取りのみ。まず返却列とアクセス範囲を確認する。
SELECT table_catalog, table_schema, table_name, column_name, data_type, ordinal_position
FROM information_schema.columns
WHERE table_schema <> 'information_schema'
LIMIT 5
