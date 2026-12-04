# Treasure Data US → Tokyo テーブル移行テンプレート

**目的**: US (`us01`) のDB/TBLデータを、事前作成済みTD2TD Authenticationを使ってTokyo (`jp01`) に送る。
顧客横展開用のローカル生成テンプレート。APIキーは保持しない。初期値は転送無効・scheduleなし。

## 機能

- 対象未指定時はTrinoの`information_schema`を読み、候補とLast Importを提示（未取得は不明）。TD画面のLast Importはtime最大値であり実際の取込完了日時ではない。
- データのCOUNT・転送・ログ処理は**Hive**。メタデータ取得のみTrino。
- **25テーブル/バッチ**を標準に、個別configと独立した`.dig`を生成。
- `100 + 24 × テーブル数 <= 900 < 1000` の保守的なタスク見積り。最大33テーブル/バッチ。
  分割はDB数ではなくテーブル数で行う。DBだけ分けても1DB内の大量テーブルには対応できないため。
- ログはUSの管理DBに`td2td_result_log`を作成（既存履歴へ追記）。
- 成功済みをスキップ、送信開始後に成功ログがない場合は停止。appendを盲目的に再送しない。

## 1. セットアップのヒアリング

1. 現在のTreasure Work接続が**移行元USアカウント**であること、US/TokyoのAccount ID。
2. 顧客がUS側に作成済みの**TD2TD Authentication名**。
   その認証の送信先がTokyoの意図したアカウントか顧客自身に確認してもらう。
   Authentication名だけから宛先リージョン/アカウントを証明できるとは扱わない。
3. 移行対象DB/TBL。未指定なら候補一覧を作り、ユーザーが選ぶまで転送対象を確定しない。
4. 先DB/TBLの命名（標準は同名）、先DBの事前作成と権限、各先テーブルが新規/空であること。
5. US管理DB（例`migration_control`）。このDBは事前作成し書込権限を用意する。
6. US側の更新/取込/TTL削除等を止める時間帯。COUNTとexportは別ジョブのため、変化する元表では件数を保証できない。
7. 小さい1テーブルでパイロットし、time列・型・件数・文字列を検証した後に全体を実行する。

**認証キーはチャット、config、ZIPに入れない。profile/siteを切り替えたり上書きしない。**
認証切れはSettings → Add Account / Re-authenticate。移行先の検証はTokyo管理者の協力、またはユーザーが明示選択した別の接続環境で行う。

## 2. メタデータから候補を作る

詳細は[metadata.md](references/metadata.md)。例（接続元が承認済みUSであることを先に確認）:

```bash
tdx query -f queries/discovery/metadata_probe.sql --limit 5 --json
# 実フィールドを確認後、全件をファイルへ保存。ここでは100000行を表示上限とする。
tdx query -f queries/discovery/tables.sql --limit 100000 --json --output table_metadata.json
python3 -I scripts/build_inventory.py inspect --input table_metadata.json
# 実際のフィールド名・日時の型でmetadata_fields.jsonを作る
python3 -I scripts/build_inventory.py build --input table_metadata.json --field-map metadata_fields.json --output-dir inventory-001
```

`tdx query`は現在Trinoコマンド。Hiveデータ転送の検証代わりには使わない。
表示上限に達したら全件取得済みと扱わずDB単位に絞って取得し照合する。大量スキーマではカラム取得も対象表だけに限定する。
候補の「レコード数」はメタデータ値であり概算/遅延し得る。全候補のCOUNTを勝手に走らせない。

## 3. 設定して独立バッチを生成

`config/plan.example.json`をコピーし、顧客の接続名、DB/TBL、ID、管理DBを入力する。
標準の実行configもJSON表記の`.yml`である（JSONはYAMLとして有効、追加Pythonパッケージ不要）。

```bash
python3 -I scripts/generate_batches.py --plan config/customer-plan.json --output-dir ../customer-migration-001 --batch-size 25 --project customer_region_migration
```

出力先は**存在しない新規ディレクトリ**を指定する。既存プロジェクトを上書きしない。

```text
customer-migration-001/
├── tdx.json                    # workflow_projectのみ。profile/siteなし
├── migration_batch_001.dig     # 独立sessionで起動
├── migration_batch_002.dig
├── config/common.yml           # 認証名/管理DB/移行ID/確認フラグ
├── config/batches/batch_001.yml # 25表以下
├── config/batches/batch_002.yml
├── tasks/migrate_table.dig     # 内部call専用。直接起動しない
├── queries/                    # Hive送信/チェックポイント、Trino候補取得
├── batch_manifest.json         # 各バッチ件数・タスク見積り
└── RUNBOOK.md                  # 各バッチのdry-run/承認/実行手順
```

