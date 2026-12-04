-- Hive full-table copy, including the original time column.
-- No date filter: applying an arbitrary event-time cutoff would omit migration data.
-- Destination schema, names, time behavior, and type compatibility need a pilot test.
SELECT *
FROM `${target.source_database}`.`${target.source_table}`
