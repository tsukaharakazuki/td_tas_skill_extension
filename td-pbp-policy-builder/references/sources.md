# 公式資料の参照範囲と一般管理ルール

確認日：2026-12-07。公式の英文資料を設計用に日本語で要約したもので、原文の全文複製ではない。

## 対象範囲と索引

| 分野 | 同梱の要約と訪問URL記録 |
|---|---|
| Database / Workflow / Authentication / Sources / Destinations | [database-workflow-auth.md](database-workflow-auth.md)（末尾に訪問URL・対象外の記録） |
| Audience Studio / 属性可視性 / カラムタグ / LLM / AI Studio export | [audience-column-llm.md](audience-column-llm.md)（末尾に訪問URL・取得状況・対象外の記録） |
| API payload・認証・適用の安全手順 | [api-safety.md](api-safety.md) |
| 実行環境の違い・別環境の受入確認 | [studio-runtime.md](studio-runtime.md) |

PBPカテゴリとそこから派生する権限・可視性・タグ・実行主体の重要ページを対象にした。関連する一般製品機能・第三者サービス・全画像の詳細まで再帰的に全取得したという意味ではない。資料間の差異、未取得・対象外は分野別資料に残し、実環境の既定値や有効化状態を確認済みとは扱わない。

## Studio SSO・ログイン済みAdminの標準前提

- [SSO Login — Web](https://docs.treasure.ai/products/ai-studio/security/sso-login#web)：既存TDアカウントのSSO、OAuth 2.0 Authorization Code + PKCE。WebのURLでregionが決まる。通常のログインに別APIキー管理は不要。
- [Credentials Never Enter the Sandbox](https://docs.treasure.ai/products/ai-studio/security#credentials-never-enter-the-sandbox)：tdxはplatformが用意したplaceholderを送り、実トークンはネットワーク境界で置換される。実資格情報は読まない。
- [Access Control](https://docs.treasure.ai/products/ai-studio/security/access-control)：既存の利用者権限がデータアクセスに適用される。StudioのOrganization AdminロールはTD Adminと区別する。
- [TD connector](https://docs.treasure.ai/products/ai-studio/connections/treasure-data)：既存接続を利用し、コネクタ側のpolicy制限を尊重する。SSOログインと個別コネクタの認可を混同しない。
- [tdx raw APIの安全制限](https://tdx.treasure.ai/guide/api-command-safety)：無効のraw APIをAIが有効化しない。操作不足を別SDK・curl等で迂回しない。

このSkillでは「対象TDに接続済み・実行ユーザーはAdmin」を運用前提とする。認証済み操作の不足とログイン不足は区別し、キー発行を通常フローにしない。

## ポリシーの一般管理

- [About Policies and Permissions](https://docs.treasure.ai/products/control-panel/security/policies)：Policiesは購入済みアカウント向け。Account Owner / Administratorが定義・管理し、一人に複数ポリシーを割当可能。
- [Plan your Policy Structure](https://docs.treasure.ai/products/control-panel/security/policies/plan-your-policy-structure)：権限マトリクスを使った設計、地域・委託先・役割・用途が分かる命名と説明を検討する。
- [Creating Policies](https://docs.treasure.ai/products/control-panel/security/policies/creating-policies)：Control Panel > Policiesから名称・説明で作成し、その後権限を設定する。
- [Applying Policies](https://docs.treasure.ai/products/control-panel/security/policies/applying-policies)：Applied Toからユーザーへ、またはUsersのPoliciesから割当。既存ポリシーの保存済み変更は割当先全員に影響する。分野別の反映時間（Workflow最大5分等）も別に考慮する。
- [Deleting Policies](https://docs.treasure.ai/products/control-panel/security/policies/deleting-policies)：ユーザー割当が残るポリシーは削除できない。本Skillは削除を自動化しない。

## ユーザー種別・委任

- [Types of Users](https://docs.treasure.ai/products/control-panel/security/users/types-of-users-in-a-treasure-data-account)：Ownerは一人、Administrator、Restricted Userの3種。Restrictedは新規ユーザーの既定。役割ポリシーとユーザー種別を混同しない。
- [Changing User Types](https://docs.treasure.ai/products/control-panel/security/users/changing-user-types)：RestrictedからAdminへの昇格はOwner/Admin、AdminからRestrictedへの変更はOwner。ここでは種別変更を行わない。
- [Delegated Groups](https://docs.treasure.ai/products/control-panel/security/users/delegated-groups)：TD管理者が利用可能なポリシーと委任管理者を指定し、地域等の管理を分担する。
- [Creating Delegated Groups](https://docs.treasure.ai/products/control-panel/security/users/creating-delegated-groups)：グループに選んだポリシーは自動で全員へ付与されない。別途の割当が必要。少なくとも一人の委任管理者が必要。
- [Managing Delegated Groups](https://docs.treasure.ai/products/control-panel/security/users/managing-delegated-groups)：委任管理者は自分が管理するグループで、割当が許されたポリシーだけを選べる。本clientは委任のみの管理者を保守的に対象外とする。

Owner/Adminの一般説明だけで「DB PBPでも管理者は自動で全DBにアクセス可能」と結論しない。Database PBPの有効化・管理者自身への権限は分野別資料を優先する。

## リージョンとAPI

- [Treasure Console URLs](https://docs.treasure.ai/apis/endpoints/endpoints#treasure-console-urls)：US `us01`、Europe `eu01`、Korea `ap02`、Japan `ap01` または `co.jp`。標準とv5のURLを [regions.json](../assets/regions.json) に収録。`jp01`は公式表記ではないため使わない。
- [Permission Policy API解説](https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api)：CRUD・割当・権限の説明。一部表記差がある。
- [現行OpenAPI v3](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)：実装するresource・operation・型の基準。古い例の単数 `/permission` ではなく複数 `/permissions` を採用。
- [現行Policy Permissions定義](https://docs.treasure.ai/apis/td_api_v3-public/access-control-permissions/updatepermissionbypolicyid)：permission-spec.jsonのresource定義と照合。
- [Database Accessの入口](https://docs.treasure.ai/products/control-panel/security/policies/about-database-access-control)と[Legacy Database Access Matrix](https://docs.treasure.ai/products/control-panel/security/policies/database-access-control-matrix)：旧ユーザー単位モデルとPBPを区別する。LegacyのFull AccessとPBPの全DB Fullをそのまま置換しない。

## 重要な意味の区別

- PBPで未指定の項目が、必ず拒否されるとは限らない。Audience属性は未設定Clearとなる条件がある。
- AudienceのPIIは実値の表示や新規条件利用を制限するが、Activation出力は可能。物理列のマスクや同意管理とは別。
- Workflow権限、カラム可視性、フォルダ継承等の既知の加算規則を確認する。ただし全カテゴリ一律のdeny優先ルールを創作しない。
- Workflowのデフォルトの実行用資格情報は**pushしたユーザー**に由来し、Runしたユーザーと同一とは限らない。project secretやtaskごとのキー指定も確認する。
- 通常権限のPATCHで未指定キーがどう扱われるかは、現行schemaだけでは断定しない。一方、column_permissions配列の全置換はDBスコープ専用ガイドに記載されている。

本Skillの実装は新規・未割当作成に限定し、これらの曖昧さが残る既存ポリシーの更新には進まない。
