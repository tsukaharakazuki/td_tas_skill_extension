# エディタで作る・直す（経路B）

作業フォルダの `editor.html` で、メールを組む・直す。取り込んだ後は経路Aと同じく、**plan → 承認 → push** の順で Engage に反映する。経路（A・B）の違いは [SKILL.md](../SKILL.md) の表を参照。

## 前提

- 起動時に作った案件フォルダ `CASE_DIR` を使う（[SKILL.md](../SKILL.md) の 0）。
- **すべてのコマンドに `--base "$CASE_DIR"` を付ける。** 下書きは `$CASE_DIR/mail-edit/<下書き名>/` に作られて残る。`--base` を省くと実行フォルダ直下の `mail-edit/` に作られ、案件フォルダの外に残る。
- `--workspace` は Engage の workspace 名（`WS`）。作業フォルダの名前ではない。
- スクリプトは Node.js で動く（依存パッケージなし。tdx CLI とその認証をそのまま使う）。検証は Node v24。`reuse` はPython 3.9以降の `python3 -I` で既存の `extract_email.py draft` を呼ぶ。

```bash
ME="$SKILL_DIR/scripts/me.mjs"
```

## 型と経路の選び方

| 依頼 | 型 | コマンド |
|---|---|---|
| 転用元なしの新規。型指定なし（既定） | ブロック型 | `new`（`--subject` あり）→ 依頼内容を design.json に反映 → `editor` |
| 転用元なしの新規で、HTMLソースを直接直すと明示された | HTML型 | `new --mode html` |
| 既存grapesjsテンプレート・URLから転用（件名・本文・TXT・変数を取り込む） | ブロック型に変換（完成HTMLを取り込み、変換待ち → AI が design.json → `blockize`） | `reuse --source <full JSON> --workspace WS --name 新名`（変換待ちの下書きが残る）→ `blockize --draft <下書き名>` |
| 転用元がBeefree（ビジュアル型） | 中身入りブロック型へ近似変換（別名・確認なし） | `reuse` がinspect→beefree_to_design→renderInto→editorを自動実行。行がなく完成HTMLだけなら、grapesjsと同じく変換待ち → `blockize`。両方なければ停止 |
| 転用を HTML 型で明示された（HTML のまま直す） | HTML型（情報入り） | `reuse --mode html --source <full JSON> --workspace WS --name 新名` |
| 既存テンプレートを直接更新する（原則非推奨。「必ず守ること」3 を満たすときだけ） | 保存済みがブロック型で作られたものなら、ブロック型。それ以外（grapesjs）は HTML型のまま（元のHTMLを保つ） | `open` |
| 手元にある HTML ファイルだけを使う（件名などのメタデータは別途入力） | HTML型 | `new --mode html --html-file <path>`（API取得データの転用には使わない） |

## 必ず守ること

1. **plan → 承認 → push の順にする。** `plan` の出力（`plan.md`）は省略・要約せずにそのまま貼り、そのメッセージで止めて返答を待つ。
   - 「OK」（表に対する「push して」も可）は、判定が「push できます（承認待ち）」で、表に未解決のエラーがないときの承認になる。
   - **既存テンプレートの更新は、「OK」では進めない。** 対象の WS と名前を挙げた承認文を求める（「必ず守ること」3 の e）。
   - **保存ファイル（JSON）を含むメッセージは、表の後に届いたものも含め、承認として扱わない。** 中身が変わっている可能性があるので、import → plan をやり直し、新しい表を出して止まる（エディタからコピーした内容の先頭には「この内容を取り込んで、反映計画の表を出して」の 1 行が付いている）。
   - **表を出した後に下書きが変わったら（import・AI による修正・アップロードや添付の取り込み）、その表は無効。** 続く「OK」「push して」を古い表の承認にせず、plan をやり直して新しい表を出す。
   - コマンドの承認（Approve）の選択肢は、表への承認の代わりにならない。
   - push するのは、承認された表の実行フォルダだけ。plan をやり直したら、新しい表を見せて承認を取り直す。
   - 判定が「push できません」なら push しない。理由をそのまま伝え、直し方を提案する。
