# 既存メールの取得とBeefree移行

## 移行の意味

Beefree転用は2方式。どちらも元を変更せず別名で作る。

1. **ブロック型への近似変換（既定）**: beefreeJsonの行・列・モジュールを `beefree_to_design.py` でdesign.jsonへ移す。文・画像・ボタン等の内容を入れて編集できる。部分的な色・サイズ・列の横並び・幅の完全な再現はしない。
2. **完成HTMLのブロック変換（構造がない場合・grapesjs）**: htmlTemplateを別名の変換待ちとして取り込み、AIが読んで `design.json` を書き、`blockize` でブロック型にする（[完成HTMLのブロック変換](html-to-blocks.md)）。HTML型のまま進めるのは `--mode html` を明示されたときだけ。構造も完成HTMLもない場合のみエクスポートを依頼する。

取得直後は `python3 -I "$SKILL_DIR/scripts/beefree_to_design.py" "$CASE_DIR/source/response.json" --inspect` で判定する。独自コードでsubject/preheader/htmlという存在しないフィールドを読まない。beefreeJsonのdictのキー数や文字数だけで中身なしとしない。正しいテンプレートフィールドと行・モジュールを確認する。

`reuse` がこの判定と変換を自動実行する。`--mode html` の明示時だけ構造があっても保存済みHTMLを使う。両方式とも `beefreeJson` 自体はwork/や配信定義に入れず、変換入力としてsource/だけに保持する。

Beefree SDKの利用可否と、APIに保存されたHTMLを読めるかどうかは別問題である。ビジュアルエディタが使えなくても、保存済みHTMLが残っていれば流用を試みられる。API取得権限と対象フィールドの有無は必ず確認する。

## 1. URLの解釈と接続先の確認

```bash
python3 -I "$SKILL_DIR/scripts/extract_email.py" parse-url "$SOURCE_URL"
```

対応形は`https://console-next.<site>.treasuredata.com/app/es/<workspace_uuid>/<route>/<message_uuid>`。

| route | 読み取りコマンドのヒント |
|---|---|
| `em` | `tdx engage template show` |
| `aoc` | `tdx engage always-on-campaign show` |
| `ooc` | `tdx engage campaign show` |

`route_hint`はルートから推測したヒントにすぎず、リソース種別を保証しない。実際の`.data.type`と、workspaceへの所属を照合する。未知のルートは停止し、名前やIDを読み取り一覧で解決する。URLのquery・fragmentは識別情報として扱わない。

`tdx status`で現在の接続先を確認する。サイトが一致しなければ停止する。`--site`、`--profile`の切り替え、別アカウントの資格情報で継続しない。

## 2. fullレスポンスを取得する

`CASE_DIR/source/`の新規フォルダに保存する。既存ファイルは上書きしない。

```bash
tdx engage template show "TEMPLATE_ID" --workspace "WS" --full --json 2>/dev/null > "$CASE_DIR/source/response.json"
```

- `--full --json`の出力は**1件の配列**（`[ {...} ]`）として返ることを確認済み。`extract_email.py`はこの形を受け付ける。複数件、ラッパー付き、一覧形式は拒否される。
- 進捗行はstderrに出るため、`2>/dev/null`を付けてJSONだけを保存する。
- Always-Onの場合は`tdx engage always-on-campaign show "CAMPAIGN_ID" --workspace "WS" --full --json 2>/dev/null`を使う。
- One-Offが依頼された場合は`tdx engage campaign show`を使い、実レスポンスを確認する。
- 任意のネストを再帰的に探索して最初のHTMLを採用しない。
- 元の件名、preheader、変数定義、TXT、editorType、workspaceを、取得したfullレスポンスから確認する。
- 401/403は認証・権限の問題として停止する。404は種別・workspace・IDを読み取りで照合する。401を404として扱い、別APIを試すことはしない。

## 3. HTMLを抽出する

