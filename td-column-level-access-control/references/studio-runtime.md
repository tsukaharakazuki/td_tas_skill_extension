# 実行環境・認証・承認境界

## 標準前提

Treasure AI Studio（Web）で、対象TDアカウントにSSO接続済みのAdminが実行する。ログイン・Admin・APIキーを開始時の質問にしない。ただし、対象account / region、使用可能ツール、権限エラー、書き込み承認は毎回確認する。

参考：[Studio SSO](https://docs.treasure.ai/products/ai-studio/security/sso-login#web)、[Credentials Never Enter the Sandbox](https://docs.treasure.ai/products/ai-studio/security#credentials-never-enter-the-sandbox)。

## 接続確認（読み取りのみ）

1. `tdx status --no-color` を実行する。表示はバージョン差があるため、site・認証成功・account情報を構造化コマンドでも確認する。
2. `Keychain access denied` / `No credential found` / `Authentication failed` の場合：
   - `mcp__tas__request_connection(connector_kind="td")` が実行環境にある場合のみ呼び、成功後に `tdx status --no-color` を1回だけ再確認する。
   - なければ Studio **Settings → Connections** で Treasure Data 接続を再認可してもらい停止する。
3. `tdx auth setup`、profile/site切替、認証ファイル・環境変数・Cookie・キーチェーンの読み取り、raw APIの有効化を行わない。

## 操作の優先順

1. Studioが公開する認証済みTD / タグ / ポリシー操作。schemaで実在を確認する。
2. 設定済みtdxの構造化コマンド。確認済みの読取例：`tdx query`, `tdx databases`, `tdx tables`, `tdx describe`, `tdx wf project/workflows/sessions/attempt/timeline/pull`, `tdx job list/show/result/schedule`, `tdx users --json`, `tdx policy list/show --json`。
3. 必要な情報が取れない場合は「未取得」とし、Console手順・管理者確認へ回す。

tdxにはタグ付与・列権限PATCH・タグ作成の構造化コマンドがない前提で設計する（2026-10 tdxで確認）。将来提供されたら `--help` とdry-runで確認してから使う。

## 承認範囲

| 区分 | 例 | 承認 |
|---|---|---|
| A 読取 | メタデータ、権限、WF/ジョブログ | 対象範囲の確認 |
| B 実値サンプル | 列ごとの少量取得 | 範囲・行数・非表示方式の明示同意 |
| C ローカル改修 | SQL/digの修正案 | 依頼と差分確認 |
| D 本番変更 | push、schedule、Saved Query更新 | 対象・影響・戻し方への明示承認 |
| E データ変更 | DELETE / INSERT / 実行 | 対象、件数、空白時間、復旧への明示承認 |
| F タグ設定 | 作成・付与・削除 | account、対象列、payload SHA-256への明示承認 |
| G 権限変更 | policy PATCH・割当 | 本Skillでは行わない。PBP担当へ引継ぎ |

「良さそう」「Excelを作って」は書き込み承認ではない。承認後に対象や内容が変われば再承認する。

## データ取り扱い

- 実値は取得した実行環境の中だけで判定し、案件状態・Excelへは値なしの特徴だけ残す。
- チャット表示が明示依頼された場合も、必要最小限・マスク済みを原則とする。
- `CASE` はアクセス制限された作業フォルダ。公開GitHubへは架空データだけを置く。
