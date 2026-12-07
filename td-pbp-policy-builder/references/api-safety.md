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

クレデンシャルは安全に設定済みの実行環境変数 `TD_API_KEY` からのみ読む。APIキーを会話・コマンド引数・JSON・Excel・receipt・Gitへ入れない。`set -x`やenv表示も使わない。

Treasure Workのプロファイルを切り替えない。アプリのログインやAI StudioのTDコネクタ接続と、補助Pythonプロセスの環境変数は別物であり、自動的にTD_API_KEYが渡ると約束しない。AI Studioでは対象folderの実行環境へ秘密値を安全に注入できることとHTTPS接続を確認する。資格情報が未設定なら作成を止め、Excel・JSON・previewまでを渡す。実行環境の違いは `references/studio-runtime.md` を参照。Workコネクタの401/403ならSettingsのAdd Account / Re-authenticateへ、Studioならその実行先の接続・認証設定へ案内する。権限不足は管理者に確認する。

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

GETだけ。Owner/Adminの操作者、実アカウントID、既存ポリシー名の衝突を確認。既存ポリシーがあれば既知のread API形も検査する。委任管理者のみの権限は本clientでは保守的に停止する。resourceそのものの存在は事前inventory証跡を使い、ここでは再解決しない。

### 4. 人間の最終承認

以下を平易な言葉で示し、**その後のユーザーの明示返答**を待つ。

> 対象は〈リージョン〉のTDアカウント〈ID〉〈sandbox/production〉です。
> 〈ポリシー名一覧〉の新規ポリシー〈N〉件を、Excelの設計どおり作成します。
> 既存ポリシーは変更・削除しません。利用者には誰も割り当てません。
> 主な許可は〈業務で説明〉、注意点は〈PII・出力・全体権限等〉です。
> ユーザーへの反映と実ユーザーの許可・拒否試験は、別工程として残ります。
> 設計SHA-256は〈完全な値〉です。この内容で新規・未割当作成を実行してよいですか？

「Excelを作って」「良さそう」「APIで作成できるようにして」は実行承認ではない。顧客の具体的な作成依頼・対象確定後の最終承認が必要。返答が曖昧なら再確認し、previewの繰返しで同意を代替しない。

### 5. 実行（承認後のみ）

CLI端末がある環境では以下に加えて対話確認が必要。Treasure AI Studio / Treasure Work等の端末がない環境では、**実際のチャット承認を受けた後だけ** `approval.json` を案件フォルダに新規作成し、`--approval-record`で渡す。AI Studioでは `CASE_DIR="$WORKSPACE_ROOT/pbp-cases/<案件名>-<YYYYMMDD>"` を使う。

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
python3 -I "$SKILL_DIR/scripts/policy_api.py" apply \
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