```bash
# テンプレート（既定の出力先は新しいファイル）
python3 -I "$SKILL_DIR/scripts/extract_email.py" extract "$CASE_DIR/source/response.json" \
  --kind template --output "$CASE_DIR/source/source.html"
# Always-On等の場合は --kind campaign
```

- 抽出はネットワーク接続も登録も認証情報の読み取りもしない。出力ファイルが既にあれば失敗する。
- HTMLが複数候補にある場合、`auto`は拒否する。`--kind`を指定する。選んだパスが空なら、別パスへ黙ってフォールバックしない。

## 4. 下書きを作る（draft）

```bash
python3 -I "$SKILL_DIR/scripts/extract_email.py" draft "$CASE_DIR/source/response.json" \
  --output-dir "$CASE_DIR/draft" --name "新しいテンプレート名" --workspace "WS"
```

`draft`は次を行う。

- `email.yaml`を`editor_type: grapesjs`で作る。`name`は`--name`、`workspace`は`--workspace`。
- `email.html`を元HTMLとバイト単位で同一にする（SHA-256で確認）。
- `email.txt`、`subject.txt`、`preheader.txt`を元の内容から作る。
- `draft-report.json`に元ID、警告、ファイル一覧、HTMLのSHA-256を書く。

次の場合は拒否する。

- `--name`が元のテンプレート名と同じ（同名pushは元を更新してしまうため）。
- resourceの種類が`emailTemplates`でない（campaignは対応づけを確認してから別途扱う）。
- 出力先が空でない既存フォルダ。

警告の代表例（確認済み）。

- 元の`templateVariables`の`previewValue`が`First name`などの表示ラベルで、`{{profile.*}}`ではない。`draft`は`{{profile.<name>}}`に揃えるが、親セグメントに本当にその列があるかは`tdx ps desc`で確認する。
- 既定値（`defaultValue`）が空。非NULL率が100%未満なら設定が必要。
- 変数が宣言されているが本文で使われていない。不要なら削除を検討する。
- 件名の前後に空白がある。意図しなければ削除する。

## 5. 改行とエスケープの扱い

| API応答ファイルの状態 | 処理 |
|---|---|
| JSON文字列内の通常の`\n`、`\r\n`、`\"` | `json.loads`の1回で実改行・引用符に戻る。追加のdecodeは不要 |
| 復元後のHTMLに実CRLF/CRがある | LFへ統一する |
| HTMLフィールド自体にもう1層JSON文字列がある | 実データで確認できた場合だけ`--unwrap-html-json`を指定する |
| HTMLに文字通りの`\\n`が残る | 前後の文脈を調べる。整形用の空白テキストノードだけなら次のオプションを使う |
| 本文・URL・CSSの内部にリテラル改行が残る | 自動一括変換しない。意図を確認し、その箇所だけ修正して差分をレビューする |

```bash
python3 -I "$SKILL_DIR/scripts/extract_email.py" extract "$CASE_DIR/source/response.json" \
  --kind template --normalize-formatting-newlines --output "$CASE_DIR/source/source-normalized.html"
```

`--normalize-formatting-newlines`は、空白と改行エスケープだけからなるテキストノードだけを変換する。属性、コメント、script/style/pre/textarea内は触らない。`unicode_escape`や全体の`html.unescape`は使わない。`\\n`の一括置換だけで移行完了と判定しない。

## 6. 新しいHTML型へ再構成する

1. 抽出したHTMLを確認し、空の表示・壊れた画像・文字化けがないか見る。未検証の外部リソースを無差別に取得しない。
2. 元デザインを維持する部分と改稿する部分を分け、HTMLとTXTを作る。
3. 新規YAMLには許可された項目だけを使う。`type: template`、新しい名前、確認済みworkspace、`editor_type: grapesjs`。
4. 元の`id`、キャンペーンID、配信状態、オーディエンス、送信者ID、スケジュール、Journey参照、beefreeJson自体は持ち込まない（変換入力にだけ使う）。

### 実際の移行で確認された挙動（デモ1件、2026-12-02）

