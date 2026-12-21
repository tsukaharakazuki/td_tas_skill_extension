CREATE TABLE IF NOT EXISTS ${lw.main_db}.${lw.registry_table} (
  time bigint, created_at varchar, creative_id varchar, design_sha varchar, plan_id varchar,
  symbolic_id varchar, alias varchar, rich_menu_id varchar, run_mode varchar
)
