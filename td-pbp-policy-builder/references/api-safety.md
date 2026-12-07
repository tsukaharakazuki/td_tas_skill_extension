# API作成 — 最終確認と明示承認の後だけ

## 実装範囲

このSkillが自動実行できる書き込みは、**新規ポリシーの作成と、その新規・未割当ポリシーへのpermissions / column_permissions設定のみ**。

- 既存ポリシーの更新・削除・名前変更は実装しない。
- 利用者への割当・割当解除・ユーザー種別変更・Delegated Group変更は実装しない。
- カラムへのタグ付け、PBPの有効化、旧Databaseモデルからの移行も行わない。
- ワークフロー、キャンペーン、ジャーニー、外部配信は起動しない。
- assignmentsがJSONにあってもAPIでは**0人への割当**。
- 作成済みと、利用者への反映・実効権限テスト完了は別々に報告する。

## 正式な契約と資料差異

基準: [Treasure Data API v3 OpenAPI](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)、[permission更新の現行定義](https://docs.treasure.ai/apis/td_api_v3-public/access-control-permissions/updatepermissionbypolicyid)。解説: [Permission Policy API](https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api)。確認日2026-12-07。

| 操作 | パス（固定hostの後） | body |
|---|---|---|
| 操作者確認 | GET /v3/user/show | なし |
| 操作者のaccount確認 | GET /v3/access_control/users/{user_id} | なし |
| 既存名確認 | GET /v3/access_control/policies | なし |
| 新規作成 | POST /v3/access_control/policies | `{"policy":{"name":"...","description":"..."}}` |
| 新規の操作権限設定 | PATCH /v3/access_control/policies/{new_id}/permissions | resource別配列のオブジェクトを直接送信。permissionsラッパーなし |
| 新規の列制御設定 | PATCH /v3/access_control/policies/{new_id}/column_permissions | `{"column_permissions":[...]}` |
| 読み戻し | GET /v3/access_control/policies/{new_id} と /permissions と /column_permissions | なし |
| 未割当確認 | GET /v3/access_control/policies/{new_id}/users | なし |

- 古い解説表の `/permission` 単数ではなく、現行定義の **`/permissions` 複数**を使う。
- MasterSegmentColumnの `operations` 複数・view_non_piiを採用せず、現行 `operation` とenumを使う。
- MasterSegmentConfigsの全権を古い説明の `full` から生成しない。現行はview/edit/owner_manage。
- Sources/Destinationsには現行enum上restricted/fullがあるが、UI Fullとの対応やアカウント世代差を推測しない。
- 通常のAudience default Blockedをmigration-purpose enumで代用しない。manual_stepsが残る設計は自動作成しない。
- 列ルールPATCHは全配列置換。ここでは新規・未割当のみ扱うが、完全な配列を設計する。
- API schemaは利用環境の機能有効化を保証しない。granular authentication / DB PBP / 列制御 / LLM等を事前に確認する。

## 認証・ホスト

**標準は、Treasure AI Studioで対象TDにSSOログイン・接続済みのAdmin。** 認証済みの公開PBPツールを利用し、APIキーを発行・設定してもらう質問やログインのやり直しは行わない。tdxも既存セッションを利用する。根拠は [SSO Web](https://docs.treasure.ai/products/ai-studio/security/sso-login#web) と [sandboxの資格情報隔離](https://docs.treasure.ai/products/ai-studio/security#credentials-never-enter-the-sandbox)。詳細は `studio-runtime.md`。

実トークン・Cookie・認証設定ファイルを抽出しない。コネクタの認可制限を別認証やraw APIで回避しない。`tdx api` をAIが有効化したり、構造化CLIにない作成機能をSDK等で迂回したりしない。セッション・account・機能・実際に公開される操作だけをread-onlyで確認し、エラー時に限り実行先の接続確認を案内する。

Studio外の任意の互換手段としてのみ **`--auth api-key`** を残す。明示選択時に限り、安全に設定済みの `TD_API_KEY` を読む。既定の `--auth studio` が失敗しても自動でキー方式へ切り替えない。秘密値を会話・引数・ファイル・receipt・Gitへ出さず、プロファイル・siteを切り替えない。

| region | HTTPS host |
|---|---|
| us01 | api.treasuredata.com |
| ap01（公式別名 co.jp） | api.treasuredata.co.jp |
| eu01 | api.eu01.treasuredata.com |
| ap02 | api.ap02.treasuredata.com |

[公式Treasure Console URLsとEndpoint一覧](https://docs.treasure.ai/apis/endpoints/endpoints#treasure-console-urls)とOpenAPIにある4 hostのみ許可する。標準/v5のConsole URL対応は `assets/regions.json` を使う。`jp01` は公式別名ではないため拒否し、任意URL・host・pathの上書き、HTTP、redirectを許可しない。ap03等は未検証で停止する。

## 実行手順

### 1. Excelで設計を確定する

対象アカウント・リージョン・環境、全ロール、許可／できなくなること、対象の正式ID、既存権限、個人情報、持ち出し、テスト計画を提示する。全7分野の確認・未決解消後のみstatusをreviewedにする。実機テストの未実施はそのままnot_run。

ローカルvalidatorは、未確認ID、未解決事項、manual_steps、未確認分野、リスク確認不足、失敗テスト等をブロックする。ただし「verified:true」は事前確認の記録であり実行時の自動ID再解決ではない。

### 2. オフラインpreview

```bash
python3 -I "$SKILL_DIR/scripts/policy_api.py" preview --plan "$CASE_DIR/plan.json"
```

ネットワークも資格情報も不要。実際のPOST/PATCH body、新規IDのplaceholder、設計SHA-256を表示する。この出力はAPI呼び出しではない。

### 3. 読み取り専用preflight

顧客が作成を希望し、対象が確認できた場合に行う。

```bash
python3 -I "$SKILL_DIR/scripts/policy_api.py" preflight --plan "$CASE_DIR/plan.json"
```

既定は `--auth studio`。認証済みtdxの構造化コマンドをGET相当の読み取りに使い、実アカウントIDと実行権限・既存名の衝突を確認する。Adminですかと聞き直さず、バックグラウンドの整合検査として行う。列ルールがCLIに未提供ならschema_probesへunavailableを残し、`read_only_preflight_partial` と返す。実行可能な書き込みツールの存在や列の読取成功を保証するものではない。対象resource自体の確認は事前inventory証跡を使う。

### 4. 人間の最終承認

以下を平易な言葉で示し、**その後のユーザーの明示返答**を待つ。

> 対象は〈リージョン〉のTDアカウント〈ID〉〈sandbox/production〉です。
> 〈ポリシー名一覧〉の新規ポリシー〈N〉件を、Excelの設計どおり作成します。
> 既存ポリシーは変更・削除しません。利用者には誰も割り当てません。
> 主な許可は〈業務で説明〉、注意点は〈PII・出力・全体権限等〉です。
> ユーザーへの反映と実ユーザーの許可・拒否試験は、別工程として残ります。
> 設計SHA-256は〈完全な値〉です。この内容で新規・未割当作成を実行してよいですか？

「Excelを作って」「良さそう」「APIで作成できるようにして」は実行承認ではない。顧客の具体的な作成依頼・対象確定後の最終承認が必要。返答が曖昧なら再確認し、previewの繰返しで同意を代替しない。

### 5. Studioの認証済みPBPツールで実行（承認後のみ）

最終承認を求める前に、その環境に作成・通常権限設定・必要な列設定・GET比較・未割当確認のツールがあるかschemaで確認する。確認できない場合は作成を始めず、「ログイン不足」ではなく「この環境の公開操作の不足」と説明する。ログインやAdmin前提でも、未提供操作を実行できると仮定しない。

1. 明示承認後、設計SHA-256を再計算して一致を確認する。対象accountも読み戻して一致を確認する。
2. 新規receiptへ対象、region、承認時刻、SHA、割当0人の作成スコープを記録する。
3. 作成ツールを呼ぶ**前**にpending intentを保存する。成功した新規IDは次の操作の前に永続化する。
4. 新規ID・account・名称・割当0人をGET検査してから、その新規ポリシーにだけ権限を設定する。各操作前後を記録し、列ルールは完全配列として扱う。
5. GETで完全な定義を比較し、最後に割当0人を再確認する。不一致・不明・途中失敗なら停止し、自動再試行・削除・割当は行わない。

ツール名とrequestは**実行先の公開schema**に従い、文書のHTTPパスを任意のツールに押し込まない。raw APIの無効化を別SDKやcurlで迂回しない。同梱tdx adapterは読み取り専用のため、`apply --auth studio` は書き込み前・receipt作成前に未対応として停止する。

### 6. Studio外の任意API-key方式

通常は使わない。管理者が明示選択した別環境で既存のREST clientを使う場合だけ、以下のapproval recordとコマンドが利用できる。CLIでは端末による確認、端末なしでは**実際のチャット承認後だけ** `approval.json` を新規作成して渡す。案件保存先は `$WORKSPACE_ROOT/pbp-cases/<案件名>-<YYYYMMDD>`。

```json
{
  "plan_sha256": "承認対象の完全なSHA-256",
  "account_id": "承認した対象アカウントID",
  "scope": "create_unassigned",
  "approved_at": "2026-12-07T12:00:00+09:00",
  "confirmation": "CREATE UNASSIGNED 対象アカウントID"
}
```

承認記録は会話上の承認を保存する**監査用記録**で、人間本人を認証する署名ではない。承認前に生成・流用しない。自動stdinで端末確認を迂回しない。

```bash
python3 -I "$SKILL_DIR/scripts/policy_api.py" apply --auth api-key \
  --plan "$CASE_DIR/plan.json" \
  --approved-sha256 "承認された完全なSHA-256" \
  --confirm-account "承認されたアカウントID" \
  --confirm-create-unassigned \
  --approval-record "$CASE_DIR/approval.json" \
  --receipt "$CASE_DIR/apply-v1-receipt.json"
```

receiptは**未存在のパス**だけを使用。フラグや承認記録は会話上の許可を代替しない。計画が1項目でも変わればSHAが変わるためExcel・preview・承認からやり直す。

## 結果と障害対応

- POST前にintentを記録し、POST応答の新規IDは次のGET/PATCHより前にreceiptへ永続化する。
- 各PATCH前後と最終チェックで未割当を確認。途中で第三者が割り当てたら停止する。
- GETと設計JSONを比較して一致した範囲だけ「保存確認済み」と報告。利用者は0人であり「利用開始済み」と言わない。
- 未指定の列制御やAPIの既定値すべての意味をclientが検証するわけではない。Audience可視性の既定Clear等は別途レビューする。
- POST/PATCHは自動再試行しない。通信切断は「作成済みか不明」と扱う。複数ポリシーは単一transactionではない。
- 途中失敗では作成済みIDとpending操作がreceiptに残る。receiptを読んでread-onlyで現状確認し、管理者へ引き継ぐ。
- 同じreceiptで再開不可。別名receiptにして安易に再実行もしない。名前衝突で停止するのは安全措置であり、既存への上書きに切り替えない。
- **自動rollback削除はしない**。削除には別途影響確認と承認が必要。ユーザーが付いたpolicyは削除できない旨を公式の[削除手順](https://docs.treasure.ai/products/control-panel/security/policies/deleting-policies)で確認する。
- APIエラー本文は秘密情報を含み得るため表示しない。必要な情報はstatus・停止段階・receiptと管理者の公式ログで調査する。
- 人の同時操作を完全にはロックできない。検査とPATCHの隙間をなくす原子的な未割当保証はないため、管理者が作業時間を確保し、完了まで他から割り当てない運用を取る。
