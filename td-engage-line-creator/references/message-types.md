# メッセージ対応表と制約

確認日: 2026-12-19。根拠は次の2つ。
- tdx公式ドキュメントの LINE Campaign YAML と imagemap アップロードの記述
- インストール済みの tdx 2026.10.5 で行った `campaign validate` の結果

## 経路

| 経路 | Engage YAMLの型 | 対象 | CLIでの確認 |
|---|---|---|---|
| ネイティブ（テキスト） | `textV2` | テキスト | 2026.10.5で検証成功 |
| ネイティブ（イメージマップ） | `imagemap` | イメージマップ | 2026.10.5で検証成功（YAML構造のみ。実アップロードは未実施） |
| Flex代替 | `flex` | 画像・動画・音声・スタンプ風・位置情報・クーポン風・ボタン・確認・カルーセル・自由Flex | **2026.10.5では受け付けない**。ドキュメントには記載あり。CLI更新後に再検証 |

Engageのメッセージ型は、ドキュメント上 `textV2` / `imagemap` / `flex` の3つ。LINE APIの型すべてがYAMLで使えるわけではない。

## ネイティブ（テキスト）

- 型は`textV2`。`text`にLiquidを含められる。
- 展開後5,000文字まで。展開後の長さはローカルで確定できない。リテラルが5,000文字を超えるとエラー、Liquidを含む場合は警告。
- LINEのmention・置換オブジェクト・絵文字コードは未対応。Unicode絵文字はそのまま使える。

## ネイティブ（イメージマップ）

- 型は`imagemap`。`base_url`は`tdx engage line-imagemap-image upload`が返した`baseUrl`。
- アップロードは JPEG / PNG のみ。幅1040px以上、10MB以下。
- `base_size.width`は1040固定。高さは画像の縦横比に従う。
- 領域のアクションは**uriのみ**。`message`と`clipboard`は未対応。
- 領域は1〜20個（Engageの説明）。重なりは可能で、先に並んだ領域が優先される。
- 詳細は [イメージマップ](imagemap.md)。

## Flex代替（その他のメニュー）

LINEのネイティブ型（画像・動画・音声・スタンプ・位置情報・テンプレート・クーポン）は、Engageの`textV2`／`imagemap`／`flex`には無い。これらは次の代替で作る。

| メニュー | Flexでの実装 | 再現しないもの |
|---|---|---|
| 画像 | 画像を持つbubble | ネイティブ画像メッセージの動作 |
| 動画 | 既定はサムネイルとリンク。「Flex動画」を選ぶとhero videoを生成 | ネイティブ動画メッセージ。再生可否は実機確認が必要 |
| 音声 | 説明と音声ページへのリンク | 音声プレーヤー |
| スタンプ風 | 利用権のある画像 | スタンプID・アニメーション・音 |
| 位置情報 | 住所、地図リンク | 位置情報メッセージのピン |
| クーポン風 | クーポンコードの表示 | クーポンの発行・利用・期限管理 |
| ボタン・確認 | 説明文とURLボタン（確認は2択） | テンプレートメッセージとの完全互換 |
| 商品カルーセル | Flex carousel。画像・ブランド・商品名・説明・ボタン（CTA） | テンプレートのカルーセル互換 |
| コーディネートカルーセル | Flex carousel。画像（タップでリンク）と紹介文。ボタンなし | テンプレートのカルーセル互換 |
| 画像カルーセル | Flex carousel（LINEの基本カルーセルの形）。画像だけのカード、タップでリンク | テンプレートのカルーセル互換 |
| 画像＋ボタンカルーセル | Flex carousel。画像とボタン | テンプレートのカルーセル互換 |
| 自由Flex | bubble／carouselのJSONをそのまま保持 | ブラウザプレビューの完全再現 |

Flexの上限：

| 項目 | LINEの上限 | Engageの案内 |
|---|---|---|
| altText | 1,500文字 | 400文字未満 |
| carousel | 1〜12 bubble | 10枚以下 |
| bubble JSON | 30KBまで | — |
| carousel JSON | 50KBまで | — |

400文字以上・11〜12枚は、Engageでの受付を確認するまで断言しない（警告にする）。

## 動画（Flex）

- Flexの動画は`bubble.hero`直下にのみ置ける。サイズはkilo／mega／giga。carousel内は不可。
- HTTPSのMP4（200MBまで）、JPEG／PNGのプレビュー（1MBまで）、`altContent`が必要。
- 再生の可否はクライアントのバージョンで異なる。実機で確認する。

## レイアウト（gravity）

- `gravity: top | center | bottom`は、子要素の縦方向の位置。親の主軸と同じとは限らない。
- baselineの子では無視される。余白が無ければ見た目が変わらない。
- プレビューは近似。フォント、改行、画像の比率で実際は変わる。

## 対象外

- Quick Reply（独立メッセージではなく付帯機能。Engageでの扱いは未確認）
- `richmenuswitch`（リッチメニュー専用。FlexとQuick Replyでは使わない）

## 出典

- [Engage Studio: LINE メッセージ型](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-oa-message-types)
- [Engage Studio: LINE キャンペーン（Campaign Content）](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-oa-campaigns)
- [tdx: Engage コマンド（LINE imagemap・LINE campaign YAML）](https://tdx.treasure.ai/commands/engage.html)
- [LINE Messaging API: メッセージ型](https://developers.line.biz/ja/docs/messaging-api/message-types/)
- [LINE Messaging API: Flex](https://developers.line.biz/ja/reference/messaging-api/#flex-message)
