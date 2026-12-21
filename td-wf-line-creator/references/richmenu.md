# リッチメニュー

エディタで作ったメニュー（グリッド／グリッド＋タブ）を、WFのPythonがLINEに作成し、セグメントの対象者へ紐付ける。紐付けは、TDのLINE Messagingコネクタ（既定）か、PythonからLINEの一括紐付けAPIのどちらか（`lw-settings.json`の`richmenu.link_method`）。

## 編集（エディタ）

- **グリッド**: 画像全体を行×列に分け、各マスにアクションを設定する。
- **グリッド＋タブ**: 上部のタブ帯と、その下のグリッド。タブごとに1つのリッチメニュー（画像も別）になり、タブ帯には`richmenuswitch`（alias参照）が自動で入る。各画像には全タブの見た目を描き込む。
- 線をドラッグして大きさを決める（両隣だけが変わり、全体は変わらない）。矢印キーで1px、Shiftで10px。値は`colWidths`・`rowHeights`・`tabWidths`。
- 隙間`gap`（0〜60px）は境界の両側に`gap/2`ずつ。各領域は40px以上。タブ数＋マス数で最大20領域。
- エディタの番号・点線・タブラベルは表示用で、画像には焼き込まれない。画像は別に用意する。
- アクション: `uri`・`message`・`postback`（Webhookの受け手が必要）・`clipboard`、タブ帯は`richmenuswitch`。
- `chatBarText`は14文字、aliasは小文字英数・`_`・`-`の32文字以内でチャネル内で一意。

## 画像

- JPEG/PNG・1MB以下。幅800〜2500px、高さ250px以上、横÷縦1.45以上（例: 2500×1686、2500×843）。定義の`width`・`height`と実寸を一致させる（WFが取得時に確認し、違えば停止）。
- `python3 -I "$SKILL_DIR/scripts/check_image.py" "<画像>" --purpose richmenu`でローカル検査。
- 画像は公開HTTPSのURLで指定し、WFが取得してLINEにアップロードする（DAMを使う場合は [画像](dam-images.md)）。

## WFでの処理

`rm_<id>__test`／`rm_<id>__prod`（紐付け）、`rm_<id>__test_unlink`（テストUIDの解除）。

1. 送信対象（`audience_test.sql`／`audience_prod.sql`）を作り、テスト・本番の安全確認を行う。
2. 台帳`store_richmenu_registry`に同じ内容（`design_sha`）のメニューがあり、LINEに存在すれば再利用。なければ`validate` → 作成 → 画像アップロード（`api-data.line.me`）。
3. タブがあればaliasを作成・更新する。他のクリエイティブのメニューを指すaliasは上書きせず停止する。
4. 最初のタブのメニューを対象者に紐付ける。
   - コネクタ: `td>`の`result_connection`で`line_uid`を渡す（`target: rich_menu`、`rich_menu_action: link`、`use_rich_menu_id: true`、`rich_menu_id: ${rich_menu_id}`、`rich_menu_skip_invalid_users: true`）。ログは`status='submitted'`。
   - api: `/v2/bot/richmenu/bulk/link`を500人ずつ。ログは`status='accepted'`（LINEは非同期で処理する）。
5. 解除（unlink）はテスト送信先だけが対象。本番の解除は、範囲と影響を示して別途承認を得てから、同じ方法でランチャーを用意する。

## しないこと

- デフォルトのリッチメニューの変更。
- 既存のメニュー・aliasの削除（作り直すと新しいメニューIDになり、古いものはLINEに残る。整理はLINE Official Account Managerか別の承認済み作業で）。
- 紐付けがすぐに全員の画面へ反映されると保証すること（LINE側のキャッシュがある）。

## 出典

- [LINE: リッチメニューを使う](https://developers.line.biz/ja/docs/messaging-api/using-rich-menus/)、[タブ切り替え](https://developers.line.biz/ja/docs/messaging-api/switch-rich-menus/)
- [TD: LINE Messaging Export Integration](https://docs.treasure.ai/int/line-messaging-export-integration)
- [TD: Engage Studioのリッチメニュー切り替え](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-rich-menu-switching)（コネクタの設定値の参考）