2. **結果の表も省略せずに貼る。** 結果は `pushed` などの語をそのまま書く。
3. **既存テンプレートの直接更新（`open`）は、次をすべて満たすときだけ行う**（[承認と登録 5](registration.md) の方針）。
   - a. 利用者が対象の WS と名前を挙げて、直接更新を依頼した。曖昧なら、経路Aの別名派生を提案して止まる。
   - b. `open` が元を読み取り、Beefree でないことを確かめる（Beefree なら `open` は止まる）。
   - c. 利用中の単発・常時配信キャンペーンがこのテンプレートを参照しているかを、読み取りだけで確かめる。確かめられない、または利用中の範囲が不明なら、更新を止めて経路Aの別名派生を推奨する。
   - d. 元の内容は `history/`（下書きを開く前の写し）と、plan の `before/`（push 直前の Engage の版。切り戻し用）に残ることを伝える。
   - e. plan の表で判定が**既存の更新（1 件）**であることを確かめ、承認は「WS の『〇〇』を、この表のとおり更新することを承認」と名指しで得る。「OK」だけでは進めない。
   - f. 更新後に問題があれば rollback で戻せる。キャンペーンは作成時のテンプレートを写すので、既に作ったキャンペーンには反映されない。
4. **元のBeefreeテンプレートへ直接pushしない。** `open` は直接更新を断るが、転用を断るものではない。beefreeJsonの構造を `reuse` 内の `beefree_to_design.py` で別名のブロック型に近似変換し（行がなく完成HTMLだけなら、grapesjsと同じく変換待ち → `blockize`）、その下書きのエディタを開く。変換後の別名grapesjsテンプレートは、通常のplanと承認を経て新規登録できる。
5. **`--force` は、置き換わる内容を利用者に説明して了承を得たときだけ付ける。** エラーを避けるために AI の判断で付けない（`open` の `--force` は未 push の編集を、`import` の `--force` はエディタを開いた後の変更を、`mode --to blocks --force` は今の HTML を置き換える。置き換え前の下書きは `history/` に残る）。
6. `mail-edit/*/runs/`（実行フォルダ）と `history/` は消さない。切り戻しと二重 push の防止に使う。
7. WS 名が分からなければ `tdx engage workspaces` で一覧を出して、利用者に選んでもらう。
8. 単発・常時配信キャンペーンの本文は、このスキルでは変えない（テンプレートだけ）。キャンペーンは Engage の画面でテンプレートから作る。
9. ブロック型の下書きでは `work/` の `.html` / `.txt` を直接直さない（design.json から作り直されるため、`editor` が止める）。
10. **差し込み（`{{ profile.* }}` など）を使うときは、経路Aと同じく `work/<名前>.yaml` の `variables:` に使う属性を宣言する**（[メール定義とQA: 差し込み変数](template-and-qa.md)）。エディタの新規下書きは `variables: []` で作られるため、宣言されていなければ追加する。親セグメントと列の確認も経路Aと同じ。
11. **画像ブロックの URL は、承認済みの URL か、[DAM画像](dam-images.md)の手順で得た URL だけ。** ローカルパスや推測した URL を入れない。

## 手順

### 1. 下書きを作る（書き込みなし）

```bash
node "$ME" new    --base "$CASE_DIR" --workspace "WS" --name "<新しい名前>" --subject "<件名>"   # 新規・既定はブロック型
node "$ME" reuse  --base "$CASE_DIR" --source "$CASE_DIR/source/response.json" --workspace "WS"   # 既存の転用（Beefree行ありはblocks、完成HTMLだけは変換待ち。名前は自動仮名）
node "$ME" blockize --base "$CASE_DIR" --draft "<下書き名>"                                    # 変換待ちの HTML を、AI が書いた design.json でブロック型にし、エディタを開く（欠けがあれば何も書かない）
node "$ME" open   --base "$CASE_DIR" --workspace "WS" --name "<テンプレート名>"                  # 既存を直接更新（「必ず守ること」3 を満たすとき）
node "$ME" new    --base "$CASE_DIR" --workspace "WS" --name "<新しい名前>" --mode html          # HTML 型の新規（明示された場合のみ）
```

