# 配信状態への割当SQL例

`references/closed-loop-measurement.md` と一緒に使ってください。customer schemaとscope対応を確定し、ソースtimeパーティションの対象期間を絞る処理を顧客別WFへ追加します。これらはSELECT例で、TD書込みや広告API呼出しをしません。

1. `feed_applied_intervals` を実際の反映証拠から構築します。原本生成・送信時刻から自動生成しません。列はscope_key、deployment_id、feed_state_id（文字列）、effective_from/effective_to（UTC Unix秒、終了NULL可）、confirmed（boolean）。区間は半開です。
2. `validate_intervals.sql` の1行のviolation_countが0でなければWFをfailさせます。重複・空キー・逆転・重複区間・履歴0件を検知します。scopeと期間を先に絞り、大きな全履歴の自己JOINを避けてください。
3. Web側は `paid_touch_events`（event_id、scope_key、paid_touch_timeほか）を用意し、選択した広告接点へ `assign_web_touch.sql` を適用します。event_idの一意性・時刻を別QAで検証します。CVへは接点キーで引き継ぎ、CV発生時点に再割当しません。
4. API側は完全成功runから正規化した `ad_product_daily`（report_row_id、scope_key、report_day_start_utc、report_day_end_utcほか）を用意し、`assign_api_day.sql` を適用します。report_row_idの一意性、start/end非NULL、end>start、timezone変換を別QAで検証します。DST日も各日の実境界を使います。
5. 一日全体がconfirmed区間に収まる場合だけ状態別のAPI比較に使います。途中切替・欠損・未確認はmixed_or_unknownとして残し、時間比で按分しません。

検索語句実績は別ファクトのままcampaign/期間で評価します。商品実績へ語句行をJOINしてquery×SKUの実績を創作しません。実機未実行。ローカルテストはSQLiteで論理部分だけを確認します。
