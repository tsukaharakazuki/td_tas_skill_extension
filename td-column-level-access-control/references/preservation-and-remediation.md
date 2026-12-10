# タグを維持する更新方式

## なぜ修正が必要か

TDの `td>` の `create_table` は既存テーブルを置換し、Trinoでは `DROP TABLE IF EXISTS` と CTAS を追加すると公式に記載されている（[td operator](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/operators/td)）。テーブル削除はテーブルとデータを削除し、同名で直後に作り直す場合は2分以上待ってデータ追加するよう案内がある（[Deleting Tables](https://docs.treasure.ai/products/customer-data-platform/data-workbench/databases/deleting-tables)）。

タグがDB ID・table ID・列IDに結び付く設計では、削除・再作成や入れ替えで失われるリスクが高い。ただし公式に全方式の結果が明記されていないため、ジョブ前後の table ID と列タグで判断する。Parent Segment出力には refresh後も論理名でタグが再結合される説明がある（[AI Agent Foundry CLAC](https://docs.treasure.ai/products/customer-data-platform/ai-agent-foundry/security/configure-column-level-access-control-for-pii#step-2-attach-the-tag-to-pii-columns)）ため、管理生成物は個別に扱う。

## リスク分類

| 方式 | リスク | 方針 |
|---|---|---|
| `DROP` → `CREATE` / CTAS / `create_table` | 高 | 恒久テーブルを残す方式へ |
| rename / swap / 一時表の置換 | 高・要確認 | ID・タグを前後確認 |
| connector replace | 要確認 | 公式説明と実測。必要ならappend+DELETE等 |
| Hive `INSERT OVERWRITE` | 要確認 | 同時streaming・タグ保持を確認 |
| `DELETE` + `INSERT INTO` | 低（タグ）/ データ運用リスクあり | 推奨候補 |
| `insert_into`（追記） | 低（タグ） | 重複や保持期間を確認 |

## Workflowの修正

`templates/refresh-preserve-tags.dig` を使う。要点：

```yaml
+truncate_tables:
  for_each>:
    truncate:
      - table_a
      - table_b
  _parallel: true
  _do:
    td>:
    query: DELETE FROM ${truncate} WHERE 1 = 1
```

このあと、依存タスクとして `insert_into:` か明示的な `INSERT INTO` を実行する。`create_table:` は残さない。テーブル名は検証済みallow-listに限定する。並列削除は負荷・同時更新・失敗時の範囲を確認してから使う。

公式のDELETE要件は WHERE句必須で、TrinoとHiveで使え、最大500k partition、同時DELETE/UPDATE競合、全表走査コストがある（[DELETE](https://docs.treasure.ai/products/customer-data-platform/data-workbench/queries/sql-reference/delete_statement)）。`WHERE 1 = 1` が全環境で受理されるかは実行前に検証する。大きい表は `TD_TIME_RANGE` で分割する。

## Saved Queryの修正

**WITH句の中でDELETEしてINSERTする1本のSQLは採用しない。** 公式DELETE構文は単独の `DELETE FROM <table> WHERE <condition>` であり、WITH内でのデータ変更や同一トランザクションは記載されていない。

推奨：

1. Saved Queryを `SELECT` だけ、または `INSERT INTO target SELECT ...` だけにする。
2. WFに移管し、`DELETE` タスクの成功後に同じSELECTで追加する。
3. Saved Queryのscheduleを止めるかWFから `td_run>` で呼ぶ。二重実行しない。
4. Saved Queryの結果出力が置換方式なら、出力設定も改修対象に含める。

`templates/saved-query-to-wf.dig` が見本。Hiveなら `INSERT OVERWRITE TABLE ... SELECT` やWITHの後のINSERTが公式に記載されているが（[Hive INSERT](https://docs.treasure.ai/products/customer-data-platform/data-workbench/queries/hive/writing_hive_queries#hive-insert-syntax-in-treasure-data)）、タグ保持とstreaming取り込み中の欠落を実測してから選ぶ。

## 運用上の注意

- DELETE→INSERTは非原子的。間で空テーブルや一部データが参照される。
- INSERT失敗時は空や不完全のまま残る。再実行で重複し得る。
- 入力と出力が同じ表なら、DELETE前に別の作業表へ確保する。
- ストリーミングやconnectorが同時に書く表は停止・排他を設計する。
- 失敗時は自動再実行せず、件数・最終更新・table ID・タグを確認する。

## 受入試験

承認された非本番または低影響の実行で比較する：table ID、列名/型、全列タグ、行数、主要集計、time範囲、重複キー、利用者別アクセス。修正前の再作成の実測と、修正後の保持を両方確認するのが望ましい。未実施は `not_run`。
