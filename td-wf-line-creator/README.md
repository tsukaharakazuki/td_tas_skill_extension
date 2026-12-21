# td-wf-line-creator

**Engage Studioを使わずに、Treasure AI StudioのチャットとエディタでLINEメッセージ・リッチメニューを作り、Treasure Workflowで送るSkill。**

[td-engage-line-creator](../td-engage-line-creator/) のエディタ（iframeでのコピー保存、近似プレビュー、リッチメニューのグリッド＋タブ）を引き継ぎ、送信先をTreasure Workflow（PythonからLINE Messaging APIを直接呼ぶ）に置き換えています。

## できること

- LINEの**全てのメッセージ型**をネイティブで作成: テキスト、テキスト（LINE絵文字）、スタンプ、画像、動画、音声、位置情報、クーポン、イメージマップ、テンプレート（ボタン・確認・カルーセル・画像カルーセル）、Flex。クイックリプライ、送信者の表示も設定できる。
- Audience Studioの`customers`（またはLINE UIDの列があるテーブル）の列を、`{{ profile.<列> }}`で差し込み。
- 初期設定のヒアリング（DAMの有無、WFのメインDB、プロファイルの取得元、リッチメニューの紐付け方式、シークレット名）から、WFプロジェクト`td-wf-line-creator`を生成。クリエイティブごとに入れ子のWF（`creatives/<id>/`）とテスト／本番のランチャー。
- 送信ログ`store_messaging_api`（効果検証用）をメインDBに保存。
- UTMの付与、LINE UIDの**ハッシュ**をクリックKEYにしたWebログとの突合（LINE UID ↔ Cookie ↔ 会員ID）。
- Audience Studioのセグメントは名前で指定して`tdx sg sql`のSQLを使う。無い場合は聞き取りからSQLを作る。
- テスト送信: 指定したLINE UID（20件まで）だけに、dry-run → 承認 → 実行。リッチメニューもテスト紐付け・解除ができる。

## 安全装置

| 段階 | 仕組み |
|---|---|
| テスト | 送信先が全員`test_recipients.json`にあり20件以下でないと、送信前に停止 |
| 本番 | `enable-prod`で承認した上限件数を記録しないと送れない。上限を超えたら停止 |
| 送信前 | LINEの検証API（validate）で内容を確認し、失敗なら1通も送らない |
| 二重送信 | 本番は同じ`send_key`で成功済みのUIDを除外。リトライキーで再試行時の重複を防ぐ |
| シークレット | 名前だけを案内し、値は担当者がTDコンソールで登録 |
| 実行 | `tdx wf push` / `run` は毎回dry-run → 説明 → 明示の承認 |

## 使い始める

[SETUP.md](SETUP.md)に従って作業フォルダの`.claude/skills/td-wf-line-creator/`へ配置します。Node.js 20以降、Python 3.9以降。WFの実行環境は`treasuredata/customscript-python:3.12.11-td4`（TDのcurrent stable。pytd・pandas同梱）。

チャットの例:

> LINEで春の新商品を送るWFを作りたいです。担当者は○○、案件は春の新商品です。Audience Studioの「LINE会員/春キャンペーン」に送ります。

> このクリエイティブを、テスト用のLINE UIDにテスト送信してください。

> エディタID L-xxxxxxxx の続きを開いてください。

## ファイル

| ファイル／フォルダ | 用途 |
|---|---|
| SKILL.md | 進行・境界・承認の手順 |
| scripts/lw.mjs | new / editor / import / find / plan / export / check（オフライン） |
| scripts/model.mjs | LINE Messaging APIのメッセージ・リッチメニュー定義へのコンパイルと検査 |
| scripts/wf_project.py | WFプロジェクトの生成: init / secrets / segment-sql / add-creative / enable-prod / disable-prod / check |
| wf-template/ | WFの雛形（Python送信、DDL、ランチャー、リッチメニュー） |
| assets/ | 自己完結のエディタ |
| scripts/new_case.py, check_image.py, setup_workspace.py | 案件フォルダ、画像検査、配置の検証 |
| references/ | 初期設定、Workflow、セグメントと変数、計測、テスト送信、メッセージ型、設計データ、イメージマップ、リッチメニュー、画像、チーム運用 |
| tests/ | オフラインテスト、合成データのデモ |

## 検証

```bash
node scripts/lw.mjs check
node --test tests/core.test.mjs tests/editor.test.mjs     # CHROME_BIN を指定すると実ブラウザのテストも実行
python3 -I tests/test_tools.py
python3 -I tests/test_wf.py
```

確認状況と未確認の項目は [VALIDATION.md](VALIDATION.md)。

## 出典

- [LINE Messaging API: メッセージタイプ](https://developers.line.biz/ja/docs/messaging-api/message-types/)、[APIリファレンス](https://developers.line.biz/ja/reference/messaging-api/)（[OpenAPI](https://github.com/line/line-openapi)）
- [TD: LINE Messaging Export Integration](https://docs.treasure.ai/int/line-messaging-export-integration)
- [TD: Engage Studioのリッチメニュー切り替え](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-rich-menu-switching)
- [tdx: workflow / segment コマンド](https://tdx.treasuredata.com/)

作成支援: **Treasure Work**。第三者のコード・ブランド・画像の利用条件は [NOTICE.md](NOTICE.md)。
