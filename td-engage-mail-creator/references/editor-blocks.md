> **下書きの場所（統合後）**: `mail-edit/<下書き名>/` は `--base` に渡した案件フォルダの下にある（[エディタ](editor.md)）。

# ブロック型の設計データ（design.json）

ブロック型の下書きでは `mail-edit/<下書き名>/design.json` が本文の正本。AI が本文を直すときはこのファイルを直し、`node "$ME" editor --draft "<下書き名>"` を実行する（HTML とテキスト版が作り直され、エディタも作り直される）。

## 全体の形

```json
{
  "version": 1,
  "settings": { "bg": "#f4f5f7", "contentBg": "#ffffff", "text": "#1d2430", "accent": "#1a5cd6", "font": "gothic", "plaintext": null },
  "blocks": [
    { "id": "b1", "type": "header", "text": "BRAND", "logoUrl": "", "logoAlt": "", "logoWidth": 160, "href": "", "align": "center", "bg": "", "color": "" },
    { "id": "b2", "type": "heading", "text": "見出し", "level": "1", "align": "left", "color": "" }
  ]
}
```

- `version` は 1 のまま。`blocks` は上から順にメールに並ぶ。
- `id` はブロックごとに重複しない文字列（`b1`, `b2` …）。足すときは使われていない番号にする。
- 色は `#rrggbb` 形式。空文字なら全体の設定（`text` / `accent` など）の色になる。
- `settings.font` は `gothic`（ゴシック）か `mincho`（明朝）。
- `settings.plaintext` が `null` ならテキスト版は本文から自動で作る。文字列を入れると、テキスト版はその文字列になる（自動では更新されなくなる）。

## ブロックの種類と項目

| type | 名前 | 項目 |
|---|---|---|
| `header` | ヘッダー | `text`（ブランド名。ロゴが無いとき）, `logoUrl`, `logoAlt`, `logoWidth`（px）, `href`, `align`, `bg`, `color` |
| `heading` | 見出し | `text`, `level`（`"1"` 大 / `"2"` 中）, `align`, `color` |
| `text` | 文章 | `text`, `align`, `color` |
| `image` | 画像 | `src`（https:// 必須）, `alt`, `href`, `width`（%）, `bleed`（true で余白なしの横いっぱい。幅 100% のとき）, `align` |
| `button` | ボタン | `label`, `href`（必須）, `align`, `bg`, `color`, `radius`（px） |
| `divider` | 区切り線 | `color`, `thickness`（px） |
| `spacer` | 余白 | `height`（px） |
| `products` | 商品 | `columns`（`"2"` / `"3"`）, `items`: `[{ "image", "title", "price", "href", "label" }]`（9 個まで） |
| `coupon` | クーポン | `title`, `code`, `note`, `borderColor`, `bg` |
| `footer` | フッター | `text`, `unsubscribeText`, `unsubscribeLabel`, `unsubscribeUrl`（必須）, `company`, `align`, `bg`, `color` |
| `html` | HTML | `html`（表の 1 行の中身。インライン style で書く）, `padded`（true で左右の余白） |

`align` は `left` / `center` / `right`。

## 文章の書き方（`text` ブロック、見出し、フッターの本文など）

- 空行で段落を分ける。改行はそのまま改行になる。
- `**太字**` で太字、`[文言](https://...)` でリンク。
- `<` `>` `&` などはそのまま文字として表示される（HTML は書けない。HTML が要るときは `html` ブロック）。
- 差し込み（`{{ profile.name }}` や `{% if ... %}`）はそのまま残る（差し込みの中の `**` や改行は記法として扱わない）。URL の項目にも使える（`{{ url }}` で始まる値）。
- 1 つの差し込みの中で `'` と `"` の両方を使わない（属性に入れられないのでチェックで止まる）。

## URL として使えるもの

`https://` / `http://` / `mailto:` / `tel:` / `#` で始まる値。差し込み（`{{` / `{%`）で始まる値は、差し込みを除いた残りが空か、上の形か `/` `?` `&` で始まるときだけ使える（例: `{{ url }}`、`{{ base }}/sale?id={{ id }}`）。残りに `javascript:` などが含まれる値や、それ以外の形は使われず、チェックで「URL の形が違います」になる。ボタンのリンク先・配信停止の URL・商品のリンク先が `https://` だけ（未入力）のときも、plan で止まる。

## 作られる HTML

表組みとインライン style だけで作る（Engage が保存時に消す `<style>`・コメント・`data-*` は使わない）。幅 600px、スマホでは横幅に合わせて縮む。HTML は design.json から毎回作り直すので、`work/` の `.html` は直さない。
