# Treasure AI Studio / Treasure Work の実行環境

## 配置とパス

- AI Studioで使う場合は、対象work folderの **`$WORKSPACE_ROOT/.claude/skills/td-pbp-policy-builder/`** にSkill一式を置く。`SKILL.md`だけでなく、assets / scripts / references / examples / testsも含める。
- `WORKSPACE_ROOT` は対象work folderの絶対パスを使う。設定済みなら使い、未設定なら実行環境が示すwork folderを確認する。固定の `/Users/...`、`/home/...`、不明なcwdから推測しない。
- AI Studioでは `SKILL_DIR="$WORKSPACE_ROOT/.claude/skills/td-pbp-policy-builder"`、案件出力は `CASE="$WORKSPACE_ROOT/pbp-cases/<案件名>-<YYYYMMDD>"`。案件フォルダはSkillの外へ作る。
- Treasure Workのローカル実行ではインストール済みSkillの絶対パスを使ってよいが、その場所はAI Studioには自動共有されない。リモートにはfolder Skillとして配置する。
- 同期されるwork folderの内容は、そのfolderの閲覧者にも見える。メールや割当案等の個人情報は必要最小限にし、APIキーを含むファイルを置かない。公開GitHubリポジトリには架空の見本だけを含める。

## 機能別の前提

| 機能 | Treasure Work | Treasure AI Studio |
|---|---|---|
| 対話・設計書 | このSkillのファイル | 対象folderに配置したSkillのファイル |
| JSON検証・XLSX | Python 3標準ライブラリ | Python 3実行・folderの読み書きが可能なら同じスクリプト。実機未検証 |
| Google Sheets | 接続済みGoogle MCP | **その環境で利用可能な**Google連携を確認。WorkのMCP名を前提にしない |
| 既存棚卸し | inventory_fetchは管理者資格情報でGETのみ。inventory_reportはsnapshotからオフライン | 同じスクリプト。安全な資格情報注入がなければ保存済みsnapshotの要約まで。実機未検証 |
| API preview | Python、資格情報不要、オフライン | 同左 |
| API preflight / apply | 管理者権限の安全なruntime資格情報 | 外向きHTTPSと安全に注入されたTD_API_KEYが必要。StudioのTD connector接続だけでは代用不可 |
| 作成の承認 | チャット承認後にapproval記録 | 対象・SHAを提示し、実際のチャット返答後だけapproval記録 |

本パッケージはAI Studio側のコネクタ設定や秘密情報の注入方法を変更しない。`TD_API_KEY`が存在するかは値を表示せず確認し、未設定ならAPI操作を停止してExcel・JSON・previewまでを渡す。キーを会話で質問したり、アプリやユーザーのローカル設定から抽出したりしない。

このPython clientは固定ホストへ直接RESTを呼ぶ方式であり、AI StudioのTDコネクタに設定されたpolicyの絞り込みが**自動で適用されるとは限らない**。管理者クレデンシャルを使う作成処理として、別途の明示承認と対象確認が必要。コネクタで見える範囲を管理者RESTで無断に拡張しない。

## 実行ツールがない場合

- Python実行やファイル操作が利用できなければ、対話と設計案までに留める。XLSXやAPI呼び出しを実行済みと報告しない。
- Google Sheets連携がなければXLSXを渡す。環境ごとに保存先・共有対象を確認し、特定フォルダを固定しない。利用可能なコネクタは実行先で確認する。
- ブラウザのないStudio環境でも、仕様参照と対話は同梱の日本語referencesから行える。変更され得る仕様や不明点は、利用可能な公式資料の読み取りツールで再確認し、取れなければ未確認にする。
- Work専用の `open_file`、`write_skill`、`google_sheets_*`、`AskUserQuestion` 等をStudioで呼べるとは仮定しない。問いかけは通常のチャットでも行える。

## 別環境で行う受入確認

1. `python3 -I -B -m unittest discover -s "$SKILL_DIR/tests" -t "$SKILL_DIR/tests"`（オフライン）。
2. 新規案件フォルダへ架空のsample-planからXLSXを出力し、ファイルとして取得できることを確認。
3. 資格情報なしのpreviewが動き、draftのpreflight/applyが止まることを確認。
4. 顧客がAPI作成を希望した時だけ、実在IDと根拠を確認したreviewed planでread-only preflight。今回のSkill公開作業では実行していない。
5. 別途の最終承認を受けてから、新規・未割当の少数ポリシーを作成し、GETの一致と割当0人を確認。自動rollbackはしない。
6. 利用者への割当と実効権限の許可・拒否試験は別工程・別承認。未実施をpassにしない。

ローカルのモックテスト成功は、AI Studioのネットワーク・認証・ファイル取得・Google連携の動作確認を意味しない。
