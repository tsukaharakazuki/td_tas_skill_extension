# タグAPIと設定承認

## 公式API（認証済み専用操作の確認用）

本Skillは、Studioの認証済み操作にこれらと同等の機能がある場合だけ使う。API keyやAuthorizationヘッダーを作らない。

- 既定タグ：`GET /v1/annotation-type/defaults`
- カスタムタグ：`GET /v1/annotation-type/custom`
- タグ作成（Admin）：`POST /v1/annotation-type/custom`
- 列タグ一覧：`GET /v1/column-annotation?filter[tableId]=<dbId>.<tableId>`
- タグ検索：`GET /v1/column-annotation/lookup?annotationTypeName=<name>`
- 付与：`POST /v1/column-annotation/bulk?tableId=<dbId>.<tableId>`

Host: `api-data-def-repo.treasuredata.com`（他regionは公式endpointを確認）。出典：[Annotated Schema APIs](https://docs.treasure.ai/products/control-panel/security/tag-management/annotated-schema-apis-for-data-classification)、[Attach and Search](https://docs.treasure.ai/products/control-panel/security/tag-management/attaching-and-searching-for-tags-using-the-rest-api)、[Create Tags API](https://docs.treasure.ai/products/control-panel/security/tag-management/creating-editing-and-deleting-tags-using-the-rest-api)。

タグ作成例：

```json
{"data":{"attributes":{"name":"PII_EMAIL","humanReadableName":"PII Email","comment":"Email addresses","namespace":"POLICY","color":"PII"}}}
```

付与の公式例（UUID・列は置換）：

```json
{"data":[{"attributes":{"sensitive":false},"relationships":{"annotation-type":{"data":{"id":"<annotation-type-uuid>","type":"annotation-type"}},"column":{"data":{"id":"email","type":"treasure-data-column"}}},"type":"treasure-data-column"}]}
```

公式ページ間で応答のID名・pagingの表記が異なるため、実環境の応答から annotation-type UUID と付与IDを区別する。既存Policyタグを置換するか、2件目を拒否するかは記載がないため、衝突時は付与しない。

DB PBP有効時、Policyタグの付与/解除はAdminかつ対象DBのedit権限が必要（[Understanding Access Control for Tags](https://docs.treasure.ai/products/control-panel/security/tag-management/understanding-access-control-for-tags#the-account-has-db-pbp-enabled)）。

## 承認前プレビュー

```text
対象: <region> / account <ID>
作成するタグ: <name, namespace, color> / 再利用: <name, UUID>
付与: <N>列 / <M>テーブル / <K>DB
既存Policyタグ衝突: <件数。0でなければ停止>
影響: 既存ポリシーの except:true / scopeなしルール / View・Masked・None
未解決の再作成リスク: <件数と許容理由>
payload SHA-256: <完全な値>
```

承認文例：「上記のaccountで、SHA-256〈値〉のタグ作成・付与を実行してよいですか？ ポリシー変更と利用者割当は行いません。」

## 実行

- 1テーブルまたは小バッチずつ、直前にタグとschemaを再取得する。
- 応答だけでなくGETで期待との差を確認する。
- 部分成功・タイムアウト・不明応答では停止し、自動再送しない。
- 既に同じタグがある場合はno-op。違うPolicyタグなら停止して判断を求める。
- receiptは値・秘密を含めず、intent、対象ID、時刻、結果、read-backを記録する。

## ロールバック

自動では行わない。誤付与時は、事前の状態・receipt・影響を示して、削除または前のタグへの戻しを別承認で行う。
