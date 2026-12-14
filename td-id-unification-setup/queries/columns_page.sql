-- REPLACE_WITH_DBはAIが確認済みDB名に置換する。ユーザーにSQL編集させない。
-- 次ページは前ページの末尾(table_name,column_name)をAND条件に加える。
-- 例 AND (table_name > 'last_table' OR (table_name = 'last_table' AND column_name > 'last_column'))
-- 識別子は小文字英数_だけを許可。文字列へ無検証の入力を差し込まない。
SELECT table_schema, table_name, column_name, data_type, ordinal_position
FROM information_schema.columns
WHERE table_schema = 'REPLACE_WITH_DB'
ORDER BY table_name, column_name
LIMIT 1000
