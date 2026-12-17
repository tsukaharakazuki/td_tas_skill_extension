# テンプレート定義とQA

## 最小構成

```yaml
type: template
name: REPLACE_NEW_TEMPLATE_NAME
workspace: REPLACE_WORKSPACE_NAME
editor_type: grapesjs
subject: REPLACE_SUBJECT
preheader: REPLACE_PREHEADER
html_file: email.html
plaintext_file: email.txt
variables: []
```

`REPLACE_*`は下書き用であり、そのまま登録してはいけない。パスはYAMLからの相対パス。`subject.txt`と`preheader.txt`をQAに使うときは、YAMLの値と完全に一致させる。preheaderは最大220文字。送信者・オーディエンス・スケジュールはテンプレートに含めない。

`workspace:`は情報として残すが、`push`には`--workspace`が別途必要（確認済み）。

新規では`id`などのサーバーIDを含めない。同名pushは既存を更新するため、新しい名前にし、対象workspaceで同名がないことを`show`で確認する。

`draft`サブコマンドは元テンプレートから、この形式のYAMLを生成する。手で書くより`draft`を使う。

## 差し込み変数

1. `tdx engage workspace show "WORKSPACE" --full --json 2>/dev/null`で適用可能な親セグメントを確認する。
2. 使う親セグメントが決まったら`tdx ps desc "PARENT_SEGMENT" -o`で列と非NULL率を確認する。別の親セグメントの同名列で代用しない。
3. HTML・件名・preheader・TXTで使うprofile属性をすべて宣言する。

```yaml
variables:
  - name: first_name
    display_name: お名前
    preview_value: "{{profile.first_name}}"
    default_value: お客様
```

上の例は列が存在し、既定値が承認された場合の形式。変数名の例として使っただけで、`first_name`が常に存在する保証はない。

- **Beefreeの`templateVariables`は、そのまま使わない。** `previewValue`が`First name`などの表示ラベルで、既定値が空のことが多い（確認済み）。`draft`は`preview_value`を`{{profile.<name>}}`に揃え、既定値の空を警告する。
- 非NULL率100%未満なら、意味の通る`default_value`またはNULL分岐を用意する。率が不明なら100%とみなさない。
- 変数が親セグメントに存在しない場合は、削除か別の列への置き換えを提案し、承認を得る。
- `preview_value`は`"{{profile.<列名>}}"`の形式。`{{sender.email}}`は特殊でprofile変数として宣言しない。
- Liquidの`{{ ... }}`、`{% if ... %}`、フィルターは文字列のまま維持する。ローカルでLiquidを展開させない。
- 制御タグ内の属性、ブラケット記法、動的URLは人手で確認する。静的スクリプトはLiquidの構文や実行結果を保証しない。
- 別workspaceへ流用するときは、親セグメント・属性・配信停止URLの適用範囲を再確認する。

## メール用HTML

