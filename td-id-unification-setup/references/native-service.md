# ID Unificationの公式仕様と生成器の範囲

確認日: 2026-12-14。以下は公式ドキュメントを読んだ結果であり、TD実機での成功確認ではない。

## 公式呼出し

```yaml
+call_unification:
  http_call>: https://api-cdp.treasuredata.com/unifications/workflow_call
  headers:
    - authorization: ${secret:td.apikey}
  method: POST
  retry: false
  content_format: json
  content:
    run_canonical_ids: true
    run_enrichments: true
    run_master_tables: true
    full_refresh: true
    keep_debug_tables: false
    unification:
      !include : config/unification.yml
```

`http_call>`は返却bodyを**Workflowとして組み込み実行**する。単にjob IDを返す非同期JSON APIではない。
`store_data/http.last_content + call>`や未掲載のresponse schemaを作らない。成功応答はJSON/YAMLのWorkflowで、固有APIの厳密な成功status/body schemaは公式guideと公開CDP API仕様に掲載されていない。
`run_*:false`はdry-runではない。

公式例は`retry:true`。このテンプレートは重複POSTの安全性が確認できないため**意図的にfalse**へ変更する。
`keep_debug_tables`もPII保持・費用を避ける既定false。必要なdebugは管理者判断で新しい版へ。

## 接続と実行主体

| region設定 | ID Unification endpoint host |
|---|---|
| us | api-cdp.treasuredata.com |
| tokyo | api-cdp.treasuredata.co.jp |
| eu | api-cdp.eu01.treasuredata.com |
| korea | api-cdp.ap02.treasuredata.com |

regionは呼出先を作る値で、tdx profile/siteを切り替える値ではない。現在のアカウントと一致するか確認する。
認証は最新p1の `${secret:td.apikey}` を使う。古いoverviewの`td_apikey`と混同しない。
標準は既存の認証/自動secretを使い、手動キーを最初から求めない。p1にはsecret不在時はprojectを最後に更新したユーザーとして実行する記載があるため、実際の実行主体・権限を管理者と確認する。
管理者が手動secretを使う必要があると確認した場合のみ、`TD1 `プレフィックスを含む値を安全なUI等で登録してもらう。キーをチャット・plan・repoへ書かない。

## native設定

rootは`name/keys/tables/canonical_ids/master_tables`。出力DBは**固定で`cdp_unification_<name>`**。
任意のoutput_databaseというnativeフィールドはない。同じnameを再利用すると同じ出力を更新する。

- keys: `{name, valid_regexp?, invalid_texts?}`。NULLは除外されるが空文字/placeholderは自動除外されない。
- tables: `{database, table, as?, key_columns:[{column,key}], incremental_columns?}`。
- canonical_ids: `{name,merge_by_keys,merge_iterations?,incremental_merge_iterations?,source_tables?,merge_by_canonical_ids?,do_not_merge_key?}`。
- master_tables: `{name,canonical_id,attributes?}`。
- attribute: `{name,source_columns:[{table,column,priority,order,order_by}],...}`。priorityは小さい方が先、orderはfirst/last、order_by既定time。
- 代替属性`source_canonical_id`やarray等の高度機能は本v1の生成対象外。

v1は整形済みステージ表を新規専用DBへ作り、`k_<key>`と`a_<column>`を明示mappingする。
1つのcanonicalが全sourceをカバーし、1つのmasterへ出す。属性ごとに入力source1つ・priority1・timeによるfirst/lastを指定する。同一time値のtie-breakは未規定なので別途確認する。
論理namespaceや正規化はこのSkillの設計情報であり、nativeの架空フィールドにしない。

### ハード上限

- tablesは255まで。
- tableあたりkey_columnsは32まで。
- 1つのlogical keyの**全table合計出現回数**も32まで。
- do_not_merge_keyはmerge_by_keysの先頭である必要。
- array_elementsは最大10。
- persistent_idsとdo_not_merge_keyは併用不可。

本生成器はv1の範囲・安全な英小文字識別子・文字列/数値/boolean型のみ受け付け、未知の設定を黙って捨てない。

## 完全更新と増分

生成WFは`full_refresh:true`で、合意した本番期間全体を毎回統合する。調査サンプルのLIMITは本番SQLへ入れない。
実効的な増分は`full_refresh:false`と各tableの`incremental_columns:[time]`の**両方**が必要。ほかの列や未指定では全件処理となる。
増分設定でも3日ごとに完全更新するが、厳密なカレンダー/経過時間/初回境界は未掲載。常に72時間ちょうどとは言わない。
削除・過去更新は完全更新まで残り得る。上流ステージの作り直し・time保持・正規化変更と増分watermarkを安易に併用しない。
実際のモードは子task `+extract_and_merge` のSQLコメント（incremental/full extraction）等を確認する。

## IDの意味と出力

優先namespaceから、その中の文字列順等で代表が決まる。新しい関連・完全更新等でcanonical IDと下流cdp_customer_idは変わり得る。
永続IDの別機構は `persistent_ids:[{name,merge_by_keys}]` があるが、統合済みグループ同士のmergeや履歴変化で既存IDが変わり得る。v1では生成しない。絶対不変のIDとは呼ばない。

do_not_mergeは異なる保護キー同士を避けられるが、NULLの扱いと共有secondary keyにより行動が複数プロフィールへ複製され得る。万能な誤結合防止とは言わない。

固定出力DBには、master、`enriched_<alias>`、`<cid>_lookup/_keys/_tables/_graph`等が生成される。
master/enriched/lookup等は完全更新、キー統計は追記されるものがある。削除/PII保持/下流参照の管理対象に含める。
統計のtotal_distinctは生の入力行数ではなく、種類ごとに統合ID数や初期graph組合せ等の意味が違う。
実スキーマは出力後に調べ、型・列・数値key_typeを決めつけない。

## 実行後QA

attempt成功だけでは収束や本人性を証明しない。
`+report_diff`の`Updated number of records: 0`、反復数上限、巨大クラスタ/キー数histogram、未統合率、対象入力の欠落、属性選択、ID変化を確認する。
通常のlookupでは1つの(id,id_key_type)に複数対応がないか集計できるが、do_not_mergeの高度設計では重複0を普遍条件にしない。
表示/納品は集計のみで、lookupの実IDを外へ出さない。

## 出典

- [Overview](https://docs.treasure.ai/ja/products/customer-data-platform/id-unification)
- [p1 syntax](https://docs.treasure.ai/products/customer-data-platform/id-unification/p1_syntax)
- [p2 output](https://docs.treasure.ai/products/customer-data-platform/id-unification/p2_output_result)
- [p3 canonical learning](https://docs.treasure.ai/products/customer-data-platform/id-unification/p3_canonical_id_learning)
- [p5 multiple canonical](https://docs.treasure.ai/products/customer-data-platform/id-unification/p5_multiple_canonical_id)
- [p6 do not merge](https://docs.treasure.ai/products/customer-data-platform/id-unification/p6_do_not_merge)
- [p7 incremental](https://docs.treasure.ai/products/customer-data-platform/id-unification/p7_incremental)
- [p8 persistent](https://docs.treasure.ai/products/customer-data-platform/id-unification/p8_persistent_id)
- [p9 knowledge](https://docs.treasure.ai/products/customer-data-platform/id-unification/p9_knowledge)
- [p10 limitations](https://docs.treasure.ai/products/customer-data-platform/id-unification/p10_limitations)
- [p11 tips](https://docs.treasure.ai/products/customer-data-platform/id-unification/p11_tips)
- [http_call> operator](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/operators/http_call)
