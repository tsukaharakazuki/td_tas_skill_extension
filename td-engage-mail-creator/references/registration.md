# 承認付き登録と登録後の照合

## 1. 新規作成を既定にする

「このメールを元に新しく作成」は別名の新規テンプレートを意味する。元メールのIDを付け替えたり、元のキャンペーンを新テンプレートへ付け替えたりしない。

- `template push`は**同名のテンプレートを更新する**。`draft`は元と同名を拒否する。
- 同名確認は`tdx engage template show "<名前>" --workspace "WS" 2>/dev/null`で行う。`NOT_FOUND`なら未存在。
- `tdx engage templates --workspace "WS"`の一覧は50件で切れることを確認済み。参考にとどめ、判断には使わない。
- 登録直前にもう一度`show`で確認する。CLIに名前一致のupsertを防ぐ保証はないため、競合が疑われるときは停止する。

## 2. 実行順序

```bash
tdx engage template validate "$CASE_DIR/draft/email.yaml"
tdx engage template push "$CASE_DIR/draft/email.yaml" --workspace "WS" --dry-run
```

- `--workspace`は必須。YAMLの`workspace:`だけでは`Workspace is required`で失敗する（確認済み）。
- dry-runの期待出力は`+ 1 new templates:`と新しい名前だけ。`~`（更新）や既存名が出たら停止する。
- dry-runは書き込みを行わない（`No changes were applied`）が、保存・表示の成功は保証しない。
- プレビューはローカルYAMLの`file_path`で行う。

### 承認の文面

未解決のQAエラーがある場合、承認を取る文面は**各項目を名指しし、それを了承する文**にする。「おk」「1」などの短い返答では承認とみなさない。今回は短い返答で登録が2回止められ、個別の了承文で初めて進んだ。

> 次の未解決事項を承知のうえで登録してください。
> 1. CTA・配信停止リンクが example.com のサンプルURLである
> 2. 配信停止機能は未確認である
> 3. モバイルメニュー用の input 要素が残る
>
> 保存先: WS / 名前: 新しい名前 / 形式: HTML（grapesjs）/ 送信・キャンペーン変更は行わない

承認の文言は`review.md`に引用して残す。承認後に本文・件名・変数・保存先が変わったら、再検証と再承認を行う。

## 3. 承認された単一テンプレートだけpushする

```bash
tdx engage template push "$CASE_DIR/draft/email.yaml" --workspace "WS" --yes
```

- 出力のConsole URLとIDを`review.md`に記録する。IDが不明なら`show "<名前>"`で一意に解決する。
- タイムアウト等で結果が不明なら、まず名前で`show`して状態を確認する。重複作成を避けるため盲目的に再実行しない。
- 一括pushや、他のコマンドへの迂回はしない。

## 4. 再取得して照合する

```bash
tdx engage template show "NEW_ID" --workspace "WS" --full --json 2>/dev/null > "$CASE_DIR/verification/registered.json"
tdx engage template show "ORIGINAL_ID" --workspace "WS" --full --json 2>/dev/null > "$CASE_DIR/verification/original-current.json"
python3 -I "$SKILL_DIR/scripts/extract_email.py" compare "$CASE_DIR/source/response.json" "$CASE_DIR/verification/registered.json" \
  --expect-name "新しい名前" --original-current "$CASE_DIR/verification/original-current.json" \
  --html-diff "$CASE_DIR/verification/html-diff.txt"
```

- **終了コード0**: `must_pass`の全項目（workspace、grapesjs、名前、件名、preheader、TXT、変数、本文テキスト、リンク、画像、元テンプレートが不変）が一致。
- `informational`はサーバー保存時の変化。2026年12月以降はサニタイズされないため、styleブロック・コメントは残るのが通常。CSSの分離・一部のタグ名の変更などが出たら、内容が変わっていないことを確認して`review.md`に記録する。
- **終了コード2**: `must_pass`のいずれかが不一致。登録後要確認として停止し、修正案を提示して承認を得る。
- 差分修正でも、無承認で再push・削除・元への書き戻しをしない。
- `preview_engage_template`をID指定で使うと認証エラーになることがある（確認済み）。その場合は「登録後プレビュー未確認」と報告する。認証の回避はせず、Settingsでの再認証を案内する。
- HTMLエディタとして開けるか（Console編集画面）は自動確認できない。利用者に確認を依頼するか、未確認と記す。

報告では「登録成功」「再取得で照合済み」「表示・編集画面は未確認」を区別して書く。

## 5. 明示的な上書き依頼の扱い

元がBeefreeなら、**元へのHTML型上書きは行わず、新規HTML型への派生**を提案する。型変更は編集方法と依存資産を変えるため。

元がgrapesjsで、利用者が同じテンプレートの更新を明示した場合だけ、次を追加する。

1. 対象ID・workspaceと現在のHTML/TXT/YAMLをバックアップする。
2. 利用中キャンペーン・参照先への影響を読み取りで確認する。利用中か参照範囲が不明なら、新規派生を推奨する。安全を確認できなければ更新を止める。
3. dry-runで想定どおり1件のUPDATEであることを確認する。
4. 更新対象ID・配信中資産への影響・バックアップ先を明示して改めて承認を得る。
5. 承認された更新だけを行い、再取得して照合する。自動復元はしない。

## 6. 手動HTMLインポートの代替経路

登録ツールがない場合はファイルを渡し、Consoleで次を案内する。

1. Email Templates → 新規作成 → 名前を入力 → **HTML**を選ぶ。
2. HTML Editorで件名を入力する。
3. ImportからHTMLを貼り付け、Generate Previewで表示を確認してImportする。画面の整え方は時期で違う（`editor-spec.md`の「Engage 側の事実」）ため、保存後に開き直して本文を確認する。
4. TXT、差し込み変数、配信停止を設定・確認して保存する。
5. 保存後に開き直し、PC・モバイル表示を確認する。

UIの表記や機能は環境によって異なり得る。手動案内だけなら「登録済み」とは報告しない。

## 7. エディタ経路（経路B）との関係

- エディタの plan 表への「OK」は、判定が「push できます（承認待ち）」で、表に未解決のエラーがない場合の承認になる。未解決のエラーがあるときは、上の 2 の名指しの承認文を使う。
- エディタの**既存テンプレートの更新**（`open` による直接更新）は、上の 5 の条件（対象の名指し、利用中キャンペーンの読み取り確認、バックアップ、UPDATE の表、名指しの承認）を満たすときだけ行う。承認文には対象の WS と名前を書く。
- 手順の詳細は [エディタ](editor.md) の「必ず守ること」と手順 5 を参照。
