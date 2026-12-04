# ローカルQA / 実機検証チェックリスト

作成日: 2026-12-04

## 実施済み

- [x] 公式仕様確認（Last Importの意味、Data Exchange、リージョン指定、1,000タスク/attempt、job出力変数）
- [x] 既存の成功済みresult_connection / result_settings構造を維持
- [x] Hive指定（候補メタデータだけTrino）
- [x] 1,501表を25表ずつ、61個の独立バッチへ分割
- [x] バッチ上限33表、見積892 tasks < 900 < 1,000
- [x] 34表以上/バッチ、重複元表/先表、空対象、式/SQLを含む識別子を拒否
- [x] 既存生成先を上書きしない
- [x] 初期フラグfalse・scheduleなし・profile/site指定なし
- [x] log schemaの列順整合、実完了ログ記録時刻とsession時刻を区別
- [x] 成功スキップ、STARTED未解決停止、件数不一致停止、STARTED欠落時の偽成功を防止
- [x] YAML/Digdagローカル構文チェック
- [x] workflow manifest schema検証

ユニットテストは134件成功（バッチ/WF生成14件、メタデータ候補生成120件）。
静的レビューとユニットテストはTD実機成功を意味しない。

## 顧客パイロット時に実施する（未実施）

- [ ] 現在のTreasure Workが正しいUS移行元アカウントである確認
- [ ] AuthenticationのTokyo API Hostname、先Account ID、権限、IP許可確認
- [ ] information_schema / APIの実フィールド、Last Importの値・型・意味の確認
- [ ] US管理DB/ログschema作成をHiveで実機確認
- [ ] call>内の変数受渡し、td.last_job_id/num_records、実タスク展開数の確認
- [ ] 小さい1表でHive COUNT→append→ログ→件数検査が成功
- [ ] 0件表のschema、time列、long/string/複合型、日本語/絵文字/改行の確認
- [ ] Tokyo着地後、COUNT/time/NULL/主キー/必要な業務集計を照合
- [ ] 先の検証完了後に次バッチへ進む
- [ ] 送信失敗・ログ失敗時の復旧手順を小規模な専用表で確認

## この作成セッションでは実施しない

- 顧客TDへのpush / run / retry / schedule有効化
- 実顧客データ取得、US→Tokyo実転送、宛先データの削除・置換
- 公開GitHubへのpush、外部公開、共有Driveへの無断アップロード

---
Generated with Treasure Work
