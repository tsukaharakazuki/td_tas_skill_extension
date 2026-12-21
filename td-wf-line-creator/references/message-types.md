# メッセージ型の対応表

LINE Messaging APIの[メッセージタイプ](https://developers.line.biz/ja/docs/messaging-api/message-types/)を、全てネイティブの型で出力する（Flexの代替は使わない）。1回の送信は最大5メッセージ。プレビューは近似で、最終確認はテスト送信の実機で行う。

| preset | 型 | 主な項目（`cards[0]`など） | 上限・注意 |
|---|---|---|---|
| `text` | `text` | `body` | 5,000文字（差し込み後）。URLは自動でリンクになるがUTMは付かない（ボタンを使う） |
| `text_v2` | `textV2` | `body`、`emojis[]`（`key`・`productId`・`emojiId`） | 本文の`{key}`をLINE絵文字に置換。`{{`・`}}`は波かっこそのもの |
| `sticker` | `sticker` | `packageId`、`stickerId` | Messaging APIで送れるスタンプのみ |
| `image` | `image` | `imageUrl`、`previewUrl`（任意） | JPEG/PNG、本体10MB・プレビュー1MB、https |
| `video` | `video` | `videoUrl`、`previewUrl`、`trackingId`（任意） | MP4 200MB。trackingIdで視聴完了の統計 |
| `audio` | `audio` | `audioUrl`、`duration`（ミリ秒） | M4A/MP3 200MB |
| `location` | `location` | `title`、`address`、`latitude`、`longitude` | タイトル・住所は100文字 |
| `coupon` | `coupon` | `couponId`、`deliveryTag`（任意・30文字） | 同じLINE公式アカウントで作成済み・有効なクーポン |
| `imagemap` | `imagemap` | `imagemap.baseUrl`・`baseHeight`・`areas`・`video` | 領域1〜50。配信元の条件は [イメージマップ](imagemap.md) |
| `buttons` | `template`/`buttons` | 画像（任意）、`title`（40）、`body`、`actions` 1〜4 | 本文は画像かタイトルありで60、なしで160文字。altText 400 |
| `confirm` | `template`/`confirm` | `body`（240）、`actions` 2 | |
| `template_carousel` | `template`/`carousel` | 列 1〜10。各列 `title`・`body`・`actions` 1〜3 | 全列で同じアクション数。画像・タイトルは全列そろえる |
| `image_carousel` | `template`/`image_carousel` | 列 1〜10。各列 `imageUrl` と1アクション | ラベル12文字 |
| `flex_card` | `flex`（bubble） | 画像・見出し・本文・ボタン | altText 1,500。bubble 30KB |
| `flex_product_carousel` | `flex`（carousel） | 画像・ブランド・商品名・説明・CTAボタン | 1〜12枚、50KB |
| `flex_outfit_carousel` | `flex`（carousel） | 画像（タップでリンク）・紹介文 | 1〜12枚 |
| `flex_image_button_carousel` | `flex`（carousel） | 画像・リンクボタン | 1〜12枚 |
| `flex` | `flex` | `flexOverride`（bubble/carousel のJSON） | [Flex Message Simulator](https://developers.line.biz/flex-simulator/)のJSONを貼れる |

## アクション

`uri`（https、`line:`・`tel:`も可）、`message`（送信文300文字）、`postback`（`data`300文字・`displayText`。**Webhookの受け手が無いと何も起きない**）、`clipboard`（コピーする文字1,000）。イメージマップは`uri`・`message`・`clipboard`。

## 共通の設定（メッセージごと）

- **クイックリプライ**（`quickReply`）: 最大13個。`uri`・`message`・`postback`・`camera`・`cameraRoll`・`location`。表示されるのは**最後のメッセージ**に付けたものだけ。アイコン画像（https）は任意。
- **送信者の表示**（`sender`）: 名前20文字（「LINE」を含めない）、アイコンURL。
- **通知を鳴らさない**（`design.notificationDisabled`）。

## 差し込み

全ての文字欄・URL欄で`{{ profile.<列> | default: "…" }}`が使える（[セグメントと変数](segments-variables.md)）。altTextも可。

## このSkillで送らないもの

- Engageの機能（Liquidの制御構文、Engageのキャンペーン・Journey）。
- 返信（reply）・ナローキャスト・ブロードキャストのAPI。送信はpush（1人ずつ）とmulticast（500人ずつ）だけ。
- 「LINEで送れるか」の最終判断。受け付けはLINEの検証API（WFが送信前に実行）とテスト送信で確かめる。
