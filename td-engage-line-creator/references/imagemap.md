# イメージマップ（LINEネイティブ）

Engageの`imagemap`は、画像を1040px幅の座標系に載せ、矩形の領域ごとにリンクを割り当てるネイティブ型。このSkillのイメージマップは、これを生成する。Flexで画像とボタンを並べた代替とは別物。

## 手順

1. **画像を検査**（ローカル・読み取りのみ）
   ```bash
   python3 -I "$SKILL_DIR/scripts/check_image.py" "<画像の絶対パス>" --purpose imagemap --copy-to "$CASE_DIR/assets"
   ```
   - JPEG / PNG 以外、幅1040px未満、10MB超は停止する。
   - 出力の`imagemap_base_height`が、design.jsonの`baseHeight`になる。

2. **アップロードの承認を得る**。次を提示して止める。
   - 画像名、形式、寸法、サイズ、SHA-256
   - 送り先: `tdx engage line-imagemap-image`のアセット領域。DAMではない。
   - 既存の画像・アセットは変更・削除しない（このコマンドに上書きの指定はない）
   - 公開範囲（人物、未公開情報、利用権）を確認したか
   - 「アップロードは配信ではない。メッセージは送信されない」

3. **1枚だけアップロード**（承認後）
   ```bash
   tdx engage line-imagemap-image upload "$CASE_DIR/assets/<確認した名前>"
   ```
   出力の`baseUrl: https://profile.line-scdn.net/…`を記録する。出力されたリサイズ済みURL（240／300／460／700／1040px）は使わない。YAMLには`baseUrl`だけを使う。失敗した場合は自動で再実行せず、出力を利用者へ見せる。

   登録済み素材の候補は、この手順で成功したものだけが記録される（LINEの素材一覧を取得するtdxコマンドはないため）。成功後、次を実行する。

   ```bash
   node "$LE" imagemap-register --base "$CASE_DIR" --file "$CASE_DIR/source/imagemap-<名前>.json"
   ```

   JSONには`baseUrl`（必須）、`name`、`sourceWidth`・`sourceHeight`（手順1の元画像の寸法）、`uploadedAt`を入れる。登録先は担当者フォルダの`imagemap-assets.json`で、同じ`baseUrl`は上書きせず先頭へ移す。エディタの「登録済みの素材」に新しい順で並ぶ。

4. **design.jsonに記録し、editorで同期**
   - `messages[i].imagemap.baseUrl`に記録する。エディタでは候補の選択、または入力で指定してもよい。
   - `baseHeight`は手順1の`imagemap_base_height`と合わせる。候補を選んだ場合は、登録した寸法から自動で決まる。
   - `node "$LE" editor --base "$CASE_DIR" --draft "<slug>"`で取り込む。

5. **領域を設定**
   - 座標は1040の座標系。`x`・`y`・`width`・`height`は整数。
   - `x ≥ 0`、`y ≥ 0`、`width ≥ 1`、`height ≥ 1`、`x + width ≤ 1040`、`y + height ≤ baseHeight`。
   - 領域は20個まで。重なりは可能で、先の領域が優先される。
   - 各領域は、リンク先（`linkUri`、https）とラベル（任意）を持つ。
   - アクションはuriのみ。`message`と`clipboard`は未対応なので選ばせない。

6. **plan・承認・export**は通常どおり（[SKILL.md](../SKILL.md) 6）。

## 注意

- `baseUrl`は、`upload`の出力値だけを使う。自分で組み立てた URL は使わない。
- 画像を差し替える場合は、新しいアップロードになる。既存のアセットは削除しない。既存のキャンペーンへの影響は、登録の際に同名確認と差分で確認する。
- 領域の位置は、画像の見た目の位置と一致させる。エディタのプレビューは1040座標系の近似表示。
- Imagemapの動画、`message`アクション、`clipboard`アクションは、この Skill では扱わない。
- `alt_text`は必須。通知や非対応端末で表示される。

## 出力

`line-edit/<slug>/exports/<planId>/campaign.yaml` の `messages` に次の形で入る。

```yaml
- type: imagemap
  base_url: "https://profile.line-scdn.net/…"
  alt_text: "…"
  base_size:
    width: 1040
    height: 1040
  actions:
    - type: uri
      link_uri: "https://…"
      label: "…"
      area:
        x: 0
        y: 0
        width: 520
        height: 520
```

（上は形の例。実際の値は`campaign.yaml`を参照する）
