# テスト送信とWFの実行

`tdx wf run`は**取り消せない送信**を起こす。毎回、dry-run → 平易な説明 → 明示の承認 → 実行、の順で行う。`-y`・`--yes`は付けない。Treasure Workでは承認のための一時停止が入るので、それを回避しない。

## 前提

- `python3 -I "$WFP" check --project-dir "$PROJ"`が`ok: true`。
- `tdx wf push`済み（dry-run → 承認 → push）。
- シークレットが登録済み: `tdx wf secrets list td-wf-line-creator`でキー名を確認（値は見ない）。
- `creatives/<id>/test_recipients.json`のUIDが、担当者から聞いたテスト端末のもの。

## 1. dry-run

```bash
tdx wf run td-wf-line-creator.msg_<id>__test --dry-run
```

タスクグラフ（`+ensure_tables` → `+run` → `+audience` → `+send`）と副作用の警告を読む。dry-runは送信しない。

## 2. 説明して止める

| 項目 | 内容 |
|---|---|
| WF | `td-wf-line-creator.msg_<id>__test` |
| 宛先 | テスト送信先 N 件（`test_recipients.json`。UIDはマスク） |
| 内容 | メッセージの型と数、altText、差し込み変数、UTM・マッピングKEY |
| 外部への呼び出し | LINE Messaging API（`api.line.me`）の検証と送信。TDのコネクタは使わない |
| 書き込み | `<main_db>.store_messaging_api`、（マッピング時）`line_uid_mapping`、`lw_aud_<id>_test` |
| 安全装置 | テストUID以外が混ざる・20件超なら停止。LINEの検証で失敗なら1通も送らない |
| 送信の取り消し | できない |

「この内容でテスト送信してよいですか」と聞き、承認を待つ。

## 3. 実行と確認

```bash
tdx wf run td-wf-line-creator.msg_<id>__test
```

- セッションの状態とログを`tdx wf`のコマンドで確認する（`tdx-skills:workflow` の監視手順）。ログに「LINEのメッセージ検証: OK」「送信完了: 成功 N 件 / 失敗 M 件」が出る。
- 送信ログを読み取りで確認する:
  ```sql
  SELECT status, http_status, error_message, COUNT(*) FROM <main_db>.store_messaging_api
  WHERE creative_id = '<id>' AND run_mode = 'test' GROUP BY 1, 2, 3
  ```
- 担当者に実機で確認してもらう: 表示、リンク先、UTM・`trk_id`が着地URLに残るか、差し込みの値。
- 直したら、エディタ → plan → export → `add-creative --update` → check → push → もう一度テスト。

## 送らずに検証だけしたいとき

`creatives/<id>/creative.json`の`validate_only`を`true`にしてpushすると、LINEの検証APIまでで止まる（送信しない）。確認後は`false`に戻す。検証もLINEのAPIを呼ぶので、dry-runと承認は同じように行う。

## リッチメニューのテスト

```bash
tdx wf run td-wf-line-creator.rm_<id>__test --dry-run          # テストUIDだけに紐付け
tdx wf run td-wf-line-creator.rm_<id>__test_unlink --dry-run   # テストUIDの紐付けを解除
```

説明に入れること: LINE上にリッチメニューとaliasを**作成**する（作ったメニューは残る）、画像をアップロードする、テストUIDのメニューが切り替わる、紐付け方式（コネクタ／api）。承認後に実行し、実機でタブの切り替えを確認してから`__test_unlink`で戻す（これも承認を取る）。

## 本番

[SKILL.md](../SKILL.md)の9。テストと同じ流れに加えて、`enable-prod --max-recipients`（承認した上限件数）とpushが必要。説明には最新の対象件数・上限・送信方式（push／multicast）・所要時間の目安を入れる。終了後は`disable-prod`してpushする。

## 失敗したとき

- 送信前に停止（宛先の確認・検証の失敗）: 何も送られていない。ログのメッセージを担当者へ伝え、原因を直す。
- 途中で失敗: 送信ログの`status`を確認する。本番は同じ`send_key`の成功分を除いて再実行できる。テストの再実行は全員に再送される。
- 401（LINE）: チャネルアクセストークンの誤り・失効。担当者にシークレットの登録し直しを依頼する。
- 429: 送信の上限・レート。LINE公式アカウントの月間の送信数を確認する。
