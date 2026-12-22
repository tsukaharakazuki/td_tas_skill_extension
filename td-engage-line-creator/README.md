# td-engage-line-creator

**Treasure AI Studioのチャットとエディタで、LINEキャンペーンを作り、承認後にEngageへ下書き登録するSkill。**

メール版 [td-engage-mail-creator](../td-engage-mail-creator/) のチーム運用・担当者／案件フォルダ・個人パッチ・iframeでのコピー保存を引き継ぎ、LINE向けに独立実装しています。

## 出力の経路

| メニュー | Engageでの型 | 登録 |
|---|---|---|
| テキスト | ネイティブ `textV2`（Liquid可、展開後5,000文字まで） | `tdx engage campaign push` |
| イメージマップ | ネイティブ `imagemap`（画像のアップロードが必要） | `tdx engage campaign push` |
| 画像・動画・音声・スタンプ風・位置情報・クーポン風・ボタン・確認・カルーセル・自由Flex | `flex`（代替） | tdx 2026.10.5 は受け付けない。CLI対応後に登録。それまではEngage画面で手動貼付 |

Flex代替は、ネイティブの画像・動画・音声・スタンプ・位置情報・テンプレートと**同じ動作にはなりません**。詳細は [メッセージ対応表](references/message-types.md)。

## できること

- メッセージを追加・並べ替え・複製し、近似プレビューで編集。
- テキストとイメージマップは、タップ領域（1040座標）をプレビュー上で確認しながら設定。
- 「下書き保存」→ コピーをチャットへ貼付 → 保存 → エディタIDで再開。iframeの直接送信やダウンロードには依存しない。
- 計画（plan）→承認→ローカル出力（export）。古い画面や古い計画は拒否。
- 出力後、`tdx engage campaign validate`、同名確認、dry-run、承認、`push --yes`の順で**下書き登録**。配信・起動はしない。
- イメージマップ画像は承認後に1枚だけ `tdx engage line-imagemap-image upload` でアップロードし、返された`baseUrl`を使う。
- リッチメニューの**グリッド／グリッド＋タブ**、領域ごとの動作、タブ切り替えの設計。

## 使い始める

[SETUP.md](SETUP.md)に従って、作業フォルダ内の`.claude/skills/td-engage-line-creator/`へ配置します。Node.js 20以降・Python 3.9以降。追加ライブラリは不要。tdxはEngage登録時にのみ使う。

チャットの例:

> 新商品のテキストとイメージマップのキャンペーンを作りたいです。担当者は○○、案件は冬の新商品案内です。

> このキャンペーンを Engage に下書きとして登録してください。まず検証と同名確認をして、登録内容の表を出してください。

> エディタID L-xxxxxxxxの続きを開いてください。

## 注意

- **起動・配信・テスト送信は行いません。** 起動はEngage画面で行うか、別途承認された工程で行います。
- `campaign push`は同名のキャンペーンを**更新**します。同名の既存がある場合は停止します。
- 既存キャンペーンの`update` / `launch` / `pause` / `resume` / `delete`は、このSkillでは実行しません。
- リッチメニューの本番紐付けは、LINE Messagingコネクタで管理者が別途承認して行います。

## ファイル

| ファイル／フォルダ | 用途 |
|---|---|
| SKILL.md | チャットの進行・境界・承認・登録手順 |
| scripts/le.mjs | new / editor / import / find / plan / export / check / imagemap-register |
| scripts/model.mjs | 経路判定、textV2・imagemap・Flexのコンパイル、ローカル検査 |
| scripts/richmenu_activation.mjs | リッチメニューの紐付けを、セグメントのコピーに準備する（送信・pushはしない） |
| assets/editor.html, editor.js | ネットワーク書き込みを持たない自己完結エディタ |
| scripts/new_case.py | 担当者・案件フォルダの準備 |
| scripts/check_image.py | 画像の検査（`--purpose message` / `richmenu` / `imagemap`） |
| scripts/setup_workspace.py | 配置の検証、承認後のCLAUDE管理ブロック追記 |
| references/ | 設計、メッセージ対応表、イメージマップ、承認と登録、リッチメニュー、画像、チーム運用 |
| tests/ | オフラインテスト、合成データの画面デモ |
| setup/manifest.txt | 配布・配置するファイルの一覧 |

## 検証

```bash
node scripts/le.mjs check
node --test tests/*.test.mjs
python3 -I tests/test_tools.py
tdx engage campaign validate <exports/<planId>/campaign.yaml>   # ローカル検証のみ
```

現状と未検証の項目は [VALIDATION.md](VALIDATION.md) に記載しています。配布物に実データ・認証・受信者一覧は含めません。

## 出典

- [Engage Studio: LINEメッセージ型](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-oa-message-types)
- [tdx: Engageコマンド（LINEイメージマップ・キャンペーンYAML）](https://tdx.treasure.ai/commands/engage.html)
- [LINE Messaging API: メッセージ型](https://developers.line.biz/ja/docs/messaging-api/message-types/)
- [LINE Messaging API: Flex](https://developers.line.biz/ja/reference/messaging-api/#flex-message)
- [Engage Studio: リッチメニュー切り替え](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-rich-menu-switching)
- [参考エディタ](https://main.d3ixtqjb55eje7.amplifyapp.com/campaigns/new?type=flex)

作成支援: **Treasure Work**。第三者のコード・ブランド・画像の利用条件は [NOTICE.md](NOTICE.md) を参照してください。