- 新規では件名を聞く。言われていなければ `new` の前に聞く（省くとテンプレート名が件名になる）。
- `new` は既存の名前を拒否する。既存を直すなら `open`、既存を元にするなら `reuse` を使う。
- `reuse` は元の取得データ（1件の配列でも可）から、件名・preheader・TXT・変数を移し、新しい別名の下書きを作る。元テンプレートは変更しない。`--name` が元と同じ名前なら拒否される。
- **完成HTMLだけの元（grapesjs、構造のないBeefree）は変換待ちになる。** `reuse` はHTML型の下書きを作るだけで、エディタは作らない（`pendingBlocks`）。次の順に進める（書き方は [完成HTMLのブロック変換](html-to-blocks.md)）。
  1. `Read` で `mail-edit/<下書き名>/work/<名前>.html` を読む。
  2. `mail-edit/<下書き名>/design.json` を書く（文言・リンク・画像・差し込みを一字一句保つ。分けられないものは html ブロックに原文）。変換表は `conversion.json` に。
  3. `node "$ME" blockize --base "$CASE_DIR" --draft "<下書き名>"`。欠けがあれば何も書かれていないので、design.json を直して再実行する。
  4. 変換表・注意を全件報告し、`editor.html` を開く。
- 変換待ちの下書きは `editor`・`plan`・`import` で先に進めない。HTML のまま進めるなら `mode --draft <下書き名> --to html` で変換待ちを解除する。
- `reuse` の `--name` を省略すると元の名前-copy-YYYYMMDD（競合時は連番）になる。`--mode html` はHTML型を明示依頼された場合のみ。元の件名が空なら利用者に聞き、`--subject` で渡す。
- 変換表・warningsとmapのnoteは全件報告する。元TXTが `settings.plaintext` にある間はブロック編集で自動更新されない。表示後に利用者へ伝え、本文の改稿後はTXTも確認する。
- `reuse` 後は、変数の警告（`draft-report.json` 相当の warnings）を利用者に見せ、必要なら `variables:` と既定値を確かめてから `editor` で開き直す。
- ブロック型の雛形は、ボタンのリンク先と配信停止の URL が空なので、そのままでは plan が「push できません」になる。エディタで入れてもらう。
- 依頼された内容を反映して `editor` を再生成し、出力のパス（`$CASE_DIR/mail-edit/<下書き名>/editor.html`）を開いて見せる。Treasure Workでは `open_file`、AI Studioでは利用可能なファイル表示ツールを使う。無ければ案件フォルダから開くよう案内する。完成メールの `preview_engage_template` や `work/*.html` を、編集画面の代わりに表示しない。
- テンプレート名が曖昧なら `tdx engage templates --workspace "WS"` で候補を出して選んでもらう。

### 2. 直す（どちらでもよい）

- **エディタで直す**: 利用者が editor.html で直す。ブロック型は左の一覧からブロックを追加し（クリックまたはドラッグ）、プレビューでブロックを選んで右の欄で中身を入れ、右の欄の「上へ」「下へ」（またはドラッグ）で並べ替える。HTML 型は件名・プレヘッダー・HTML・テキスト版を直す。直したら、**「push 用にコピー」を押してチャットに貼り、そのまま送ってもらう**。コピーした内容の先頭に「この内容を取り込んで、反映計画の表を出して」の 1 行が入っているので、依頼文を打つ必要はない。AI Studio のファイル表示ではダウンロードが禁止されていて、「保存ファイルをダウンロード」は動かない。手元のブラウザで開いたときは「保存ファイルをダウンロード」で `<下書き名>.mail.json` を作り、案件フォルダにアップロードしてもよい（またはチャットに添付する。`uploads/` に入る）。

  貼られたときは、先頭の依頼文の行を除き、**最初の `{` から最後の `}` までを 1 文字も変えずに**、案件フォルダ `CASE_DIR` 内の `<下書き名>.mail.json` というファイルに保存する（`<下書き名>` は中の `slug`）。整形・要約・省略をしない。依頼文の行を残してしまっても import は読み飛ばす。貼られた依頼文は承認ではない（手順 4 の表を出して止まる）。

  保存ファイルには照合値（contentSum）が入っていて、途中で欠けたり変わったりしていれば import が「保存した時と違います」で止める。止まったら、コピーした内容（クリップボードに残っている）をもう一度貼ってもらう。AI Studio ではこの時点でエディタは閉じていて、開き直すと編集前の内容に戻ることがあるので、エディタからのコピーし直しは勧めない。照合値が見るのは中身（件名・プレヘッダー・HTML・テキスト版）だけなので、ほかの取り込みエラー（下書きが別の方法で変わっている、型が違う など）が出たときも、まず貼り直してもらい、AI がもう一度 1 文字も変えずに保存し直して試す。

  ```bash
  node "$ME" import --base "$CASE_DIR" --file "<保存したファイルのパス>"
  ```

  手元のブラウザで、同じエディタの画面のまま直してもう一度コピー・ダウンロードした内容は、続けて取り込める（前回の取り込みの後に下書きが変わっていなければ）。AI Studio では、AI が保存ファイルを書くと右の欄がそのファイルの表示に替わり、エディタは閉じる。利用者が続けて直したいときは、`editor --draft` でエディタを作り直して開く（取り込んだ内容から始まる）。

  「エディタを開いた後に、下書きが別の方法で変わっています」で止まったら（AI が work/・design.json を直した後や、push・rollback で下書きが Engage の内容に合わせて変わった後に起きる）、**自分で `--force` を付けず**、何が置き換わるかを説明して、利用者に次のどちらかを選んでもらう。(a) `editor --draft` でエディタを作り直し、開き直して、同じ編集をもう一度してもらう。(b) AI が直した内容が置き換わってよいと了承を得て、`--force` で取り込む（置き換え前は `history/` に残る）。

