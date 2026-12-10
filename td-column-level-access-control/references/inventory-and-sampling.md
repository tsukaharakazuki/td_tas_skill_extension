# 全カラム棚卸しと非表示サンプリング

## 情報スキーマ

TDのTrinoは `information_schema` で現在アクセス可能なメタデータを提供する（[Trino Query FAQ](https://docs.treasure.ai/products/customer-data-platform/data-workbench/queries/trino/query_faqs#how-do-i-access-td-table-metadata-using-trino)）。Trino 423のcatalogは `td` で、`comment` / `extra_info` は取得前提にしない（[Trino 423](https://docs.treasure.ai/products/customer-data-platform/data-workbench/queries/trino/trino-423#name-of-catalog-changes)）。

`templates/` のSQLを使う：

- `inventory-schemata.sql`：DB一覧
- `inventory-tables.sql`：DB・テーブル・table_type
- `inventory-columns.sql`：列・ordinal・型（DB単位で `{{database}}` を置換）

全件取得では、CLIの表示上限で切れないようファイル出力・ページングを使い、行数をDB別・テーブル別に照合する。`information_schema` 自体やシステムschemaは対象外として記録する。名前に `'` 等を含む場合は安全なリテラル化を使い、SQLを文字列連結で組み立てない。

情報スキーマはアクセス可能範囲の表示であり、アカウント全体の完全性の証明ではない。`tdx databases --json` 等の一覧と差異を残す。DB ID / table IDは公式の一覧・詳細から補完し、名前から作らない。

## サンプルの計画

全列を対象に、次の順で値を見ない設計を優先する。

1. 列名・型・テーブル用途からの候補。
2. 型・NULL率・桁・パターン一致件数など、値を返さない集計。
3. 必要な場合だけ、承認済みの少量サンプルを対象環境内で判定。

既定は1テーブル最大20行。時間パーティション表は直近期間など `time` 条件を付ける。`LIMIT` は走査量の保証ではない。大規模表・行列型・JSONは件数・費用を見積もる。疎な列は非NULL条件付き再取得を検討する。

## 保存してよい根拠

`sample_status`, `rows_checked`, `non_null_count`, `pattern_hits`（例：email_like=3/20）, `max_length_bucket`, `job_id`, `checked_at`, `reason`。

保存しない：生値、部分値、先頭/末尾、例示値、値の可逆変換・ハッシュ、エラーメッセージ内の値、ジョブ結果のダウンロード。

## 状態

`sampled`, `not_sampled`, `empty`, `all_null`, `denied`, `masked_only`, `error`, `skipped_by_scope`, `stale`。

`empty / all_null / denied / error / masked_only / not_sampled` は「PIIなし」ではない。schemaまたはtable IDが変われば過去の結果を `stale` にする。
