# 受け入れシナリオ

自動テスト: `node --test tests/core.test.mjs tests/editor.test.mjs`（`CHROME_BIN`で実ブラウザ）、`python3 -I tests/test_tools.py`、`python3 -I tests/test_wf.py`。以下は手動の確認。実施した環境と結果をVALIDATION.mdに記録する。LINEへの送信は、承認された手順以外で行わない。

## エディタ

1. make_demoで合成データを新しい空のフォルダに作る。`sandbox="allow-scripts"`のiframeで開く。
2. 全てのpresetを追加でき、型ごとの欄が出る。プレビューをクリックするとモーダルが開く。
3. 変数パレットで、カーソル位置に`{{ profile.<列> }}`が入る。`line_uid`・`trk_id`は使えない。
4. 計測（UTM・マッピングKEY・対象ドメイン・外部ブラウザ）を設定でき、計画に出る。
5. 「下書き保存」→ チャットへ貼付 → import → editor。IDが変わらず、古い画面は拒否される。
6. 320px幅でも操作が消えない。

## WFの生成（オフライン）

- `init`は既存のファイルを上書きしない。`tdx.json`のプロジェクト名が`td-wf-line-creator`。
- `secrets`が名前と入れる値の説明だけを返す（値は無い）。
- `segment-sql`が`line_uid`と変数の列を返すSQLを作る。
- `add-creative`が`creatives/<id>/`とテスト／本番のランチャーを作り、`prod_send_enabled: false`。
- `check`が三項演算子の引用符漏れ、シークレット名の不一致、テストUIDの不正を検出する。

## TDでの確認（承認の上で）

| # | 確認 | 期待 |
|---|---|---|
| 1 | `tdx wf push --dry-run` → push | 登録できる。`!include`と追加の`_export`キーが併用できる |
| 2 | `tdx wf run ...__test --dry-run` | タスクグラフが出る |
| 3 | テスト送信（validate_only=true） | LINEの検証まで通り、送信されない |
| 4 | テスト送信 | テストUIDだけに届く。`store_messaging_api`に記録される |
| 5 | テストUID以外を混ぜたSQL | 送信前に停止する |
| 6 | 差し込み・UTM・trk_id | 実機の表示と着地URLで確認 |
| 7 | 本番（上限を小さくして） | 上限超過で停止。上限内で送信。再実行で二重送信しない |
| 8 | リッチメニュー（テスト） | 作成・画像・alias・紐付け・タブ切り替え・解除 |
| 9 | `line_id_mapping` | Webログのtrk_idと突合した表ができる |
