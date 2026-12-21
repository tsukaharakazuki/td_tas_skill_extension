# 設計データとエディタ

正規データは案件の`line-edit/<slug>/design.json`。HTMLはその時点の写し。チャットでJSONを直接更新したら`editor`で取り込み、HTMLを作り直す。古い画面は閉じて、新しい画面を開く。

## メッセージの形

```json
{
  "schemaVersion": 1,
  "kind": "message",
  "name": "新商品のご案内",
  "campaignName": "新商品のご案内",
  "lineSenderAccountId": "<tdx engage line-sender-account list で確認したUUID>",
  "altText": "新商品の詳細をご覧ください",
  "messages": [
    {
      "preset": "text",
      "altText": "",
      "cards": [{ "title": "", "body": "{{ profile.first_name }}様、新商品が入荷しました。", "buttonLabel": "", "linkUrl": "" }],
      "flexOverride": null
    },
    {
      "preset": "imagemap",
      "altText": "新商品の一覧",
      "cards": [{ "title": "", "body": "" }],
      "flexOverride": null,
      "imagemap": {
        "baseUrl": "<line-imagemap-image upload の baseUrl>",
        "baseHeight": 1040,
        "areas": [
          { "x": 0, "y": 0, "width": 520, "height": 520, "label": "A", "linkUri": "https://example.com/a" }
        ]
      }
    }
  ]
}
```

上の例のURL・UUIDは未設定の仮値。登録用の完成例ではない。`newMessage(preset)`が既定の形を作る。

## プリセット（経路）

| preset | 表示名 | Engageの型 | 使う項目 |
|---|---|---|---|
| `text` | テキスト | `textV2`（ネイティブ） | `cards[0].body`が本文 |
| `imagemap` | イメージマップ | `imagemap`（ネイティブ） | `imagemap.baseUrl`・`baseHeight`・`areas`、`altText` |
| `image`, `video`, `audio`, `sticker`, `location`, `coupon`, `buttons`, `confirm`, `carousel`, `outfit_carousel`, `image_button_carousel`, `image_carousel`, `flex` | 各名称（Flex代替） | `flex` | `cards`。`flex`は`flexOverride`も可 |

