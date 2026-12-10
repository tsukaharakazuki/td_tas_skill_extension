# 生成元調査と再開

## 対象

| 種類 | 確認すること |
|---|---|
| Saved Query | SQL、DB、engine、schedule、結果出力先・mode、td_runからの参照、最新job |
| Workflow | 全project/revision、dig・include・config・SQL・Python、変数、ループ、td_run/td_load、attempt/task log |
| Connector | Source/取込ジョブ、出力DB/テーブル、append/replace等、schedule、最新job |
| その他 | Parent Segment、Insights、外部ETL、手動実行、API。調べられない場合は未確認 |

## Saved Query

`tdx job schedule` 系で一覧・詳細を取得し、SQLとresult出力設定を対で記録する。SQL上の `INSERT/CREATE/DELETE/MERGE` と、結果出力によるテーブル書込みの両方を探す。WFの `td_run>` がSaved Queryを使う場合はSaved Query側とWF側を相互にリンクする。

## Workflow

1. `tdx wf projects / workflows / pull` で現在の定義を取得する。別revisionが稼働している可能性も確認する。
2. dig・SQL・設定を静的に読み、`td>`, `create_table`, `insert_into`, `td_run>`, `td_load>`, `td_table_export>`, `DROP`, `CREATE TABLE`, `DELETE`, `INSERT`, `MERGE`, `rename/swap` を候補にする。
3. `${...}`、`_export`、`for_each>`、`call>`、`require>`、include、外部スクリプトを展開する。
4. `tdx wf sessions / attempt / timeline` とtask・job IDで、実際の展開済みSQL、DB/テーブル名、出力方式を確認する。
5. ログに秘密・実値・メール本文等があり得るため、根拠は短い位置情報と要約だけ保存する。

静的候補のみなら `inferred`、実行ログで出力先と処理方式を確認したら `confirmed`、取れない場合は `unknown`。

## Connector

取込設定、ジョブ履歴、出力先、modeを確認する。公式例では一部connectorの `replace` は既存テーブルのデータを置換し、手動schema変更を保持するとある（例：[S3 Import V2](https://docs.treasure.ai/int/amazon-s3-import-integration-v2#importing-from-aws-s3-via-cli-toolbelt)）。connectorごとに違う可能性があるため、タグ保持は実ジョブ前後で確認するまで断定しない。

## チェックポイント

案件の状態は `scripts/audit_state.py` で管理する。

- 対象 account / region に結び付ける。違う接続で再開しない。
- テーブル単位：`inventory → sample → classification → lineage → remediation → tagging → verification`。
- 各段階：`pending / in_progress / done / blocked / error / not_applicable / stale`。
- table ID / schema fingerprint変化：サンプル以降を `stale`。
- writer revision / 設定変化：lineage以降を `stale`。
- 1件処理ごとに原子的に保存する。中断時は `in_progress` を `pending` に戻すか、エラー内容を残す。

## 分割

既定はDB単位、さらに必要なら1回あたり20〜50テーブル、または時間予算で区切る。毎回「全数・完了・未処理・blocked・error・stale」を表示する。完了率は確認済みの段階だけで数える。