- 原則として600〜640px程度の中央コンテナ、テーブルレイアウト、インラインCSS、モバイルで収まる画像を使う。
- UTF-8とviewportを宣言する。重要情報を画像だけに埋め込まない。画像にはサイズとaltを指定する。
- 相対URL、ローカルファイル、data URI、JavaScript、iframe、フォーム、外部JS/CSSは使わない。
- 画像は、承認済みのURL、または[DAM画像](dam-images.md)の手順でアップロードして取得したURLを使う。DAMの一覧は読み取りで絞り込む。移動・削除・上書き（`replace`）はしない。
- [2026年12月のリリース](https://docs.treasure.ai/release-notes/2026/december-2026-release-note)以降、HTMLエディタはインポート・プレビュー・編集・保存のときにHTMLをサニタイズしない（`<style>`・`@media`・class指定・コメント・`data-*`は残る）。インポート時にHTMLとCSSが分けられることと、一部のタグ名が変わることはある。配信前に利用者がテスト送信で表示を確かめる（このSkillから送信は行わない）。
- Beefree由来のモバイルメニュー用`<input>`などは残る。`check_email.py`はこれをエラーにする。除去はメールの内容・見た目を変えるため、承認を得て行う。
- 流用元のロゴ・文字色・CTA・フッターなど、維持する要素をレビューで明記する。Webページとしての見栄えよりメールクライアントでの互換性を優先する。

## TXT・リンク・配信停止

- 件名・CTA・日時・価格・特典条件・注意書き・発行元・配信停止をHTMLと対応させる。
- リンクはラベルと実URLをセットで記載する。`&amp;`などのHTMLエンティティは、TXTの文脈に応じて適切に復元する。HTML全体をunescapeしない。
- UTMは既存の設定を維持するのが既定。追加する場合は、source/medium/campaignと、キャンペーン側の自動付与の有無を確認する。同じリンクへの二重付与を避ける。
- **転用元テンプレートに入っている実URLの配信停止リンクは、有効なものとしてそのまま使う。** 毎回の確認・アラートは不要。
- **配信停止タグ名に万能の既定値はない。** 新規で入れるときは、元メールの機能するリンク、対象環境の公式設定、またはConsoleの「Unsubscribe Link / Unsubscribe Email」ブロックで確定する。推測したLiquidタグで代用しない。
- 元テンプレートの配信停止がサンプルURL（`example.com`など）の場合、それを**機能する配信停止として扱わない**。
- 配信停止にUTMを付けない。既存のトークン付きURLを別workspaceへ無条件に流用しない。
- TXT全文を利用者に提示する。画像の中身を読み取れなければ、不足として確認を依頼する。

## 静的チェック

```bash
python3 -I "$SKILL_DIR/scripts/check_email.py" "$CASE_DIR/draft/email.html" \
  --subject-file "$CASE_DIR/draft/subject.txt" \
  --plaintext "$CASE_DIR/draft/email.txt" \
  --preheader-file "$CASE_DIR/draft/preheader.txt" \
  --variable first_name
```

- `--variable`には、**YAMLで実際に宣言した名前だけ**を繰り返し渡す。変数がなければ省く。
- 配信停止は、HTML内の配信停止リンク（URL・リンクの文言・直前の文に「配信停止」などがあるもの）を自動で見つけ、出力の`unsubscribe_links`に出す。サンプル（`example.com`）・未入力（`https://`）は数えない。見つからないときだけエラーになる。
- `--unsubscribe-marker`は、文言の無いリンクなどで自動で見つからないとき、または特定のURL・タグがHTMLとTXTの両方にあることを必ず確かめたいときだけ渡す。
- preheaderを使わないなら`--preheader-file`を省く。
- エラーは、未確定のプレースホルダー、危険・未対応のHTML、未宣言のprofile変数、空の件名・TXT、欠落した配信停止など。
- 警告は、リンク集合の差、TXTに無い配信停止URL、動的URL、画像のalt、残存する改行エスケープなど。差が意図的かを人が確認する。
- これはサニタイザーではない。全CSSやHTML属性の安全性、完全なLiquid構文、到達性、実機の描画、法令適合は検証しない。
- 終了コード0だけで登録可とはしない。YAMLは`tdx engage template validate`で別途確認する。
- 未解決のエラーを残す場合は、[承認と登録](registration.md)の手順に従い、利用者が各項目を名指しで了承する。

## 表示・内容レビュー表

| 確認軸 | 合格条件 |
|---|---|
| PC・モバイル | 文字切れ・横スクロール・CTAや配信停止の欠落がない |
| 元メールとの比較 | ロゴ・配色・余白・主要構造の維持、または変更が意図どおり |
| 画像非表示 | 重要情報を読め、CTAの意味が分かる |
| 変数 | 通常値・NULL・長い日本語で破綻しない。未検証なら明記する |
| 件名・本文・TXT | 日付・価格・申込条件・CTAが一致 |
| URL | 遷移先、UTM、配信停止を人が確認する。トークン付きリンクを無断で開かない |
| 登録後 | 再取得して`compare`で照合する（[承認と登録](registration.md)） |
| 編集画面 | HTML型として開けるか。プレビューだけでは編集可能性は未確認 |

## エディタ下書き（経路B）への適用

経路Bの下書きにも、この文書の規則をそのまま適用する。
- 差し込み: 使う属性を `work/<名前>.yaml` の `variables:` に宣言する（エディタの新規下書きは `variables: []` で作られる）。親セグメントと列の確認は上の「差し込み変数」の手順による。
- 静的QA: `check_email.py` を承認の前に通す。件名・テキスト版を渡す（配信停止 URL はHTMLから自動で見つける）。手順は [エディタの手順 3](editor.md)。
- 画像: 承認済みの URL か、[DAM画像](dam-images.md)の手順で得た URL だけを使う。エディタの画像ブロックでも同じ。