画像カルーセル（`image_carousel`）は、LINEの基本カルーセルの形（[carousel](https://developers.line.biz/ja/reference/messaging-api/#carousel)）で出力する。各カードは画像だけの`bubble`で、`hero.action`にリンク先を持つ。画像をタップするとリンク先に移動する。見出し・本文・ボタンは使わず、画像URLと`linkUrl`（https・必須）を入れる。1〜12枚、同じサイズ（mega）。

商品カルーセル（`carousel`）とコーディネートカルーセル（`outfit_carousel`）は、次のように出力を分ける。

| 項目 | 商品カルーセル（`carousel`） | コーディネートカルーセル（`outfit_carousel`） |
|---|---|---|
| 構成 | 画像＋ブランド＋商品名＋説明＋ボタン（CTA） | 画像＋紹介文のみ |
| 画像 | 画像URL（必須）。タップの動作は付けない | 画像URL（必須）。画像をタップするとリンク先に移動 |
| 欄 | ブランド（任意）、商品名（必須）、説明（任意）、ボタン名（必須）、ボタンのリンク先（https・必須） | 紹介文（必須）、画像をタップした時のリンク先（https・必須） |
| ボタン | 1つのURLボタン（CTA） | なし |
| 使わない欄 | — | 商品名、ブランド、ボタン名 |

どちらも1〜12枚、同じサイズ（mega）。Flex代替として`flex`経路に出し、`flexMessages`と`engage.campaign`の対応は従来どおり。

- `text_v2`は廃止。テキストは`text`を使う。
- 旧版のFlex代替の「イメージマップ風」は廃止。イメージマップは常にネイティブの`imagemap`。

## キャンペーン全体

- `campaignName`: Engage上のキャンペーン名。同名で既存があると`campaign push`が更新する。登録前に同名確認を行う。
- `lineSenderAccountId`: `tdx engage line-sender-account list`で確認したUUID。
- メッセージは1〜5件。

## テキスト（ネイティブ）

- `cards[0].body`が`textV2`の`text`になる。
- Liquid: `{{ profile.<列名> }}`、`{{ profile.<列名> | default: "…" }}`、`{% if … %}`〜`{% endif %}`が使える。
- 展開後5,000文字を超えると、配信時に拒否される。ローカルでは確定できないため、長文は警告する。
- 差し込みで参照した列は、`engage.liquidColumns`に出る。出力マッピングへ含める。

## イメージマップ（ネイティブ）

- `imagemap.baseUrl`: `tdx engage line-imagemap-image upload`が返した値。未設定はエラー。
- `imagemap.baseHeight`: 整数。画像の縦横比から求める（幅1040固定）。`check_image.py --purpose imagemap`の`imagemap_base_height`を使う。
- `imagemap.areas`: 1〜20件。各領域は整数の`x`・`y`・`width`・`height`（1040の座標系）と、`linkUri`（https）と`label`（任意）を持つ。
- 領域の範囲は画像の中に収める。`x+width ≤ 1040`、`y+height ≤ baseHeight`。
- アクションはuriのみ。
- 詳細は [イメージマップ](imagemap.md)。

## Flex代替

- `cards`の形、`flexOverride`、ボタン（`cards[].actions`のURI）、動画（`videoMode`: `link`か`hero`）、色、gravityは従来どおり。
- `flexOverride`には、bubbleまたはcarouselそのものを入れる。全体の`{type:"flex"}`は入れない。`type:flex`と`altText`はコンパイラが付ける。
- overrideがある間、フォームのカード項目を変えても出力に使われない。
- `flex`経路は、このtdx（2026.10.5）では`campaign validate`が拒否する。詳細は [承認と登録](handoff.md)。

## 出力のまとめ（コンパイラの結果）

- `engage.campaign`: YAMLの元になる構造。
- `engage.liquidColumns`: 差し込みで使う列。
- `routes`: メッセージごとの経路（`native-textv2`／`native-imagemap`／`flex`）。
- `flexMessages`: Flex経路のメッセージだけの`{index, type:"flex", altText, contents}`。手動貼り付け用。
- `richMenus`・`aliases`・`connector`: リッチメニュー用。

## 高度なFlex JSONの再利用

1. 提供されたJSONは、案件の`source/`に別名で保存する。`type:flex`なら`altText`と`contents`を取り出す。
2. `newMessage('flex')`で新しい下書きを作り、`flexOverride`に`contents`を入れる。URLや文言を勝手に省略しない。
3. 既存のネイティブ型（textV2・imagemap以外）を、同等のネイティブ型へ変換したとは説明しない。Flex代替であることを伝える。

## リッチメニューの形

```json
{
  "schemaVersion": 1,
  "kind": "richmenu",
  "name": "サービスメニュー",
  "richMenu": {
    "width": 2500,
    "height": 1686,
    "chatBarText": "メニュー",
    "layout": "grid-tabs",
    "rows": 2,
    "columns": 3,
    "tabHeight": 240,
    "tabs": [{
      "name": "メニューA",
      "alias": "menu-a",
      "imageUrl": "",
      "actions": [
        {"type": "uri", "label": "サービス", "uri": ""},
        {"type": "uri", "label": "サービス2", "uri": ""},
        {"type": "uri", "label": "サービス3", "uri": ""},
        {"type": "uri", "label": "サービス4", "uri": ""},
        {"type": "uri", "label": "サービス5", "uri": ""},
        {"type": "uri", "label": "サービス6", "uri": ""}
      ]
    }]
  }
}
```

タブを追加するときは、各タブの`actions`数を`rows × columns`に合わせる。グリッドを小さくすると末尾の設定は削除されるので、先に下書き保存する。

線の位置と隙間（任意。未設定は等分・隙間0）:

- `colWidths`: 整数の配列。長さは`columns`、合計は`width`。
- `rowHeights`: 整数の配列。長さは`rows`、合計は`height − tabHeight`（グリッド＋タブのとき。通常は`height`）。
- `tabWidths`: 整数の配列。長さはタブ数、合計は`width`（グリッド＋タブのときだけ使う）。
- `gap`: 0〜60の整数。領域どうしの境界に、両側それぞれ`gap/2`（切り捨て）の余白を入れる。外枠は入れない。

線をドラッグすると、その線の両隣の2つの値だけが変わる（合計は変わらない）。各領域は40px以上。

## コピー保存の封筒

```json
{
  "format": "td-engage-line-draft",
  "version": 1,
  "editorId": "L-xxxxxxxx",
  "baseSha": "エディタに埋め込まれたハッシュ",
  "revision": 0,
  "intent": "save",
  "design": {}
}
```

`editorId`・`baseSha`・`revision`はツールに任せ、人が書き換えない。古い画面の内容は拒否される。`intent: plan`でも、登録・配信の承認ではない。

## プレビュー

自己完結のHTML。外部ライブラリとCDNは使わない。外部URLは画像の表示にだけ使う。リンクやPostbackは実行しない。プレビューはブラウザのDOMでの近似。LINEアプリ、フォント、gravity、Liquidの展開を正確には再現しない。
