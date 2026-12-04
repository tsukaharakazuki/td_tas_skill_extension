# 候補一覧・Last Importの扱い

## 重要な意味の区別

TDのDatabase/Table画面でいう**Last Importはtime列の最大タイムスタンプ**。
公式資料は「実際の最終データ取込日時ではない」と明示している。メタデータ自体もリアルタイム更新ではない。

候補一覧では少なくとも次を区別する:

| 項目 | 内容 |
|---|---|
| 元DB / 元TBL | information_schemaのアクセス可能な候補 |
| メタデータ件数 / 推定bytes | 取得可能な場合のみ。正確なCOUNTではない |
| Last Import (JST) | UIと同じ意味ならtime最大値相当。取得根拠を併記 |
| Last Importの意味 | ui_max_time / ingestion_timestamp / unknown |
| 実際の最終取込日時 | ジョブ等で別途確認できなければ不明 |
| 推奨 | 移行候補 / 要確認 / 対象外とその理由。ユーザー承認前に確定しない |

`MAX(time)`や`last_log_timestamp`を実際の取込完了日時と呼ばない。
`updated_at`や`counter_updated_at`をLast Importへ勝手に読み替えない。
未来のtime値・古いイベントの再取込・TTL等があるため、Last Importだけで稼働中/不要を決めない。

## Discovery

1. 現在の接続が承認済みUS移行元であることを確認する。profile/siteをAIが切り替えない。
2. 対象未指定ならTrinoで`queries/discovery/metadata_probe.sql`を読み取り実行する。
3. `information_schema.tables`の実際の列を確認する。
   ユーザー提示の公式FAQは`SELECT * FROM information_schema.tables`を示すが、
   件数・サイズ・Last Import用のTD独自列名を列挙していない。
4. `queries/discovery/tables.sql`で候補を全件取得する。大量の場合はschema単位に分けて全件性を照合する。
   `tdx query`は通常40行表示制限がある。`--limit`と保存ファイルの件数を点検する。
5. 標準の`table_schema` / `table_name`を確認して`metadata_fields.json`を作る。
   件数・日時等が無い場合は**nullのまま**にする。推測した列でSQLを作らない。

```json
{
  "database": "table_schema",
  "table": "table_name",
  "record_count": null,
  "size_bytes": null,
  "last_import_at": null,
  "last_import_format": null,
  "last_import_semantics": "unknown"
}
```

日時形式は`unix_seconds` / `unix_milliseconds` / `iso8601`を実データに合わせて明示する。
ISOにtimezoneがなければ`input_timezone`（例`UTC`）を根拠に従って設定する。無断でJST/UTCと推定しない。
最終出力表示はJST。null/未取得は`unknown`、不正な値は`invalid`で元値を残す。

## メタデータ不足時のフォールバック

情報スキーマにLast Importや件数がない場合は、DB単位に読み取り専用のtable metadataを取得する。

```bash
tdx tables --database source_database --json --output source_table_details.json
# または明示的にDB.*を指定
tdx tables 'source_database.*' --json --output source_table_details.json
python3 -I scripts/build_inventory.py inspect --input source_table_details.json
```

実行構文は`tdx tables --help`で確認する。実フィールドを見てmapを作る。
REST table/showには`count` / `estimated_storage_size` / `last_log_timestamp`が文書化されているが、
それを`information_schema.tables`の列だと考えない。CLIが同じフィールドを返すとも仮定しない。
API schemaは`last_log_timestamp`をinteger、公式サンプルはISO文字列で示しているため**実際の型を見る**。
`last_log_timestamp`とUIのtime最大値との対応を確認できた場合だけ`ui_max_time`とする。
対応未確認なら意味は`unknown`のままとし、フィールド名と根拠を併記する。実取込日時と決めつけない。

情報スキーマ候補を正として、DB/TBLキーで追加情報を突合する:

```bash
# API由来のメタデータを明示的field-mapで正規化（出力先は毎回新規）
python3 -I scripts/build_inventory.py build --input source_table_details.json --field-map api_fields.json --output-dir api-inventory-001
# API情報で欠けている項目だけ補完。情報スキーマにない表は勝手に足さない
python3 -I scripts/build_inventory.py build --input table_metadata.json --field-map metadata_fields.json --supplement api-inventory-001/inventory.json --output-dir inventory-enriched-001
```

DB名がAPI行に無ければ、明示したDBの取得結果にそのDB名を付与した正規化JSONを用意する。
TD APIキーを自前で読み出したり、別profileへ切り替えたりしない。
Last Importを得るためだけに全候補表へ`MAX(time)`を走らせない。APIでも不明なら不明と明記して提案する。

## スコープ選定

- ユーザー指定がある場合はそれを優先し、存在・権限・schemaを検証する。
- 未指定なら全アクセス可能候補を、DB別表数・概算件数/容量・Last Importの新旧で整理する。
- 一時/中間/バックアップ/管理ログは「対象外候補」と理由を示すが、名前だけで自動除外しない。
  `information_schema`/`sys`/`system`は初期除外。アクセス権外のDB/TBLは一覧に出ないことを明示する。
- 本テンプレートが動作中に追記する`管理DB.td2td_result_log`は移行対象に含めない。
- ユーザー確認後、元先DB/TBLの一覧から`config/customer-plan.json`を作る。
- 対象表の`information_schema.columns`を取得し、time、複合型、特殊列名を確認する。
- 不明・取得不可・0件を区別する。0件でもschemaが必要な表は先に用意する。

## 一覧の提示例

| 元DB | 元TBL | 概算件数 | 推定容量 | Last Import (JST) | 意味/根拠 | 推奨 |
|---|---|---:|---:|---|---|---|
| example_source | events | 12,000,000 | 3.1 GB | 2026-11-30 23:59:59 | UI相当のtime最大値/テーブルメタデータ | 候補 |
| example_source | customers | 不明 | 不明 | 不明 | 未取得、実取込日時も不明 | 要確認 |

上記の値は説明用。実在顧客の取得結果として使わない。

---
Generated with Treasure Work
