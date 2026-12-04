# 復旧・再実行（appendの二重送信を防ぐ）

## 完了の定義

`EXPORT_SUCCEEDED` は `td>` のHiveクエリとresult exportが成功を返し、送信前COUNTとjob出力件数が一致した後に記録する。
不一致は`EXPORT_COUNT_MISMATCH`として停止する。STARTEDが一意に見つからなければ成功行を作らず、確認タスクで停止する。
Tokyoへの全件着地、型の完全一致、元と先の件数一致まで保証する状態名ではない。
`source_record_count` はSTARTED時にUSでCOUNTした値。実送信行数・移行先件数と混同しない。
`completed_at` は完了ログを書いた実時刻（Unix秒）、`completed_at_jst` はそのJST表示。
`session_time` は完了時刻として使わない。空テーブルも0件として記録する。

## 実行前の排他

- 同じmigration_idを複数sessionで同時実行しない。担当者を一人に決め、Consoleで実行中sessionがないことを確認する。
- ログは分散ロックではない。read→STARTED→外部送信→成功ログはトランザクションではない。
- ログへの書き込みがクエリで見えることを確認してから再実行する。可視化遅延や同時実行では重複を防ぎ切れない。
- 自動schedule、親WFからの全バッチ呼び出し、`_retry`での一括再実行は行わない。
- コネクタやTD内部の再試行を`job_retry: 0`だけで全て止められるとは限らない。exactly-onceは保証しない。

## 状態ごとの対応

| ログ | 挙動 | 対応 |
|---|---|---|
| 該当なし | 新規送信 | 初回のみ。元データ停止・先テーブル空を確認 |
| EXPORT_SUCCEEDED / EXPORT_CONFIRMEDあり | スキップ | 検証結果に問題があれば自動スキップを解除せず個別調査 |
| STARTEDあり・成功なし | 自動停止 | 送信ジョブ、移行先、エラーを調べる。安易にretryしない |
| BATCH_OPENEDだけ | テーブル未処理 | 他の実行がないこと、STARTEDが未着地でないことを確認 |

成功ログの存在だけでは、ログの後から更新・削除された移行先を検出できない。
同じmigration_idの移行定義・接続先・元データ・対象テーブルは凍結する。
同じconnection名の中身やデータを途中変更して再利用しない。

## 送信に成功したがwrite_successだけ失敗した場合

1. `tdx wf attempt <id> tasks` / `logs` またはConsoleでsend_dataのjob IDと成功を確認する。
2. Tokyo側の管理者に**対象DB/TBL・件数・time範囲・NULL・代表値**を確認してもらう。
3. 検証したjob ID、正確な完了時刻、元件数とSTARTED行を記録する。
4. 既存のSTARTEDが同じattemptにあり、send_dataの成功と書き込み先が確実なら、
   **write_successタスクだけ**を再開するか、管理者レビュー済みSQLで`EXPORT_CONFIRMED`イベントを追記する。
   再開時は`${td.last_job_id}`がexportのjob IDを引き継ぐ保証がないので、
   原則、明示的なjob IDを記載した個別のログ追記SQLを作り、承認後に実行する。
5. `EXPORT_CONFIRMED`の行は他のログ行と同じ列を持たせる。`note`に確認根拠を記録する。
6. この操作は書き込みのため、生成したSQLを提示して承認を得る。自動で実行しない。

## 失敗・一部着地・状況不明の場合

- append済みデータが残っている可能性がある。元件数だけではゼロ件着地とは判断できない。
- 安易にログ削除、ログ初期化、`STARTED`の手動削除、同じbatch全体の再送をしない。
- 管理者が先テーブルを調査し、必要なら**先テーブルを空に戻す／別の新規テーブルに送る**方針を決める。
  DROP/TRUNCATE/上書きはこのテンプレートでは実装しない。別途対象を示して承認を得る。
- 再送が必要なら、送信対象をそのテーブルだけに絞り、**新しいmigration_id**と新しい設定プロジェクトを生成する。
  既に成功したテーブルを新migration_idにまとめて含めない。
- `tdx wf retry`やresumeも外部送信を起こす。対象タスクと先への影響を説明し承認を得る。
  dry-run非対応のretryを安易に実行せず、必要なら独立した再送WFでrun --dry-runから進める。

## 移行後検証

Tokyoの別アカウントは、ユーザー自身がTreasure WorkのSettingsでそのアカウントに紐づいた環境を選ぶか、
Tokyo管理者に読み取り結果を出してもらう。AIがprofile/siteを切り替えてアクセスしない。
TD2TD Authentication内のAPIキーは取得・表示しない。

US/Tokyoの確定スナップショットで、次を比較する。
- COUNT(*)、MIN(time)、MAX(time)、timeのNULLと境界値。
- 各列の型、NULL数、配列/Map/JSON、長い文字列、日本語・絵文字・改行。
- 業務主キーの重複数、必要に応じた集計値・安定したハッシュ（件数一致だけでは十分でない）。
- 0件のソースがある場合、先テーブルの存在・schema。空出力だけで先テーブルが作られると仮定しない。

DB/TBLデータの移行が終わっても、ワークフロー・Saved Query・権限・Secrets・Source・
Parent/Child Segment・Journey・Activation・API接続先・SDK送信先・UDP/TTL等は別の移行対象。
元データ削除や本番切替は自動で行わない。

---
Generated with Treasure Work