- **AI が直す**: 「件名を〇〇に」「2 段落目を〇〇に」と頼まれたら、次のファイルを直す（ほかの行やファイル名は変えない）。
  - 件名・プレヘッダー: `work/` の `.yaml` の `subject:` / `preheader:` 行（両方の型）
  - 差し込みの宣言: `work/` の `.yaml` の `variables:`（「必ず守ること」10）
  - ブロック型の本文: `mail-edit/<下書き名>/design.json`（ブロックの種類と項目は [editor-blocks.md](editor-blocks.md)）。`work/` の `.html` / `.txt` は直さない
  - HTML 型の本文: `work/` の `.html`、テキスト版は `.txt`

  直したら必ず次を実行し、エディタで見た目を確かめてもらう（ブロック型では、ここで design.json から HTML とテキスト版が作り直される）。

  ```bash
  node "$ME" editor --base "$CASE_DIR" --draft "<下書き名>"
  ```

  ブロック型で「work/ の HTML かテキスト版が直接直されています」と出たら、その直しを design.json に移すか、HTML 型に切り替える（`mode`。下記）。

### 3. 静的QA（経路Aと共通）

`plan` の前に、経路Aと同じ `check_email.py` を通す。`plan` の検査（リンク・URL の未入力など、エディタ内の検査）とは別の検査なので、両方の結果を利用者に見せる。

```bash
DRAFT="$CASE_DIR/mail-edit/<下書き名>"
python3 -I "$SKILL_DIR/scripts/check_email.py" "$DRAFT/work/<名前>.html" \
  --subject-file "$CASE_DIR/verification/<下書き名>-subject.txt" \
  --plaintext "$DRAFT/work/<名前>.txt" \
  [--preheader-file "$CASE_DIR/verification/<下書き名>-preheader.txt"] \
  [--variable <宣言した変数名> ...] \
  [--unsubscribe-marker "<利用者が確認済みの配信停止 URL>"]
```

- `check_email.py` は件名を外部ファイルで受けるので、YAML の `subject:`（と `preheader:`）と同じ内容を `verification/` に書き出して渡す。
- 配信停止 URL（`--unsubscribe-marker`）は、利用者が確認済みと言った URL だけを渡す。渡さないと「独立に確認された配信停止 URL が必要」のエラーになる。これは正しい挙動で、フッターの URL が空のままの下書きでも出る。
- エラーは直すか、利用者が名指しで了承するまで plan→承認に進まない（[承認と登録](registration.md)）。
- 警告（HTML とテキスト版の URL の差など）は、利用者に見せて確かめてもらう。
- このチェックは見た目・法令・実際のメールクライアントでの表示を保証しない。出力の `limits` にあるとおり、ヒューリスティックな検査で、視覚確認・Liquid の実行結果・法令確認の代わりにはならない。

