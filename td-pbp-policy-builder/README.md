# td-pbp-policy-builder

Treasure DataのPBP（Policies and Permissions）を、非エンジニアのマーケターでも**業務の言葉**で決められるように、対話で設計するSkillです。

1. ユースケース別にヒアリングし、利用者タイプごとの権限を決める
2. 設計を1つのJSONに保存し、検証する
3. Excel（11タブ）またはGoogleスプレッドシートに出力して、関係者で確認する
4. 顧客が希望し、明示承認された場合のみ、**新規・未割当**のポリシーをPermission Policy APIで作成する

設計の段階ではTDの権限を変更しません。既存ポリシーの変更・削除、利用者への割当、ワークフローや配信の実行は行いません。

## 導入

- `SKILL.md` を入口にしてください。Treasure Workでは `~/.treasure-work/.claude/skills/td-pbp-policy-builder/` に配置して使います。
- スクリプトは Python 3 の標準ライブラリだけで動きます（追加のインストールは不要）。
- API作成を行う場合のみ、管理者（Owner / Administrator）の APIキーを `TD_API_KEY` として安全な実行環境に設定します。会話やファイルには書かないでください。

## 動作確認（通信なし）

```bash
python3 -I -B -m unittest discover -s tests -t tests
python3 -I -B scripts/export_workbook.py --plan examples/sample-plan.json --output /tmp/pbp-sample.xlsx
```

`examples/sample-plan.json` は架空の見本です。実アカウントでそのまま実行しないでください。

## ディレクトリ

| パス | 内容 |
|---|---|
| `SKILL.md` | 対話の手順（入口） |
| `references/interview-use-cases.md` | ユースケースA〜Kのヒアリングと受入試験 |
| `references/plan-and-export.md` | 設計JSONの仕様、Excel、Googleスプレッドシート |
| `references/api-safety.md` | API作成の範囲、承認、障害時の対応 |
| `references/database-workflow-auth.md` | Database / Workflow / Authentication の公式資料の要約と出典 |
| `references/audience-column-llm.md` | Audience Studio / 列制御 / LLM / AI Studio連携の公式資料の要約と出典 |
| `assets/permission-spec.json` | 検証済みのresource・operation定義 |
| `scripts/` | 設計JSONの検証、Excel出力、API（preview / preflight / apply） |
| `examples/` | 架空の設計JSON |
| `tests/` | オフラインテスト |

## 注意

- 公式資料に書かれていない動作（全カテゴリ共通の競合解決、既定値、一部のUI表示とAPIの対応など）は「未確認」として扱い、推測で埋めません。詳細は `references/` の未確認一覧を参照してください。
- 個人情報の「PII」指定は、画面での値の表示を隠す設定です。配信・出力を止めるものではありません。ハッシュは匿名化ではありません。
- 作成後の実効権限は、実際のユーザーでの受入テストで確認してください。
