-- LINE Messagingコネクタへ渡す宛先（列名 line_uid が必須）
SELECT line_uid FROM ${lw.main_db}.lw_aud_${creative_id}_${run_mode}