登録後に再取得して比較した結果。**2026年12月のリリースでHTMLエディタのサニタイズは停止したため、下の「除去されたもの」「補完されたもの」は今は起きない想定**（`<style>`・`@media`・コメントは残る。HTMLとCSSの分離、一部のタグ名の変更はありうる）。登録後の`compare`で実際の差を確かめる。

- **維持されたもの**: 本文テキスト、リンク（17件）、画像（9件、src・alt・width・height）、件名、preheader、TXT、変数定義。
- **除去されたもの**: `<style>`ブロック（1件→0件）、HTMLコメント（Outlookの条件分岐コメントを含む23件→0件）。
- **補完されたもの**: `tbody`（17→63）。
- **残ったもの**: モバイルメニュー用の`<input type="checkbox">`。「HTMLエディタの保存で除去される」とは言えない。
- **未確認**: styleブロックの内容がインライン化されたか。

### サニタイズで消えたスマホ用 CSS を戻す（2026-12-16）

2026-12 のリリースより前に登録・コピーしたテンプレートでは、Beefree の `<style>`（`@media (max-width:520px)` の `.row-content{width:100%}`・`.stack .column` の縦積み・`mobile_hide` / `desktop_hide`・行ごとのスマホ用の文字サイズや余白）が欠落している場合がある。class（`row-content`・`row-4` など）だけが残ると、スマホでも帯の固定幅・列の横並び・PC 用の文字サイズが適用され、背景や折り返しが崩れる。すべての旧テンプレートが該当するわけではないため、以下のチェックで確認してから修復する。

- 検出: エディタ・plan（`beefree-mobile-css` の要修正）、`check_email.py`、`reuse` の警告。
- 直し方: 元の Beefree テンプレート（`editorType: beefree`）を `template show --full --json` で取得し、その `<style>` を戻す。チャットで帯の幅や文字サイズを 1 か所ずつ直さない。

```bash
python3 -I "$SKILL_DIR/scripts/restore_beefree_css.py" "<直す HTML>" --check
python3 -I "$SKILL_DIR/scripts/restore_beefree_css.py" "<直す HTML>" --from "$CASE_DIR/source/<元の Beefree>.json" --output "<直す HTML>"
```

- HTML 型の下書きなら `<直す HTML>` は `mail-edit/<下書き名>/work/<名前>.html`（経路Aは `draft/email.html`）。直したら `editor --draft` で作り直す。`--output` に同じパスを渡したときだけ上書きする。
- 元の Beefree が見つからないときだけ `--generic`（Beefree 共通の指定だけを、本文の横幅（`.row-content` の width）+ 20px で切り替わる形で入れる。行ごとの文字サイズ・余白は戻らないので、テスト送信で確かめる）。
- 出力の `warnings` に「元の CSS が指す class の一部が無い」と出たら、行を足した・消した後の HTML。該当の行の見た目を確かめる。「行の並び」「列やブロックの並び」が違うと出たときも、行番号で決まる指定が別の行に当たることがあるので、同じように確かめる。
- 「スマホ用の CSS がある」とみなすのは、幅の狭い画面向けの `@media` の中に `.row-content` の指定があるときだけ。Outlook 用のコメント・CSS のコメント・印刷用の中にあるものは数えない。

したがって、Outlook向けの装飾とモバイルメニューの動作は、登録後に**別途確認が必要**。HTMLの表示再現とHTMLエディタでの編集可能性も別々に確認する。

## 7. CLIがないAI Studio等への配布

本Skillは特定のMCPサーバーやlocalhostの資格情報APIを前提にしない。利用可能なEngageの読み取り・テンプレート作成ツールを発見し、スキーマを読んで、同じ取得・承認・新規作成・照合の境界を守る。エンドポイント名や認証headerを推測しない。

該当ツールや認証がなければ、HTML/YAML/TXTの作成と手動インポートの案内までにとどめる。「API登録済み」「AI Studioで動作検証済み」とは報告しない。
