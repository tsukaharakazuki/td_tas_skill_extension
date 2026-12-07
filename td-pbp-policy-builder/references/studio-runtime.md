# 標準実行環境 — Treasure AI Studio・SSOログイン済みAdmin

## このSkillの運用前提

**通常はTreasure AI Studio（Web）で実行し、対象Treasure Dataアカウントにログイン済み、実行ユーザーはTDのAdminである。** 既知の前提を最初から質問し直さない。

- 「ログインしてください」「Adminですか」「APIキーを発行・設定してください」を開始時のチェックリストにしない。
- まず、現在のStudioセッション・公開されているTD操作ツール・設定済みtdxを使う。認証の再設定、プロファイル切替、別アカウントへの接続はしない。
- 接続先region / account IDを実行コンテキストまたは読み取り専用の取得結果から確認し、取得できた情報を利用者に提示する。既知の値を再入力させない。複数候補・不明・不一致の場合だけ対象を質問する。
- Admin前提は対話を省くためのもの。操作時のaccount ID照合、権限エラー検知、PBP機能・ツールの利用可否、書き込み前の最終承認は省略しない。
- TDユーザーがAdminであることと、StudioのOrganization設定の管理者ロールは別。Organization設定の変更は本Skillの機能ではない。

## 公式のログインと認証の仕組み

根拠：