### 4. plan（書き込みなし）→ 承認

```bash
node "$ME" plan --base "$CASE_DIR" --draft "<下書き名>"
```

出力をそのまま貼る。件名・プレヘッダー・HTML・テキスト版の変更有無、リンク・画像の増減、表示される文とテキスト版の差分、チェック結果、tdx の dry-run の結果が出る。HTML が変わるときは、承認の前に見た目を確かめてもらう。plan の表は、色・余白などの変更を文字では示さない。

- 表の `preview-after.html`（push する内容）を開いて見せる。既存の更新なら `preview-before.html`（今の Engage）と比べてもらう。
- 経路Aの手順 5 と同じく、`preview_engage_template` に `work/<名前>.yaml` を `file_path` で指定して表示を確かめてもよい（ID 指定はしない）。
- plan.md の最後の「見た目の確認／比較」の行も省かない。

| 判定 | 意味 |
|---|---|
| push できます（承認待ち） | 表を見せて承認を待つ |
| push できません | 理由（競合・要修正・tdx の検証失敗）を伝える。競合なら `open` し直す（未 push の編集が消えることを伝え、了承を得て `--force`）か、Engage 側の変更を取り込んでから直す |
| 変更がないので push しません | 何もしない |

### 5. 承認を得て push

判定が「push できます（承認待ち）」の実行フォルダだけを push する。

```bash
node "$ME" push --base "$CASE_DIR" --run "<plan が表示した実行フォルダ>" --yes
```

承認文の例:

- 新規: 「この表の内容で、WS に『〇〇』を新しく登録してよい。配信は行わない」（または表への「OK」。未解決のエラーがあれば名指しにする）
- 更新: 「WS の『〇〇』を、この表のとおり更新することを承認する」（「必ず守ること」3 の e）

| 結果 | 意味と伝え方 |
|---|---|
| `pushed` | 反映した。保存後の本文も送った内容と同じ |
| `pushed-modified` | 反映した。Engage が保存時に HTML を整えた（コメント・data-* の削除など）。備考の「表示される文」が違うと書かれていたら、`after.html` と画面で確認するよう伝える。HTML 型の下書きは保存後の内容に置き換わる（置き換え前は `history/` に残る）。ブロック型の下書きは design.json から作った内容のまま（Engage が整えた分は差分として扱わない） |
| `pushed-unverified` | 反映したが、件名などが送った内容と違う、または反映後の確認に失敗した。画面で確認するよう伝える |
| `conflict` | plan の後に Engage 側が変わったので書き込んでいない。plan からやり直す |
| `error` | 書き込みに失敗した。備考を伝え、`tdx engage template show "<名前>" --workspace "WS"` で Engage の今の状態を確かめる。同じ実行フォルダでは再実行できないので、plan からやり直す |

表の後に下書きが変わったら plan をやり直す（「必ず守ること」1）。新しい plan を作った後に古い実行フォルダで push しようとすると、スクリプトが「この表の後に、新しい表が作られています」で止める。

push の後は、Engage の画面でテンプレートを開き、プレビューとテスト送信で確かめるよう伝える。キャンペーンは作成時にテンプレートを写すので、**既に作ったキャンペーンには反映されない**ことも添える。

### 6. 元に戻す（既存の更新だけ）

```bash
node "$ME" rollback --base "$CASE_DIR" --run "<実行フォルダ>"         # 戻す内容を表示するだけ。見せて承認を得る
node "$ME" rollback --base "$CASE_DIR" --run "<実行フォルダ>" --yes   # 承認後に実行
```

push の後に Engage 側で編集されていたら `conflict` で止まる（上書きしない）。新規作成したテンプレートは戻せないので、不要なら画面で削除してもらう。ブロック型では、戻した版の設計データが残っていれば design.json もその版に戻る。残っていなければ（戻した版がブロック型で作ったものでなければ）下書きは HTML 型に切り替わる（備考に出る）。

### 一覧・型の切り替え

```bash
node "$ME" list --base "$CASE_DIR"    # 下書きと型、未 push の編集があるか
node "$ME" mode --base "$CASE_DIR" --draft "<下書き名>" --to html             # ブロック型をやめて HTML を直接直す（design.json は history/ に残る）
node "$ME" mode --base "$CASE_DIR" --draft "<下書き名>" --to blocks --force   # 今の HTML を捨ててブロック型の雛形から作り直す（了承を得てから）
```

