CREATE TABLE IF NOT EXISTS ${lw.main_db}.${lw.store_table} (
  time bigint, sent_at varchar, send_id varchar, attempt_id varchar,
  creative_id varchar, creative_name varchar, plan_id varchar, design_sha varchar,
  run_mode varchar, send_key varchar, method varchar,
  line_uid varchar, trk_id varchar, message_types varchar, message_count bigint, richmenu_id varchar,
  utm_source varchar, utm_medium varchar, utm_campaign varchar, utm_content varchar, utm_term varchar,
  status varchar, http_status bigint, line_request_id varchar, retry_key varchar,
  error_message varchar, messages_json varchar
)
