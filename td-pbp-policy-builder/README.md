# td-pbp-policy-builder

Treasure DataのPBP（Policies and Permissions）を、非エンジニアのマーケターでも**業務の言葉**で決められるように、対話で設計するSkillです。

0. **既存の状況整理**：ポリシー一覧・権限・列制御・割当IDをGETだけで収集し、日本語サマリーと8タブExcelへ出力する（新規設計をせず、この機能だけでも利用可能）
1. ユースケース別にヒアリングし、利用者タイプごとの権限を決める
2. 設計を1つのJSONに保存し、検証する
3. Excel（11タブ）またはGoogleスプレッドシートに出力して、関係者で確認する
4. 顧客が希望し、明示承認された場合のみ、**新規・未割当**のポリシーをPermission Policy APIで作成する

設計の段階ではTDの権限を変更しません。既存ポリシーの変更・削除、利用者への割当、ワークフローや配信の実行は行いません。

## 導入

- `SKILL.md` を入口にしてください。**Treasure AI Studio**では、対象work folderの `$WORKSPACE_ROOT/.claude/skills/td-pbp-policy-builder/` にフォルダ一式を配置します。Treasure Workのローカル版は `~/.treasure-work/.claude/skills/td-pbp-policy-builder/` です。ローカルの配置だけではStudioに共有されません。
- 案件出力は `$WORKSPACE_ROOT/pbp-cases/<案件名>-<YYYYMMDD>/` へ保存します。実行先ごとのツール・認証の前提は [studio-runtime.md](references/studio-runtime.md) を参照してください。AI Studio実機テストは別環境で実施予定です。
- リージョンは[公式Treasure Console URLs](https://docs.treasure.ai/apis/endpoints/endpoints#treasure-console-urls)に従い `us01` / `eu01` / `ap02` / `ap01`（日本の公式別名 `co.jp`）。標準/v5 Console URLとAPIホストの対応は `assets/regions.json` に収録しています。非公式の `jp01` は使用しません。
- スクリプトは Python 3 の標準ライブラリだけで動きます（追加のインストールは不要）。
- APIで既存の読み取りや作成を行う場合は、管理者（Owner / Administrator）の APIキーを `TD_API_KEY` として安全な実行環境に設定します。会話やファイルには書かないでください。保存済みinventory JSONの整理や設計・Excel出力にはキーは不要です。

## 動作確認（通信なし）

```bash
python3 -I -B -m unittest discover -s tests -t tests
python3 -I -B scripts/export_workbook.py --plan examples/sample-plan.json --output /tmp/pbp-sample.xlsx
```

`examples/sample-plan.json` は架空の見本です。実アカウントでそのまま実行しないでください。

## 既存ポリシーの状況をまとめる

```bash
# 対象アカウントを確定し、安全な実行環境に資格情報が設定済みの場合のみ（GETのみ）
python3 -I -B "$SKILL_DIR/scripts/inventory_fetch.py" --region ap01 \
  --account-id "<対象アカウントID>" --output "$CASE/inventory-v1.json"
# 保存済みJSONからオフラインでレポートを生成（出力ディレクトリは新規）
python3 -I -B "$SKILL_DIR/scripts/inventory_report.py" \
  --snapshot "$CASE/inventory-v1.json" --output-dir "$CASE/inventory-report-v1"
```

架空の入力は `examples/sample-inventory.json`。出力は日本語のsummary.md / summary.json、8タブのinventory.xlsx、Sheets用RAWデータです。広い権限・出力設定・割当0人・複数割当・同じ明示定義などを**確認ポイント**として整理します。未取得は不明として残し、未知の値は手動確認とします。割当0人から未使用、同じ定義から削除・統合可能、ポリシー単体から利用者の実効権限を断定しません。

詳細は [inventory.md](references/inventory.md)。既存ポリシーの更新・削除はしません。

## ディレクトリ

| パス | 内容 |
|---|---|
| `SKILL.md` | 対話の手順（入口） |
| `references/inventory.md` | 既存棚卸しの収集範囲、要約、未取得・判定限界 |
| `scripts/inventory_fetch.py` / `inventory_report.py` | GET収集とオフラインの日本語要約・8タブExcel |
| `examples/sample-inventory.json` | 架空の既存設定4件のサンプル |
| `references/interview-use-cases.md` | ユースケースA〜Kのヒアリングと受入試験 |
| `references/plan-and-export.md` | 設計JSONの仕様、Excel、Googleスプレッドシート |
| `references/api-safety.md` | API作成の範囲、承認、障害時の対応 |
| `references/database-workflow-auth.md` | Database / Workflow / Authentication の公式資料の要約と出典 |
| `references/audience-column-llm.md` | Audience Studio / 列制御 / LLM / AI Studio連携の公式資料の要約と出典 |
| `references/studio-runtime.md` | Studio / Workの配置、利用可能機能、別環境テスト |
| `references/sources.md` | 参照範囲・一般管理ルールと出典 |
| `assets/regions.json` | 公式Console URL（標準/v5）とAPIホストの対応 |
| `assets/permission-spec.json` | 検証済みのresource・operation定義 |
| `scripts/` | 設計JSONの検証、Excel出力、API（preview / preflight / apply） |
| `examples/` | 架空の設計JSON |
| `tests/` | オフラインテスト |

## 注意

- 公式資料に書かれていない動作（全カテゴリ共通の競合解決、既定値、一部のUI表示とAPIの対応など）は「未確認」として扱い、推測で埋めません。詳細は `references/` の未確認一覧を参照してください。
- 個人情報の「PII」指定は、画面での値の表示を隠す設定です。配信・出力を止めるものではありません。ハッシュは匿名化ではありません。
- 作成後の実効権限は、実際のユーザーでの受入テストで確認してください。
