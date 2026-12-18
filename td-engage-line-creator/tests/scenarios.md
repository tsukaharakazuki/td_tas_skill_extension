# 受け入れシナリオ

自動テストは`node --test tests/core.test.mjs`と`python3 -I tests/test_tools.py`。以下の確認は、実施した環境と結果を記録する。LINE配信、テスト送信、画像アップロード、キャンペーン登録は、検証のために自動実行しない。

## エディタと保存

1. make_demoで合成データを新しい空フォルダへ生成する。
2. `sandbox="allow-scripts"`の中で、テキストとイメージマップの編集画面を開く。
3. 下書き保存→コピー用ダイアログ。`intent=save`、editorId、baseSha、revisionが入る。ブラウザからファイル保存やAPI送信をしない。
4. Clipboard APIが拒否されても、手動選択でコピーできる。コピーだけでは「保存済み」と表示しない。
5. 貼付をsourceへ別名保存→import→editor。内容が保存され、IDが変わらない。古い画面は拒否される。
6. 320px幅でも操作が消えず、横にはみ出さない。

## テキスト（ネイティブ textV2）

- 本文が`textV2`として出力される。タイトルや画像の欄は出ない。
- `{{ profile.first_name }}`と`{% if %}`は通る。`{{TODO}}`のような不明なタグは止まる。
- 展開後5,000文字を超えそうなら警告。リテラルで超えるとエラー。
- `engage.liquidColumns`に差し込み列が出る。

## イメージマップ（ネイティブ imagemap）

- 画像の`baseUrl`が未設定の間は、exportが止まる。
- `baseHeight`は、画像の縦横比から求めた値を使う（幅1040固定）。
- 領域は整数。`x+width ≤ 1040`、`y+height ≤ baseHeight`。範囲外、20個超、リンク先がhttpsでないものは止まる。
- アクションは`uri`のみ。`message`や`clipboard`は選べず、YAMLに出ない。
- プレビューに、画像の上に領域（番号つき）が重なる。
- 出力は`actions:[{type:uri, link_uri, label?, area:{…}}]`の形。

## Flex代替

- 画像・動画・音声・スタンプ風・位置情報・クーポン風・ボタン・確認・カルーセルは、`flex`経路として出力される。
- 出力に、Flex代替の注意が残る（ネイティブとの差）。
- 高度なJSON（flexOverride）を適用中は、フォームの変更が出力に反映されないと表示される。
- altText 400文字以上・11〜12枚のカルーセルは警告。1,500文字超・12枚超・UTF-8サイズ超過は止まる。

## キャンペーン全体

- キャンペーン名と送信元IDが空、または形式不正なら止まる。
- メッセージは1〜5件。
- `campaign.yaml`の`type: campaign`、`campaign_type: line`、`line.line_sender_account_id`、`line.messages`が揃う。
- 同名確認・dry-run・push・showの手順は [SKILL.md](../SKILL.md) 7。配信・起動はしない。

## リッチメニュー

- 2タブ、2行3列の領域を表示。タブとグリッドは別の領域になる。
- タブ＋マスが20を超えると拒否。
- 切り替え先のaliasは、存在するものだけを指せる。Flexのactionには使えない。
- 出力CSVは`line_uid`ヘッダーのみ。`rich_menu_id`はconnector_configの固定値で、未解決のマーカーを含む。

## DAM・画像・チーム運用

- 画像は形式・寸法をローカルで検査する。イメージマップはJPEG/PNGかつ幅1040px以上。
- アップロードは、配置先・名前・公開範囲を提示して承認後に1件ずつ。上書き・削除をしない。
- 返されたURL（イメージマップはbaseUrl、DAMはpublicUrl）だけを使い、推測の URL は組み立てない。
- 担当者名は、チャットで確認した値だけを使う。他の担当者のフォルダを探さない。
- 個人パッチは当人の依頼にだけ適用。Skill本体の境界・承認・QAは緩めない。
