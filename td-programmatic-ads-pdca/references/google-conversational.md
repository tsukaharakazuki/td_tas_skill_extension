# Google会話属性 / AI検索向けの商品情報

確認日: 2026-12-23。利用時にも最新公式仕様・取込方式・実アカウントの対応を再確認する。

指定ページの対象は **会話属性（conversational attributes）**。Google検索のAIモード等への理解を助ける任意の商品情報であり、AI Overviewsへの掲載、AIインデックス登録、SEO順位・広告効果の保証ではない。新しい `AIO` 配信先enumを作らない。

- [全体説明](https://support.google.com/merchants/answer/17085370?hl=ja)
- 各属性仕様はすべての国を対象とするが、AI掲載面が全世界で提供されるという意味ではない。
- 補助データソースを推奨。メインデータソース / Merchant APIも可。既存商品の承認状況には影響しないと説明されている。
- `description`、`product_highlight`、`product_detail` と同じ情報を重ねる必要はない。すべての任意属性を埋めることを目標にしない。

## 6属性と生成の根拠

| フィード列名 | 生成・付与方法 | 現行仕様と検証 |
|---|---|---|
| `question_and_answer` | 商品説明・仕様の事実をAIでQ&A候補に変換。根拠箇所を保存 | question / answerの繰返しgroup。各1,000文字まで、30組まで、合計10,000文字まで。価格・日付など時間依存の主張を入れない |
| `document_link` | 原本にある公式PDFのURLだけを抽出。URLをAIに作らせない | 5件まで、URL各2,000文字、http/https、公開・crawl可・非期限付き、PDFのみ・50MB以下、共有権利が必要。カンマは%2C |
| `related_product` | 商品マスタの互換関係、セット関係、実購買の併買を根拠に候補作成。人が関係種別を確認 | 30件まで。relationship_type / identifier_type / identifierの順。識別子は文字列、英数字・underscore・dash。存在しないIDを出さない |
| `item_group_title` | 同じitem_group_idに共通する商品名を候補化。SKU固有のsize/colorを誤って共通化しない | 1〜150文字、非繰返し。同一groupで共通。SKU個別titleの代替ではない |
| `variant_option` | 承認済み商品属性からname/valueを構成。サイズ等の既存列を削らない | 30件まで、name/value各250文字。同じgroupで名前集合を揃え、値の組合せを一意にする。LPと一致 |
| `popularity_rank` | 合意した最近の販売実績・比較母集団からSQLで計算。LLMで値を推測しない | 0.0〜100.0、小数1桁まで、%記号なし。大きいほど人気。社内の0/1優先フラグとは別 |

`related_product.relationship_type` の許可値は `part_of_set` / `required_part` / `often_bought_with` / `substitute` / `different_brand` / `accessory`。identifier_typeは `gtin` / `id`。自由文を追加enumにしない。併買は同一注文の重複排除、母数、support、confidence、期間を確認し、カテゴリ上の互換性まで推論しない。

### popularity_rankの注意

[公式仕様](https://support.google.com/merchants/answer/17085297?hl=en)は "The higher the value, the better performing your product is compared to other products you're selling." と説明し、最近の販売数量と同じ大分類内の比較を勧める。一方、計算式、percentile定義、固定観測期間、売上シェアの式は指定していない。

したがって「1位=1」や「売上構成比×100」と断定しない。カテゴリ内の最近の販売数量percentileを採用するなら **顧客が承認した独自算定** と明示し、母集団・期間・同点・1商品だけの場合・ゼロ販売・丸めを内部メタデータへ保存する。仕様のいうinventoryを在庫個数の構成比と解釈しない。情報不足ならNULLにする。

## 内部形式と出力形式を分ける

TDでは配列 / JSONまたは候補子表で構造を保持する。最終serializerでTSV / XML / Merchant API用に変換する。コロン・カンマの単純連結や、JSONの文字列をそのままTSVへ流す方法は使わない。

### TSV

正式なsnake_case見出しを使う。以下は **セル内の例** であり、矢印をファイルへ書かない。

```
question_and_answer → "Bluetoothに対応していますか？":"Bluetoothに対応しています。"
document_link → https://example.com/manual.pdf
related_product → accessory:id:SKU-2
item_group_title → オーガニックコットンTシャツ
variant_option → size:XL,color:navy
popularity_rank → 95.5
```

Q&Aのsub-valueは引用し、内部の引用符を二重にする。複数entryのカンマ・コロン、tab、改行、日本語を含むfixtureを作り、公式テンプレートと実取込previewで照合する。Sheets用backslash escapingをTSVへ流用しない。複数entryは対応するcomma区切りまたは仕様で許される同名ヘッダー繰返しを使う。一般のCSV writerだけでGoogle複合属性のescapeが完了するとみなさない。

### XML

通常のGoogle namespaceの下にentry単位で要素を繰返す。XML writerでescapeする。

```xml
<g:question_and_answer><g:question>Bluetoothに対応していますか？</g:question><g:answer>Bluetoothに対応しています。</g:answer></g:question_and_answer>
<g:related_product><g:relationship_type>accessory</g:relationship_type><g:identifier_type>id</g:identifier_type><g:identifier>SKU-2</g:identifier></g:related_product>
<g:variant_option><g:name>size</g:name><g:value>XL</g:value></g:variant_option>
```

これは断片。単独の完全なXMLファイルではない。

### Merchant API v1

[ProductAttributes](https://developers.google.com/merchant/api/reference/rest/products_v1/ProductAttributes) と [ProductInput](https://developers.google.com/merchant/api/reference/rest/products_v1/accounts.productInputs) を都度確認する。2026-12-23のschemaには6属性がある。snake_caseを機械的にcamelCase化せず、フィールド名・enumの実定義に合わせる。

次は **属性部分だけ** であり、完全なinsert requestや実行コードではない。

```json
{
  "productAttributes": {
    "questionsAndAnswers": [{"question": "Bluetoothに対応していますか？", "answer": "Bluetoothに対応しています。"}],
    "documentLinks": ["https://example.com/manual.pdf"],
    "relatedProducts": [{"relationshipType": "ACCESSORY", "idType": "ID", "id": "SKU-2"}],
    "itemGroupTitle": "オーガニックコットンTシャツ",
    "variantOptions": [{"name": "size", "value": "XL"}],
    "popularityRank": 95.5
  }
}
```

APIの関連商品は `relationshipType` / `idType` / `id`。`identifierType` / `identifier` ではない。API enumは `ACCESSORY` 等と `ID` / `GTIN` の大文字。TSVのcolon文字列をAPIへ送らない。

補助データソースとの照合は商品idだけでなく、利用する取込方式の市場・言語・feed label等のID条件も確認する。承認なしに補助ソースや商品APIを作成・更新しない。

## AI生成title / descriptionは別の仕様

`structured_title` / `structured_description` は6会話属性には含まれず、title / descriptionの生成元を示す属性。AIで本文を新しく作る・編集する場合にのみ最新仕様を確認する。原本title / descriptionを維持する今回の既定動作では、勝手に生成しない。

生成AIの本文を送る場合はfeedでは `digital_source_type=trained_algorithmic_media` と `content`、APIでは `digitalSourceType=TRAINED_ALGORITHMIC_MEDIA`。titleは1〜150、descriptionは1〜5,000文字。同じ生成文を通常title / descriptionにも重ねて送ると通常属性が優先されるため、生成元表示を無効化しないよう送信列を設計する。

## 出典

- [Q&A](https://support.google.com/merchants/answer/17085211?hl=en)
- [PDFリンク](https://support.google.com/merchants/answer/17084656?hl=en)
- [関連商品](https://support.google.com/merchants/answer/17085213?hl=en)
- [商品グループ名](https://support.google.com/merchants/answer/17085146?hl=en)
- [バリエーション](https://support.google.com/merchants/answer/17085214?hl=en)
- [人気度](https://support.google.com/merchants/answer/17085297?hl=en)
- [title / structured_title](https://support.google.com/merchants/answer/6324415?hl=en)
- [description / structured_description](https://support.google.com/merchants/answer/6324468?hl=en)
- [公式TSVテンプレート](https://merchants.google.com/files/feeds/tsv_feed_template_conversational_attributes.zip)
- [Sheets区切りの説明](https://support.google.com/merchants/answer/12158053)