configに`migration_id`、各テーブルに安定した`transfer_key`を保存。同じmigration_idの再実行で成功済みをスキップする。
対象を並べ替えてもtransfer_keyは変わらない。重複する元表または先表を拒否する。
一つの先表へ複数の元表を混ぜる、任意SQL、期間部分移行、増分同期はこの版の対象外。
元/先の識別子は安全のため英小文字・数字・アンダースコアの標準名に制限する。特殊名は個別対応し無理に正規化しない。

## 4. 承認してデプロイ・実行

- `transfer_enabled: false`、各`*_confirmed: false`のままでは、WFはログも書かず最初に停止する。
- パイロット用設定を新規生成し、USソース停止・Tokyo先が空・コネクタの宛先を確認したら確認フラグを更新する。
- フラグの変更は承認の代わりではない。実行ごとに**誰のどのDB/TBLへ何件送るか**を示して承認を得る。
- configの値で制御し、`--param` / `-p`による`_export`上書きには依存しない。
- `tdx wf push --dry-run`は差分previewで、SQLやホスト側実行の成功を保証しない。
- 実pushもリモート変更なので対象projectを示して事前に確認する。

以下は例。**このREADMEを読むだけで実行を許可されたとは扱わない。**

```bash
# 生成した顧客プロジェクトを作業ディレクトリにして実施
tdx wf push --dry-run
# projectと設定をレビューし、デプロイ承認後のみ
tdx wf push
# バッチ単位で安全preview
tdx wf run customer_region_migration.migration_batch_001 --dry-run
# 送信先・対象テーブル・件数・append・費用負荷を説明し、明示承認後のみ
tdx wf run customer_region_migration.migration_batch_001
```

バッチ002以降も**別のrun**。親WFの`call>`/`require>`で全バッチを連結しない。
同じmigration_idの同時実行は禁止。バッチ間の自動連続起動は用意しない。
タスク数の見積りには制御タスク等の余裕を含めるが、TD実機の展開数はパイロットで確認する。

## 5. ログと進捗

ログ保存先は**US管理DB**。元テーブルは変更しない。最初に`BATCH_OPENED`を追記してログschemaを用意する。
`initialize_log`は既存ログをtruncate/overwriteしない。

| 主な列 | 意味 |
|---|---|
| migration_id / batch_id / transfer_key | 移行単位、実行バッチ、表の安定キー |
| source_region / source_account_id / source_database / source_table | 移行元 |
| destination_region / destination_account_id / destination_database / destination_table | 設定された移行先。実際の認証の中身は別途確認 |
| source_record_count | 送信前COUNT(*)。実送信/先件数ではない |
| export_record_count | td.last_job.num_records。送信ジョブの出力件数、移行先の検証済み件数ではない |
| export_job_id | send_dataのTD job ID |
| completed_at / completed_at_jst | export成功後のログ記録実時刻 |
| status | BATCH_OPENED / STARTED / EXPORT_SUCCEEDED / EXPORT_COUNT_MISMATCH、復旧確認用EXPORT_CONFIRMED |
| session_uuid / attempt_id / note | 実行追跡・意味の補足 |

送信前COUNTと送信ジョブ出力件数の一致をチェックし、不一致はEXPORT_COUNT_MISMATCHとして停止する。
STARTEDが一意に存在しない、成功ログがまだ可視化されていない場合も安全側に停止する。自動再送しない。
`queries/reports/progress.sql`のmigration_idを設定し、US管理DBでHive実行する。
Tokyo側の検証と照合して初めて顧客への「移行完了」とする。

## 6. 重要な制約

- appendのみ。上書き/削除は行わない。先データが既存・途中着地の場合は[復旧手順](references/recovery.md)に従う。
- ログと外部送信は非原子的。exactly-onceは保証しない。部分成功/STARTED未解決は自動停止する。
- ソースCOUNT + SELECT全件のため、少なくとも2回分のソース読み取り費用・時間がかかる。
- Hiveでも無制限ではない。大きい単一表の時間分割や段階移行は個別設計し、この版では自動実施しない。
- テーブルのデータ移行のみ。schema/コメント/TTL/UDP/権限、Workflow、Source、Query、Segment等の環境全体移行ではない。
- `SELECT *`に含まれるtime・複合型等のTD2TD変換は、実機パイロットで確認する。空表の先schemaも確認する。

## ローカル検証

```bash
python3 -I -m unittest discover -s tests -v
# オプション: Ruby Psychでdig/YAML構文を確認（実機動作の保証ではない）
ruby scripts/check_yaml.rb .
```

このテンプレートの作成時点では、顧客TD環境へのデプロイ・データ転送は実施していない。
公式根拠と未検証事項は[sources.md](references/sources.md)に分離して記録する。

---
Generated with Treasure Work
