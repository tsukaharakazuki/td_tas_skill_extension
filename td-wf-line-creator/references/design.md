# 設計データ（design.json）とエディタ

正規データは`$CASE_DIR/line-edit/<slug>/design.json`。`editor.html`はその時点の写し。JSONを直接直したら`node "$LW" editor`で同期し、新しい画面を開く。

## メッセージ

```json
{
  "schemaVersion": 1,
  "kind": "message",
  "name": "春の新商品",
  "creativeId": "spring_sale",
  "dam": false,
  "altText": "春の新商品のご案内",
  "notificationDisabled": false,
  "variables": ["first_name", "rank"],
  "tracking": {
    "utm": { "enabled": true, "source": "line", "medium": "message", "campaign": "spring_2026", "content": "", "term": "" },
    "mapping": { "enabled": false, "param": "trk_id" },
    "domains": ["shop.example.co.jp"],
    "openExternalBrowser": false
  },
  "messages": [
    { "preset": "text", "altText": "", "cards": [{ "body": "{{ profile.first_name | default: \"お客様\" }}さん、春の新商品が入荷しました。" }],
      "flexOverride": null, "quickReply": [], "sender": null },
    { "preset": "buttons", "altText": "新商品を見る", "cards": [{ "imageUrl": "https://cdn.example.co.jp/line/spring.jpg", "title": "春の新商品", "body": "期間限定のセットです",
      "actions": [{ "type": "uri", "label": "詳しく見る", "uri": "https://shop.example.co.jp/spring" }] }],
      "quickReply": [{ "type": "message", "label": "あとで", "text": "あとで" }], "sender": { "name": "ショップ", "iconUrl": "" } }
  ]
}
```

URLは形の例。`newMessage(preset)`が各型の既定の形を作る（実際のカードには全項目があり、使わない項目は空）。

| 項目 | 内容 |
|---|---|
| `creativeId` | 小文字英字始まり、英数と`_`、2〜40文字。WFの`creatives/<id>/`、ランチャー名、ログの`creative_id` |
| `dam` | `lw-settings.json`の`dam_enabled`に合わせる。エディタの画像欄の案内が変わる |
| `altText` | 通知・トークリストに出る文。メッセージ側の`altText`が空ならこれを使う |
| `variables` | 差し込みに使える列（エディタの「変数」パレットに出る）。手順で確認した列だけを入れる |
| `tracking` | [計測](tracking.md) |
| `messages` | 1〜5件。preset別の項目は [メッセージ型](message-types.md) |
| `quickReply` / `sender` | メッセージごと。クイックリプライは最後のメッセージだけ表示 |
| `flexOverride` | Flexのpresetで、bubble/carouselのJSONをそのまま使うとき。`{type:"flex"}`の外側は入れない |

### 既存のFlex JSONを使う

1. 受け取ったJSONを`$CASE_DIR/source/`に別名で保存する。`type:flex`なら`contents`を取り出す。
2. `newMessage('flex')`のメッセージを作り、`flexOverride`に入れる。URLや文言を省略しない。
3. overrideがある間、フォームのカード項目は出力に使われない。

## リッチメニュー

```json
{
  "schemaVersion": 1, "kind": "richmenu", "name": "サービスメニュー", "creativeId": "menu_main",
  "richMenu": { "width": 2500, "height": 1686, "chatBarText": "メニュー", "layout": "grid-tabs", "rows": 2, "columns": 3, "tabHeight": 240,
    "tabs": [ { "name": "お買いもの", "alias": "shopping", "imageUrl": "https://cdn.example.co.jp/line/rm-a.png",
                "actions": [ { "type": "uri", "label": "新着", "uri": "https://shop.example.co.jp/new" } ] } ] }
}
```

- 各タブの`actions`は`rows × columns`件。グリッドを小さくすると末尾が消えるので、先に下書き保存する。
- 任意: `colWidths`（合計`width`）、`rowHeights`（合計`height − tabHeight`、タブなしは`height`）、`tabWidths`（合計`width`）、`gap`（0〜60）。

## コンパイルの結果（plan に入る）

| キー | 内容 |
|---|---|
| `api.messages` | LINE Messaging APIへ送るメッセージ（変数は`{{ profile.x }}`のまま。WFが置き換える） |
| `variables`, `personalized` | 差し込み列。変数かマッピングKEYがあると`personalized: true`（1人ずつpush） |
| `tracking`, `routes` | 計測設定、メッセージごとの型 |
| `richMenus`, `aliases`, `connector` | リッチメニューの作成定義、alias、紐付けの設定 |
| `errors`, `warnings` | errorsが残るとexportできない |

## コピー保存の封筒

```json
{ "format": "td-wf-line-draft", "version": 1, "editorId": "L-xxxxxxxx", "baseSha": "…", "revision": 0, "intent": "save", "design": {} }
```

`editorId`・`baseSha`・`revision`はツールに任せ、人が書き換えない。古い画面からの内容は拒否される。`intent: plan`でも承認ではない。

## プレビュー

自己完結のHTML（外部ライブラリ・CDNなし）。外部URLは画像の表示にだけ使う。リンク・Postbackは実行しない。DOMでの近似で、LINEアプリの表示・フォント・差し込み後の文字数を正確には再現しない。