1. [SSO Login — Web](https://docs.treasure.ai/products/ai-studio/security/sso-login#web)
2. [Security — Credentials Never Enter the Sandbox](https://docs.treasure.ai/products/ai-studio/security#credentials-never-enter-the-sandbox)
3. [Access Control](https://docs.treasure.ai/products/ai-studio/security/access-control)
4. [Treasure Data Connection](https://docs.treasure.ai/products/ai-studio/connections/treasure-data)

公式説明では、Studioは既存TDアカウントをOAuth 2.0 Authorization Code + PKCEとSSOで認証する。Webは開いたURLでregionが選ばれ、通常のサインインに別のAPIキー管理は不要。regionはSettings > ProfileのEnvironment（例 `production-us01`）でも確認できる。

実トークンはsandboxに置かれない。tdxはplatformが用意したplaceholderを使い、外向きリクエストの境界で実際の資格情報へ置換される。エージェントが実トークンを取り出す手順は不要であり、行ってはいけない。

Studioのログインと個別のTD connector認可は同一の画面操作ではないが、このSkillでは**対象TDへの接続も済んでいる**前提で先へ進む。接続が実際に失敗したときだけ、実行先の接続確認・再認可を案内する。

- Cookie、localStorage、ブラウザプロファイル、キーチェーン、認証設定ファイル、placeholderの読取元ファイルを開かない。
- トークンを抽出してPythonへ渡す、環境変数へコピーする、自前のAuthorizationヘッダーへ転用する、といった方法を取らない。
- コネクタに設定されたpolicyの制限をAdmin経路や別の資格情報で回避しない。
- 401/403では、接続・権限・コネクタpolicy・機能・現在のセッションを確認する。通常の利用者へAPIキー発行を求めない。

## 操作経路の優先順

### 1. Studioが公開する認証済みTD / PBP操作ツール

実行環境のツール一覧とschemaを調べる。ユーザー・account・既存policy一覧、権限、列制御、割当、作成・権限設定のうち、**実際に提供されている操作だけ**を使う。存在しないツール名やHTTP引数を捏造しない。

読み取り専用の棚卸しには作成承認は不要。PBP作成には設計書・payload・SHA-256・対象・割当0人を示した別途の明示承認が必要。

### 2. 認証済みtdxの構造化コマンド

専用ツールで不足する読み取りは、platformに設定済みのtdxを使う。

- `tdx user --json`：現在のユーザーの情報（最小限だけ利用）
- `tdx policy --json`：現在ユーザーのaccount ID・ポリシー情報
- `tdx policy list --json`：既存ポリシー一覧
- `tdx policy show <正式ID> --json`：通常権限・割当等

同梱 `studio_session.py` はこれらをプロファイル・site上書きなしで呼ぶ読み取り専用adapter。`inventory_fetch.py` と `policy_api.py preflight` の**既定は `--auth studio`**。TD_API_KEYが存在していても、自動でそちらへ切り替えない。

現時点のtdx構造化showが列ルールを返さない場合は、不明として残す。将来の出力が変わっても、返されたときだけ採用する。作成・権限PATCHを行う構造化コマンドは確認できていないため、同梱tdx adapterのwriteは無効にしている。Studioの専用PBPツールが提供されていればそちらで実行し、なければ設計書・previewまでで止める。「ログイン済み＝どの操作も公開済み」と説明しない。

`tdx status`のsite確認はCLIの既知の表示形式からsite部分だけを厳格に読む。形式不明・複数候補・region不一致なら停止し、別regionへの自動切替はしない。statusに含まれ得るユーザー詳細や認証情報をログ・帳票へ流さない。

### 3. Studio外で明示的に選ぶREST API-key方式（任意）

既存の `--auth api-key` はStudio外で管理者が明示選択する互換機能として残す。この場合のみ、事前に安全な環境へ設定済みのTD_API_KEYを利用する。**Studio標準フローでは選ばない・案内を最初にしない・自動fallbackしない**。

`tdx api` は既定で無効のraw API機能。専用コマンドの不足を理由に、有効化設定をAIが書いたり、SDK・curl・別クレデンシャルで同じ制限を迂回したりしない。参考：[API Command Safety](https://tdx.treasure.ai/guide/api-command-safety)。

## tdx認証の回復（キーチェーン拒否・認証なし）

### 症状

Studioの実行環境でtdxを呼ぶと、次のような表示で失敗することがある。

- `Keychain access denied`（OSのキーチェーンを読めない）
- `No credential found` / `Authentication failed`
- `tdx profile: N/A (site: ...)` のように、サイトだけ表示される

ブラウザ上のSSOログインが済んでいても起こり得る。Studioの実行環境はOSのキーチェーンに届かないためで、ログインのやり直しやAPIキー発行では解決しないことが多い。

### 手順

1. 最初に `tdx status --no-color` を読み取りだけで実行し、失敗を確認する。
2. `mcp__tas__request_connection(connector_kind="td")` が**この実行環境で利用できる場合のみ**呼び出す。`Connection created successfully` が返ったら、`tdx status --no-color` を1回だけ再実行して確認する。
3. 利用できない、または再確認も失敗する場合は、Studioの **Settings → Connections** で Treasure Data の接続を再認可するようユーザーに伝えて停止する。
4. 復旧後に、対象のaccount / regionを表示してから、棚卸しや権限の読み取りを行う。

### 避けること

- `tdx auth setup` を実行しない（対話操作が必要で、Studioの実行環境では完了しない）。
- 認証ファイル、環境変数、Cookie、キーチェーンの内容を読んで代わりに使わない。
- 失敗の原因をAPIキーの不足と決めつけて、利用者にキーの発行を求めない。
- `tdx api` を有効化せず、別のHTTP手段で同じ読み取りを回避しない。

### 確認済みの範囲

- ローカルの tdx 2026.10.5 では、`studio_session.py` の判定（キーチェーン拒否・認証なしの検出と停止）を、モックのテストで確認済み。
- 現場の実行報告（tdx 2026.12.0）では、上記の手順で復旧し、既存の読み取りが完了したとの記録がある。
- `mcp__tas__request_connection` は、ローカルのTreasure Work環境では利用できないため、この手順のうち手順2は実機で確認できていない。

## 配置とパス

- 対象work folderの `$WORKSPACE_ROOT/.claude/skills/td-pbp-policy-builder/` に一式を置く。SKILL.mdだけでなくassets / scripts / references / examples / testsも必要。
- 案件の出力は `$WORKSPACE_ROOT/pbp-cases/<案件名>-<YYYYMMDD>/`（CASE）。固定の `/Users/...` や不明なcwdに依存しない。
- WorkのローカルSkillはStudioには自動共有されない。folderへ配置する。
- work folderの権限範囲を確認し、スナップショット・割当案等の運用情報は必要最小限にする。秘密値をファイルへ書かず、公開GitHubには架空の見本だけを含める。

## ツール不足・セッションエラーの場合

- 専用PBPツールがなければtdxの読める範囲まで。列制御等の未対応箇所はunavailableとし、0件と偽らない。
- Pythonがなければ対話・設定案まで。Excelを生成したと報告しない。
- Google Sheetsはその実行先の連携を使い、保存先・共有対象は環境ごとに確認する。連携がなければXLSXで渡す。
- セッション切れが確認されたときだけStudioのSSO・接続確認へ案内。ログインのためのregion変更や別ユーザーへの切替は行わない。
- Work専用MCP名をStudioにもあると仮定しない。通常のチャットで質問し、利用可能なツールのschemaに従う。

## 別環境での受入確認

1. オフラインのモックテストと架空sampleからのExcel生成。
2. ログイン済みAdminセッションで、APIキーを発行せず現在のaccount / regionの整合を確認。
3. 既存一覧・権限・割当を収集。不明な列ルールをunavailableと表示。
4. 専用PBPの作成・設定ツールがある場合だけ、別途の最終承認後に新規・未割当ポリシーを作り、GET比較と割当0人を確認。
5. ツールが提供されない場合は設計までで止まり、キー発行やraw API有効化を要求しないことを確認。
6. 利用者への割当と実効権限試験は別工程・別承認。未実施はpassにしない。

本更新では、実Studioセッションや実アカウントへの操作は実施しない。ローカルモックの成功を実機の認証・作成ツールの動作確認とは扱わない。