HTML 型に切り替えた後は、同じテンプレートをブロック型に戻せない（ブロックで組み直すことになる）。

## 困ったとき

| 表示 | 対処 |
|---|---|
| Beefree（ビジュアルエディタ）のテンプレートです | `open` による直接更新は不可。full JSONを取得し、`--inspect` で構造を確認し、`reuse` で別名の中身入りブロック型に近似変換。行がなく完成HTMLだけなら変換待ち → `blockize`。両方なければエクスポートを依頼する |
| 変換待ちです（HTML の変換待ち） | `blockize` の前に `editor` などは使えない。AI が `work/` の HTML を読んで `design.json` を書き、`blockize` を実行する（[完成HTMLのブロック変換](html-to-blocks.md)） |
| 変換後に欠けたものがあるため、何も書いていません | 欠けた文言・リンク・画像・差し込みを `design.json` に足す（分けられなければ html ブロックに原文）。元の HTML は変わっていないので、直して再実行する |
| 設計データに直す点（html・head・body・script・doctype は入れられません） | `html` ブロックから文書全体のタグを取り除き、表の中に入る部分だけにする |
| まだ push していない編集があります | 先に push するか、捨ててよいか確かめてから `--force` |
| この表の後に、新しい表（…）が作られています | 古い表で push しようとした。最後の表を貼り直し、その表への「OK」をもらってから、その実行フォルダで push する |
| 競合: 下書きを開いた後に、Engage 側で本文が変更されています | 誰かが画面で直した。どちらを残すかユーザーに確かめる |
| tdx の dry-run の結果が想定と違います | 同じ名前のテンプレートが複数ある、名前が変わった等。`tdx engage templates` で確かめる |
| 認証エラー（401 など） | Settings → Add Account / Re-authenticate へ案内する。`tdx auth status` の結果を見せてもらう |
| この下書きはブロック型です。HTML 型のエディタの保存ファイルは取り込めません | 古い editor.html で作った保存ファイル。`editor --draft` で作り直したエディタで直し、もう一度「push 用にコピー」して貼ってもらう |
| 下書きの HTML・テキスト版が design.json から作ったものと一致しません | AI が design.json を直した後に `editor --draft` をしていない。実行してから plan する |
| Beefree を転用したのに、空の雛形（BRAND／見出しを入力）や HTML ソースのエディタが開く | 配置が古い（`setup_workspace.py --check-only` が `ok: false`）か、`reuse` を使わずに手作業で組んだ（`design.json` を `work/` に置いた等）。最新版に差し替え、`--inspect` → `reuse`（別名、名前省略可）で作り直す。前の下書きは消さない |
| `beefree_to_design.py` が「work/ folder」と言って止まる | `design.json` の出力先に `work/` を指定した。手で出力先を指定せず、`reuse` を使う |
| `check_email.py` が「独立に確認された配信停止 URL が必要」と言う | 配信停止 URL を利用者に確認してもらい、`--unsubscribe-marker` で渡す。確認できないなら登録しない |

詳しい仕組みと安全装置は [エディタの仕組み](editor-spec.md)、AI Studio での入れ方と使い方は [AI Studio](editor-ai-studio.md)、ブロック型の項目は [ブロック型の設計データ](editor-blocks.md) を参照する。

## 再生成・作り直し（削除しない）

続きの編集は `editor --base "$CASE_DIR" --draft <slug>`。下書きの型は変わらない。HTML型で作られた古い転用（今の既定より前の版で作られたもの）を新しい変換で作り直すなら、`reuse` を別名（名前省略なら自動連番）で実行し、元の下書き・runs・historyは残す。`reuse --force` は上書きしない。

白紙の `new --force` は既存の未push編集を置き換えるので、内容を説明して明示了承を得た場合だけ使う。runsがないことだけを理由に下書きを削除しない。

CSSの `}}` はLiquidではない。HTMLのstyle/script/コメントはLiquid検査から除外する（元HTMLは変更しない）。本文・属性・TXTの本物の差し込み不整合は引き続き検知する。
