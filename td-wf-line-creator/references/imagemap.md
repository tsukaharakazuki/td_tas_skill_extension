# イメージマップ（imagemap）

画像を幅1040の座標系に載せ、矩形の領域ごとにアクションを割り当てるLINEのネイティブ型。

## 画像の配信元（重要）

LINEはイメージマップの画像を、`baseUrl`の後ろに幅を付けたURLで取得する。

```text
{baseUrl}/1040   {baseUrl}/700   {baseUrl}/460   {baseUrl}/300   {baseUrl}/240
```

- それぞれのURLで、その幅のJPEG/PNG（1MB以下）を返す配信元が必要。**普通の画像ファイルのURL（`.../banner.png`）では表示されない**（エディタが警告する）。
- 用意の方法の例: CDNで`banner/1040`などの拡張子なしのファイルを置く／パスの末尾をリサイズの指定に変換するCDNの機能を使う。社内のWeb担当に確認する。
- DAMを使う場合も、上の形のURLで取得できるかをテスト送信で必ず確かめる。
- `previewImageUrl`（エディタの「プレビュー用画像URL」）は、エディタでの表示用。未指定なら`{baseUrl}/1040`を表示する。

## 手順

1. 画像を検査（ローカル）: `python3 -I "$SKILL_DIR/scripts/check_image.py" "<画像>" --purpose imagemap --copy-to "$CASE_DIR/assets"`。JPEG/PNG・幅1040px以上。出力の`imagemap_base_height`を`baseHeight`にする。
2. 配信元に置いてもらい、`baseUrl`を受け取る（担当者が行う。このSkillはアップロードしない。DAMを使う場合は [画像](dam-images.md)）。
3. エディタで`baseUrl`・`baseHeight`を入れ、プレビュー上で領域をドラッグして設定する。
4. 計画・export・WFへの組み込み・テスト送信は通常どおり。

## 領域

- 整数の`x`・`y`・`width`・`height`（1040の座標系）。`x+width ≤ 1040`、`y+height ≤ baseHeight`。1〜50個。
- アクション: `uri`（`linkUri`）・`message`（`text`）・`clipboard`（`clipboardText`）。`label`は任意（読み上げ用）。
- `uri`にはUTM・マッピングKEYが付く（[計測](tracking.md)）。

## 動画（任意）

`imagemap.video`に`videoUrl`（MP4）・`previewUrl`・`area`（省略時は全面）、再生後のリンク`linkUri`・`label`（30文字）を入れる。出力では`originalContentUrl`・`previewImageUrl`・`externalLink`になる。対応するLINEのバージョンでだけ再生される。テスト送信で確認する。

## 出力の形（messages.json）

```json
{ "type": "imagemap", "baseUrl": "https://cdn.example.co.jp/line/im/spring", "altText": "春の新商品",
  "baseSize": { "width": 1040, "height": 1040 },
  "actions": [ { "type": "uri", "linkUri": "https://shop.example.co.jp/a", "area": { "x": 0, "y": 0, "width": 520, "height": 520 } } ] }
```
