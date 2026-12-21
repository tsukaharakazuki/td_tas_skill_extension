# 検証記録

確認日: 2026-12-21。作成支援: Treasure Work。

## 実際に行った確認

### オフラインのテスト

| コマンド | 結果 |
|---|---|
| `node --check`（lw.mjs / model.mjs / editor.js） | 成功 |
| `node scripts/lw.mjs check` | `ok: true`（必須22ファイル、参照11資料） |
| `CHROME_BIN="<Chrome>" node --test tests/core.test.mjs tests/editor.test.mjs` | **22件成功、0件失敗**（core 11件、editor 11件。Chromeの`sandbox="allow-scripts"`のiframeでの操作を含む） |
| `python3 -I tests/test_tools.py` | 8件成功 |
| `python3 -I tests/test_wf.py` | 13件成功（差し込み、UTM・マッピングKEY、textV2、テスト／本番の安全確認、multicastと二重送信の除外、検証失敗での停止、失敗時の扱い、リッチメニューの作成・alias・一括紐付け。LINE・TDはモック） |

core の内容: 全18 presetのネイティブ型へのコンパイル、テンプレートの上限、creativeIdと予約語、変数、計測、リッチメニュー（タブのalias・richmenuswitch・コネクタ設定）、new → import → plan → export、古い画面・計画の拒否、`wf_project.py` の init → segment-sql → add-creative → check → enable-prod。

### tdx（送信なし）

- `tdx wf push --dry-run`（合成データで生成したプロジェクト: メッセージ1件＋マッピングWF）: **成功**。21ファイルを新規として認識し、.digの検証を通過。何もpushしていない。
- `tdx connection schema line_messaging --json`（読み取り）: リッチメニューの`target: rich_menu`、`rich_menu_action`、`use_rich_menu_id`、`rich_menu_id`、`rich_menu_skip_invalid_users`、`batch_size_multicast`などを確認し、コネクタ設定に使用。
- `tdx wf run --help`: 形式は`<project>.<workflow>`、`--dry-run`あり。`tdx wf validate`は無い。

### LINEの仕様

LINE Messaging APIのOpenAPI（`line/line-openapi`の`messaging-api.yml`）で、メッセージ型の項目・上限、push/multicastの最大5メッセージ、multicastの500人、`X-Line-Retry-Key`（409は受付済み）、`/v2/bot/message/validate/push`、リッチメニューのvalidate・作成・画像（api-data.line.me）・alias・一括紐付け（500人）を確認した。

## 未確認（実機で確かめる項目）

TDのWF実行とLINEへの送信は、まだ一度も行っていない。初回のテスト送信で次を確認する（[tests/scenarios.md](tests/scenarios.md)）。

| 項目 | 内容 |
|---|---|
| `!include` と `_export` の併用 | ランチャーで`!include : config/common.yml`と`creative_id`などを並べた形がサーバーで解釈されるか |
| 入れ子の`py>` | `call>`先（`creatives/<id>/`）のフォルダで`lw_entry.py`が読み込まれ、`common/`を見つけるか |
| `treasuredata/customscript-python:3.12.11-td4`での実行 | 同梱の`pytd` 2.2.0・`pandas` 2.3での`query`と`load_table_from_dataframe(writer="bulk_import")`（同梱のためpip installは発生しない想定） |
| `td>`の`CREATE TABLE IF NOT EXISTS` | 権限と、`database:`無しでの完全修飾名 |
| `${rich_menu_id}`の受け渡し | Pythonの`digdag.env.store`から`result_settings`へ |
| コネクタでのリッチメニュー紐付け | `result_connection`＋`result_settings`の形、`line_uid`列の受け付け |
| `td> insert_into`の列 | 送信ログへの位置での挿入（全列をDDLの順で並べている） |
| イメージマップの画像 | `{baseUrl}/{幅}`の取得（配信元の準備） |
| LINEの表示 | 全型の実機での表示、クイックリプライ、送信者の表示、差し込み後の文字数 |
| マッピング | Webログの`td_url`に`trk_id`が残り、突合できるか |
| AI Studio実機 | エディタのiframe・コピー保存（ローカルのChromeでは確認済み） |
