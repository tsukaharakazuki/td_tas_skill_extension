# 承認とEngageへの登録

## 操作ごとの扱い

| 操作 | 実行場所・承認 |
|---|---|
| 下書き作成・editor・QA・plan | ローカル |
| import | コピー貼付による保存。古い版は拒否 |
| export | 計画承認後のローカルYAML／JSON書き出し |
| `tdx engage campaign validate` | ローカル検証。ネットワーク不要 |
| `tdx engage line-sender-account list` / `campaigns` / `campaign show` | 読み取り |
| `tdx engage campaign push --dry-run` | 予定の表示のみ |
| `tdx engage line-imagemap-image upload` | 承認後、1枚ずつ。アセットのアップロードでありメッセージ送信ではない |
| `tdx engage campaign push --yes` | 承認後。Engageに**下書き**を登録する。配信ではない |
| `tdx engage campaign launch` / `pause` / `resume` / `delete` | このSkillでは実行しない |
| 既存キャンペーンの`update` | このSkillでは実行しない。同名pushによる更新も行わない |
| Flex非対応CLIの場合のEngage画面での手動貼付 | 利用者が行う |

計画の承認は、ローカル出力（export）の承認だけである。Engageへの下書き登録は、下の手順6で別に承認を得る。どちらの承認も、起動・配信・既存の変更の承認ではない。

## キャンペーン登録の手順

1. **計画承認 → export**（ローカル）。`exports/<planId>/campaign.yaml`を得る。
2. **validate**（ローカル）。`flex`が拒否されたら、後述のフォールバックへ。
3. **送信元確認**（読み取り）。`tdx engage line-sender-account list --workspace "<WS>"`で、`lineSenderAccountId`が存在することを確かめる。
4. **同名確認**（読み取り）。`tdx engage campaigns "<キャンペーン名>" --type line --workspace "<WS>"`。完全一致があれば停止。
5. **dry-run**。`tdx engage campaign push "<campaign.yaml>" --workspace "<WS>" --dry-run`。新規作成1件だけであること。
6. **承認**。計画表に「Engageへ下書きとして登録。配信しない」を加えて提示する。
7. **push**。`tdx engage campaign push "<campaign.yaml>" --workspace "<WS>" --yes`。
8. **照合**。`tdx engage campaign show "<キャンペーン名>" --workspace "<WS>"`で、名前・種類・メッセージ数・状態を確認。
9. **報告**。「下書きとして登録した。起動・配信はしていない」と書く。

`campaign push`はドキュメント上、名前で既存キャンペーンと照合し、一致すれば更新、なければ作成する。起動は`launch`で別に行い、下書きからアクティブにする。

## Flexがこのtdxで受け付けられない場合

tdx 2026.10.5では、`flex`を含むYAMLが`validate`で失敗した（`Invalid discriminator value. Expected 'textV2' | 'imagemap'`）。ドキュメントにはFlexの例があるため、CLIの更新で解消する可能性がある。

- **CLIでは登録しない**。失敗したYAMLを手で直して押し通さない。
- 利用者へ次の選択肢を示す。
  - (a) tdxの更新後に再検証する。
  - (b) Engage画面で新規キャンペーンを作り、`message-N.flex.json`を貼る。貼る形式は画面のUIに合わせ、全体のオブジェクトか、`altText`と`contents`を別欄に入れるかを確認する。
  - (c) テキストとイメージマップだけのキャンペーンに分けて、CLI登録する。分けるかどうかは利用者が決める。
- 画面での貼り付けも実施者が行う。このSkillはその手順と確認項目を渡すところまで。

## Liquidと差し込み

- テキストとFlexの本文では、`{{ profile.<列名> }}`と`{% if %}`が使える。
- 参照した列は、キャンペーンの出力マッピングに含まれている必要がある。`liquidColumns`の一覧を、`tdx ps desc <親セグメント> -o`の列と照合する。未照合なら未確認と報告する。
- NULLの場合は`default`フィルターで既定値を入れる。
- Send Testは空のプロファイルで実行される。ローカルで文字列が見えることと、配信で差し込まれることは別。検証目的でも勝手にSend Testしない。

## イメージマップ

画像の承認・アップロード・`baseUrl`の記録は[イメージマップ](imagemap.md)。アップロードは配信ではないが、外部への書き込みなので、1枚ずつ承認を得る。

## リッチメニューの引き渡し

キャンペーンの登録とは別経路。LINE Messagingコネクタのアクティベーションを使う。詳細は[リッチメニュー](richmenu.md)。

- このSkillの範囲は、コピーの準備（`scripts/richmenu_activation.mjs prepare`）と、コピーでの`tdx sg push --dry-run`まで。
- 元のプロジェクトは変更せず、コピーにだけ`activations:`を追記する。既存の`activations:`がある場合は拒否する。
- `rich_menu_id`は`connector_config`の固定値。`columns`で`line_uid`へどう対応づけるか、`schedule`が必須かは、dry-runで確かめる（未確認）。
- 本物の`richMenuId`は、管理者がLINEで作成・画像適用・照合して用意する。未解決のIDを含むコピーは、dry-runでも本番に使わない。
- 本番の`push`、アクティベーションの実行、解除（unlink）、既存メニューの変更は、対象人数と影響（全員対象）を示して、利用者が別途承認する。このSkillの承認を流用しない。

## 将来の拡張

Flexの登録をCLIで行えるようになったら、次の条件を満たすまで自動化しない。

1. `campaign validate`がFlexを含むYAMLを通す。
2. dry-runの結果が期待どおり。
3. 同名確認・承認・照合の手順を変えない。
4. 起動は含めない。
