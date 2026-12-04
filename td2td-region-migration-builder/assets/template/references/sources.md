# 根拠・確認状況

確認日: 2026-12-04。公式資料の文書確認と、顧客TD実機の動作確認は別。

| 論点 | 公式根拠 | 採用事項 / 未確認事項 |
|---|---|---|
| information_schema | [Trino Query FAQs](https://docs.treasure.ai/products/customer-data-platform/data-workbench/queries/trino/query_faqs#how-do-i-access-td-table-metadata-using-trino) | schemata/tables/columnsを案内。件数・最終取込等の独自列名は未記載のため実スキーマを確認 |
| Last Import | [Data Management](https://docs.treasure.ai/products/customer-data-platform/data-workbench/databases/data-management) | time列の最大値。実際のdata ingestion時刻ではない。メタデータ非リアルタイム |
| テーブルAPI | [Table Show](https://docs.treasure.ai/apis/td_api_v3-public/tables/gettablebydatabasenameandtablename) / [Schema example](https://docs.treasure.ai/products/customer-data-platform/integration-hub/streaming/importing-table-records-using-the-data-ingestion-api#viewing-the-table-schema) | count / estimated_storage_size / last_log_timestampはAPI側のフィールド。日時はschemaと例で型が異なり実値確認 |
| TD→TD | [Data Exchange Export Integration](https://docs.treasure.ai/int/treasure-data-data-exchange-export-integration) | appendは非冪等・非atomic。replaceも文書化されるが本版では破壊的置換を避けappendのみ |
| リージョン | [Data Exchange authentication](https://docs.treasure.ai/int/treasure-data-data-exchange-export-integration#create-a-connection-in-treasure-console) / [Endpoints](https://docs.treasure.ai/apis/endpoints/endpoints) | 異なるregionへの送信にはAuthenticationのAPI Hostnameが必要。Tokyoはapi.treasuredata.co.jp。元IP許可リストも確認 |
| result_settings | [Official example](https://github.com/treasure-data/treasure-boxes/tree/master/td/another_td) | user_database_name / user_table_name / mode。ユーザーの成功済み例とも一致。type: td2td等は追加しない |
| time設定 | 同上Data Exchange | 結果にtime列がなければ設定値を適用。元のtimeをSELECTに含める。複合型変換等はpilotで確認 |
| 上限 | [Workflow limitations](https://docs.treasure.ai/requirements-and-limitations/treasure-workflow-prerequisites-and-limitations#limitations) | 最大1,000 tasks / attempt。400 Tasks推奨はハード上限とは別。td>応答4MB、td_for_each>16MB |
| 反復task | [Task limit FAQ](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/td-workflow-faqs#why-do-i-get-failed-to-add-subtasks-because-of-task-limit-error) | 反復wrapperと子taskも数える。同一attemptでloopを分けても総数問題は解消しない |
| td>変数 | [TD operator](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/operators/td#output-parameters) | td.last_job_id、td.last_job.num_records（job出力行数）、td.last_results（store_last_results時の先頭1行） |
| td>retry | [TD operator options](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/operators/td#options) | job_retry: 0を明示。connector内部等全ての再試行停止を保証する設定ではない |
| ログ初期化 | td> insert_into仕様、型付きSELECT | Hive insert_intoでログ用schemaを作りBATCH_OPENEDをappend。実機pilot要確認、既存表をoverwriteしない |
| 共通task制御 | [Workflow definition](https://docs.digdag.io/workflow_definition.html) / [for_each](https://docs.digdag.io/operators/for_each.html) | upstream資料。TD実機でcall/for_each展開数・変数受渡しをpilot確認 |

## この作成時に行った検証

- Python標準ライブラリによる設定生成・入力検証・大量テーブル分割・候補メタデータのユニットテスト134件成功。
- Ruby Psychによる`.dig` / `.yml`構文のローカル確認。
- テンプレート内の転送無効設定、Hive指定、append、ログschema整合性の静的確認。

## この作成時に行っていないこと

- 顧客アカウントでのinformation_schema取得、Authentication参照、source COUNT、データ取得。
- TDへのpush、WF起動、US→Tokyo実送信、Tokyo着地検証。
- Hive実行での生成SQL・型・0件schema作成・td.last_job.num_recordsのconnector付き実値確認。
- タスク見積りのTDホスト上展開数との照合、コネクタ内部の再試行/着地可視性の保証。

元のユーザー提供digはユーザーのテスト環境で送信成功済み。
本テンプレートの追加処理まで同じ環境で成功したことは意味しない。

---
Generated with Treasure Work
