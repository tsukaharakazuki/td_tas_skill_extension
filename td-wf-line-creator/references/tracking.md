# 計測: UTMとマッピングKEY

エディタの「計測」で設定する（`design.tracking`）。付けるのはWFのPythonで、送信の直前。

```json
"tracking": {
  "utm": { "enabled": true, "source": "line", "medium": "message", "campaign": "spring_2026", "content": "", "term": "" },
  "mapping": { "enabled": true, "param": "trk_id" },
  "domains": ["shop.example.co.jp", "*.example.co.jp"],
  "openExternalBrowser": false
}
```

## 付く場所

- メッセージ内の全てのURIアクション（ボタン、Flexのaction、テンプレート、イメージマップ、クイックリプライ）の`http`/`https`のリンク。画像・動画のURLには付けない。
- `domains`に一致するホストだけ（`*.`はサブドメインを含む）。空のときは全てのリンクに付く（警告が出る）。他社サイトへのリンクがあるなら必ず指定する。
- 元のURLに同じ名前のパラメータがあれば、元の値を残す。`#`以降はそのまま。
- `openExternalBrowser: true`で`openExternalBrowser=1`を付け、LINE内ブラウザではなく外部ブラウザで開く（Cookieをサイト側と揃えたいとき）。

## UTM

- `source`・`medium`・`campaign`は必須（`enabled`のとき）。英数と`_ - . ~`。
- `{{ profile.<列> }}`も使える（例: `content`にランク）。
- 送ったUTMは`store_messaging_api`の`utm_*`列にも残る。Webログ側は`utm_campaign`などで集計する。

## マッピングKEY（LINE UID ↔ 会員ID）

LINE UIDしか分からない人を、クリック後のWebログ（Cookie・会員ID）とつなぐためのKEY。

- KEY = `HMAC-SHA256(秘密値, line_uid)`の16進の先頭32桁。秘密値はシークレット（既定`line.mapping_salt`）。**LINE UIDそのものはURLに載せない。**
- 同じ人には同じKEY（クリエイティブをまたいでつながる）。秘密値を変えるとつながらなくなる。
- パラメータ名は既定`trk_id`（英小文字始まり。UTMの名前とは別）。
- 送信時に`line_uid_mapping`（`line_uid`, `trk_id`, `creative_id`）へ記録する。
- KEYは人ごとに違うので、1人ずつpushになる。

### Webログとの突合

`lw-settings.json`の`weblog`を設定すると、`init`が`line_id_mapping.dig`と`common/sql/mapping_build.sql`を作る。

```text
line_uid_mapping (line_uid, trk_id)
   └─ Webログ: URL_EXTRACT_PARAMETER(td_url, 'trk_id') = trk_id → cookie (td_client_id)
          └─ 同じ cookie の member_id（直近 days 日で最新）
→ line_uid_member_map (line_uid, trk_id, cookie_id, member_id, first_click_time, last_click_time, pageviews)
```

- 実行は`tdx wf run td-wf-line-creator.line_id_mapping --dry-run` → 承認 → 実行。送信はしない。
- 毎日の更新が必要なら、承認後に`schedule:`のコメントを外してpushする。
- Webログに`trk_id`が残るよう、サイトのタグがURLのクエリを記録していることを確認する（TD JS SDKの`td_url`）。
- 会員IDの列が無い場合は、Cookieまでの対応表になる。

## 注意

- KEYもLINE UIDに準じる個人に関する情報として扱う。外部の計測ツールへ転送する場合は社内の規程を確認する。
- 短縮URLや外部のリダイレクトを挟むと、パラメータが落ちることがある。テスト送信で、着地URLにパラメータが残るか確認する。
