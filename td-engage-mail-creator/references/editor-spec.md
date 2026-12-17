> **下書きの場所（統合後）**: 下書きは `--base` に渡したフォルダ（このスキルでは案件フォルダ `CASE_DIR`）の下の `mail-edit/` に作る。以下の `mail-edit/` は、その中の位置を指す。経路の手順は [エディタ](editor.md) を参照。

# 仕組みと検証済みの事実

## なぜ「保存ファイル」を経由するか

AI Studio の作業フォルダの HTML は、閲覧画面の sandbox iframe の中で JavaScript 付きで表示される。ただし閲覧画面は読み取り専用で、HTML から作業フォルダやチャットへ書き戻す手段は公式ドキュメントに無い（2026-12-03 調査。docs.treasure.ai の files/file-viewers・file-upload-download・work-folders・skills）。

そのためエディタは編集結果を `<下書き名>.mail.json` として外に出し、ユーザーがアップロード（またはコピーしてチャットに貼る）→ `import` で下書きに取り込む。2026-12-06 の実機確認では、閲覧画面の iframe は `sandbox="allow-scripts"` だけでダウンロードは禁止されていた。コピーは Clipboard API が拒否されるが、代わりの方法（execCommand）で動いた。そのため「push 用にコピー」を主のボタンにした。コピーと「保存用テキスト」の中身は、先頭に依頼文「この内容を取り込んで、反映計画の表を出して」の 1 行と空行を付けた保存ファイルで（push という語は入れず、承認と紛れないようにした）、ユーザーは貼って送るだけでよい（ダウンロードするファイルには付けない）。import は最初の `{` から最後の `}` までを読み、前後の余計な文は 200 文字まで認める（中身の欠けは contentSum で検出）。エディタは `about:srcdoc` で開かれたことを見て、ダウンロードが使えない旨の案内に切り替える。

## ファイルの置き場所

```
mail-edit/<下書き名>/
  work/          編集中の本文。tdx の pull 形式（.yaml・.html・.txt・tdx.json）
  editor.html    work/ を埋め込んだエディタ。work/ が変わったら editor コマンドで作り直す
                 （HTML 型は assets/editor.html、ブロック型は assets/block-editor.html に blocks.mjs と block-editor.js を埋め込む）
  draft.json     テンプレート名・ワークスペース・型（mode: blocks / html）・開いた時点の Engage の状態（id・更新日時・本文のハッシュ。
                 ブロック型は送った時点の下書きのハッシュ localSha も）
  design.json    ブロック型の設計データ（本文の正本）。形は references/blocks.md
  rendered.json  最後に design.json から work/ を作ったときの HTML・テキスト版のハッシュ（work/ の直接編集の検出用）
  design-remote.json  最後に push（または切り戻し）した版の設計データと、そのときの Engage の本文のハッシュ
  history/       open・import・作り直しで上書きする直前の work/（と design.json）の写し
  runs/<日時>/   plan.json・plan.md・staged/（push する内容）・before/（plan 時点の Engage）・
                 preview-before.html・preview-after.html・push.log・result.json・after.html
                 ブロック型は design.json（送る版）・design-before.json（plan 時点の Engage の版の設計データ。あれば）
```

## ブロック型

- HTML とテキスト版は、design.json から `scripts/lib/blocks.mjs` で作る。エディタ（ブラウザ）も同じファイルを埋め込んで使うので、画面のプレビューと送る HTML は同じ関数から出る。
- 取り込み（import）では、保存ファイルの設計データから Node 側で HTML とテキスト版を作り直し、保存ファイルの本文と一致しなければ断る。例外は既知の旧レンダラー（`blocks-v1.mjs`）の出力と厳密に一致する旧保存ファイルだけで、その場合は現行版で作り直す。表示文だけの一致ではリンク先・画像・色・余白の変更を見逃すため、移行の根拠にしない。
- `rendered.json` に描画の版（`renderer`）と設計データのハッシュ（`designSha`）を保存する。旧下書きの自動更新は、`work/` のハッシュが記録と一致し、設計データが未変更と確認できた場合だけ。更新前のファイルは `history/` に退避する。未知の版は自動で移行しない。
- plan では、work/ が design.json から作ったものと一致するか（AI が design.json を直した後に `editor` を忘れていないか）と、設計データのチェック（URL 未入力など）を確かめる。
- Engage は保存時に HTML を整える。ブロック型では保存後の HTML を下書きに取り込まず、design.json から作った内容を下書きのまま残し、「送った時点の下書きのハッシュ（localSha）」を Engage の版に対応づける。次の plan はこのハッシュと比べて変更の有無を決める。
- open は、Engage の本文のハッシュが design-remote.json の記録と一致したときだけブロック型で開く。画面などで直された後は HTML 型で開く。
- 文字は HTML として逃がし、差し込み（`{{ }}` / `{% %}`）の中は変えない。URL は https / http / mailto / tel / # / 差し込みで始まるものだけを使う。エディタのプレビューは shadow DOM に描き、HTML ブロックの script・iframe・on* 属性・javascript: などを除いてから表示する（送る HTML は変えない。送る HTML の script・form はチェックで止める）。

## 安全装置

| 何を防ぐか | どうしているか |
|---|---|
| 承認した内容と送る内容のずれ | plan の時点で work/ を staged/ に写し、push は staged/ だけを送る。staged/ のファイル全部（YAML の名前・種別を含む）のハッシュを照合する。dry-run の対象が想定の 1 件だけかも確かめる |
| 他の人の編集を上書き | plan と push の直前に Engage の本文のハッシュを、下書きを開いた時点・plan の時点と照合する（`conflict`） |
| 名前の変更による二重作成 | tdx の push は名前で照合する。Engage 側で名前が変わっていたら止める。dry-run の結果が「更新」/「新規」の想定どおりかも確かめる |
| 同じ plan の二重 push | `push.lock` を排他的に作る。失敗しても同じ実行フォルダでは再実行しない |
| エディタを開いた後の変更の消失 | 保存ファイルに、エディタを作った時点の下書きのハッシュ（baseSha）を入れ、import で照合する |
| 未 push の編集の消失 | open / new は、未 push の編集があれば `--force` なしでは作り直さない。上書き前の work/ は history/ に残す |
| Beefree の破壊 | editorType が beefree なら open しない。push の直前にも確かめる |
| 誤った切り戻し | push 後に Engage 側の本文・名前が変わっていたら切り戻さない。切り戻しは plan 時点に pull した before/ を push し、before/ のハッシュも照合する |

## 残っているリスク

- plan・push の直前に Engage の状態を照合してから `tdx engage template push` を実行するまでの数秒の間に、別の人が画面で保存すると、その保存を上書きする。tdx と Engage API に「この版のときだけ更新する」指定が見当たらないため、この隙は無くせない。push の後に保存後の本文を取得し直して照合するので、送った内容と違えば `pushed-unverified` / `pushed-modified` で気づける。
- 途中の保存は「下書き保存」（コピーしてチャットに貼る → AI が import だけする）で行う。下書きごとのエディタ ID（`draft.json` の `editorId`、`E-` ＋ 6 文字）で、別のチャットから `find --id` で呼び出せる。保存ファイルに `editorId` と `intent`（`save` / `push`）が入り、`editorId` が下書きと違えば import は止まる。`intent` は承認ではない。
- エディタの画面が sandbox で localStorage を使えないと、自動保存ができない。チャットに貼って送る（または保存ファイルを作る）前に画面を離れると編集は消える（画面に注意を出す）。

## tdx の挙動（2026-12-03、tdx 2026.9.3 で確認）

- `tdx engage template pull --name` は完全一致。`templates/<WS の小文字>/` の下に `.yaml`・`.html`・`.txt`・`tdx.json` を書く。pull した本文は API（`show --full --json`）の `htmlTemplate` / `plaintextTemplate` と文字単位で一致した。
- `push --dry-run` は内容が同じでも「~ update」と出す（項目ごとの差分は出さない）。そのため差分はこのスキルが自前で出す。新規は「+ new」。
- push・validate の要約は標準エラーに出る。
- 存在しない名前の `show` は `[NOT_FOUND] Email template not found` で終了コード 1。
- YAML の `subject` / `preheader` は 1 行の値（tdx は lineWidth 0 で書くので折り返さない）。このスキルは JSON 形式の文字列（YAML の "..." として有効）で書き換え、ほかの行は変えない。値が複数行に続く・読めない形なら止める。`html_file` / `plaintext_file` は同じフォルダのファイル名だけを許す。
- tdx は空の件名・本文・テキスト版を YAML に出さず、更新時は YAML にファイル指定がある項目だけを送る。このスキルは書き込むときにファイル指定を足す（空のテキスト版も空ファイルとして送られる）。

## Engage 側の事実（共通ヘッダー・フッター反映スキルの検証より）

- HTML エディタ版の保存時の整え方は時期によって違う。
  - 2026-12 のリリース以降（December 2026 Release Note）は、インポート・プレビュー・編集・保存のときに HTML をサニタイズしない。`@media`・class 指定・`<style>` は残る。HTML と CSS の分離・一部のタグ名の変更は起こりうる。配信前にテスト送信で確かめる。
  - 2026-12-06 の実 Engage への push では、HTML コメント・data-*・head の style の削除、tbody の補完などが起き、`pushed-modified` になった（サニタイズ停止前の結果）。push 後に保存された本文が違えば `pushed-modified` として、HTML 型の下書きは保存後の内容に置き換える（ブロック型は上記のとおり置き換えない）。
  - 2026-12-08 の検証（検証用ワークスペースで `tdx engage template create`、保存後に削除。画面の Import・Generate Preview・保存は未確認）では、HTML コメント・`<script>`・`<iframe>`・`onclick`・`javascript:` リンク・data-*・head の style がすべて残り、保存後の本文は送った内容と一致した。
  - そのため、保存で必ず整えられる前提では確認しない。送った内容と保存後の本文を毎回比べる。
- キャンペーンは作成時にテンプレートの本文を写す。テンプレートを直しても既存のキャンペーンには反映されない。

## 確認済み（2026-12-06）

- AI Studio の閲覧画面: ダウンロードは不可、コピーは可（上記）。依頼文つきのコピーを貼って送るだけで、import → plan まで進む。
- AI Studio のサンドボックスで `tdx engage template push` が動く（新規作成・更新・rollback）。
- 実 Engage への push（手元の tdx と AI Studio の両方）: ブロック型の HTML は手を加えられずに保存され（`pushed`）、HTML 型は整えられて `pushed-modified` になった（サニタイズ停止前の結果）。rollback で本文と design.json が戻る。

## 未確認

- Engage の HTML エディタで開いたときの表示、テスト送信。
- 主要メールソフト（Gmail・Outlook・iOS メール）での表示（表組み＋インライン style で作っているが、実機の受信確認は未実施）。
- AI Studio でのドラッグ操作（クリックでの追加・選択・入力は確認済み）。
