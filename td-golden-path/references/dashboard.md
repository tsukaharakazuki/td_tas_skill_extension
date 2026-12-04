# ダッシュボード表示契約 v1

状態: 設計。`examples/dashboard-design.html` は架空データの動作モック。実データ接続・TD実機QA・定期更新は未実装。
物理列は [データ契約](data-contract.md) を正とし、以下の表示APIへアダプタで変換する。

## 1. 3タブと操作

1. **全体像**: 全有効注文→Web接続→経路分類可能、3購入分類、単品／比較回遊、流入別、代表経路。
2. **商品のつながり**: 関心×購入の行列、閲覧→購入ペア、購入併買。各母集団を分離して表示。
3. **新規・既存**: 購入時点のnew/existing/unknown。区分ごとの接続・分類カバー率も表示。

QAはタブ外に常設。F転換・クラスタ／施策は依頼時の別レポートとしタブを増やさない。
モックの操作は3タブと購入前7/30日の切替のみ。動かない検索・ダウンロード・公開ボタンを置かない。
本番フィルタは購入期間・流入・顧客区分・商品粒度を中心にするが、正しい分母を再計算できるものだけ実装する。

## 2. メタ情報

`report_meta`:

- schema_version、run_id、generated_at、data_as_of、purchase_start、purchase_end、timezone。
- input_mode、purchase_source_label、count_unit=order/observed_cv、product_grain。
- customer_history_note、history_start、customer_history_available。
- validation_level=synthetic/td_small_range/td_production_like、mock=true/false。

全データは1つのpublished runに固定する。モックは全画面に「架空データ・実データ未接続」と表示する。
7/30日は購入対象期間の切替ではなく、各注文の購入前参照期間。注文コホートを固定し、両期間を合算しない。

## 3. 独立した2つの品質軸

### 経路分類（window依存）

| 表示キー | 定義 |
| --- | --- |
| total_orders | 全有効注文／観測CV |
| linked_orders | 当該windowで購入前Webを接続できた対象 |
| classifiable_orders | 関心が確定し、購入商品が完全で3群に分類できる対象 |
| unclassified_orders | 全対象-classifiable |
| unlinked_orders | 全対象-linked |
| linked_information_unknown | 接続済みだが必須情報不明、という排他的な主理由群 |
| linked_path_incomplete | 接続済みで経路・順序・商品の部分欠損等により分類できない主理由群 |

```text
total_orders = linked_orders + unlinked_orders
linked_orders = classifiable_orders + linked_information_unknown + linked_path_incomplete
classifiable_orders = interest_only + interest_plus_other + other_only
```

後二つの主理由群は表示用の集約。data-contractの複数品質フラグを重複加算せず、優先順位を持つunclassified_reasonから集計する。

### 購入バスケット品質（window非依存）

```text
total_orders = purchase_complete_orders + purchase_partial_orders + purchase_unknown_orders
```

購入商品の完全性は、Web参照期間を延ばしても変わらない。
一方、購入が完全でも最初の関心が不明なら経路3群には分類できない。この2軸を同じ「商品不明率」にまとめない。
分母0の割合はNULL→「—」。unknownをゼロ・非購入・他商品購入として扱わない。

## 4. データセット

### window_summary / source_summary / customer_summary

キーはrun_id、window_daysと表示軸。上記の経路件数、3分類、single_product_orders/multi_product_ordersを持つ。
回遊2群の表示分母はclassifiable_ordersにそろえる。全体の閲覧取得率は別に示す。
顧客区分はnew/existing/unknown、比較割合は各区分のclassifiable_ordersが分母。
接続率・分類カバー率はtotal_ordersを分母にし、接続内割合を出す場合は別ラベル。

注文数と注文金額は排他的summaryから加算できる。unique_customersは非加算で、明細行の人数をSUMしない。
モックは誤解を避けて金額・人数を表示しない。

### path_summary

流入、着地ラベル、着地商品、最初の商品、interest_basis、単品／複数、購入商品集合、注文数。
モックは着地の種別と関心根拠だけの簡略形。上位5経路は同じ表示パターンを集約してから選び、残余件数を併記。
本番では期間外の着地参考情報と、期間内の関心を区別する。

### interest_purchase_matrix

母集団はclassifiable_orders。1注文の同一商品を重複排除。複数購入は複数セルへ入り、セル合計は注文総数を超える。
件数を常時表示し、色だけで表現しない。セルへ注文売上を重複計上しない。

### view_purchase_pairs

母集団は、Web接続＋正の既知商品閲覧＋完全な購入バスケットの注文。
関心の最初の順序が曖昧でも、閲覧商品集合が確定できる注文は入るためclassifiable_ordersと異なる場合がある。

キー: viewed_product、purchased_product。値: pair_orders、antecedent_orders、consequent_orders、universe_orders、support、confidence、lift、low_support。
式は [分析仕様](analysis.md) に従う。A→Aを含む9ペアをモックで表示。
「購入済み注文内の関連であり、閲覧者全体のCVRではない」と注記する。

### copurchase_pairs

母集団はpurchase_complete_orders。Web未接続も含み、window_days=0。7/30日切替で変わらない。
A<Bの正規順1組。支持率・liftは対称。confidenceを出す場合は方向を示す。モックはconfidenceを省略。
3商品は3組に入るのでペアを合算しない。閲覧→購入と分母が違うため直接優劣比較しない。

### qa_results

check_id、status=pass/warning/fail/not_run、actual、expected、reason。
全注文保持・分類和・回遊分類・顧客区分・購入完全性・ペア母数を検査する。
実データのPK、元購買との件数金額、JOIN増幅、取消訂正、日時境界、履歴はTD検証が必要。
合成PASSをTD本番QA成功と表示しない。hard failのrunで本番HTMLを更新しない。

## 5. モック数値

対象購入期間は架空の [2026-11-01,2026-12-01) JST。集約ケースから毎回再計算し、個人や注文IDを使わない。

| 指標 | 7日 | 30日 |
| --- | ---: | ---: |
| total_orders | 1,000 | 1,000 |
| linked_orders | 800 | 900 |
| classifiable_orders | 700 | 840 |
| linked_information_unknown | 40 | 20 |
| linked_path_incomplete | 60 | 40 |
| unlinked_orders | 200 | 100 |
| interest_only / interest_plus_other / other_only | 340 / 190 / 170 | 450 / 230 / 160 |
| single_product / multi_product（分類可能内） | 340 / 360 | 220 / 620 |
| view_purchaseの母集団 | 760 | 840 |
| purchase_complete_orders | 940 | 940 |
| purchase_partial / purchase_unknown | 40 / 20 | 40 / 20 |
| new / existing / unknownの全注文 | 410 / 510 / 80 | 410 / 510 / 80 |

モックだけの低支持件数表示は50件未満。設定初期案20件とは異なるデモ値であり、本番はconfigを使う。
7日でのpath_incomplete60は、関心順序等も含む経路分類の欠損。購入partial40と同義ではない。

## 6. 表示・安全・ブランド

公式 `td-tas-dashboard-template/template.html` を出発点にする。公式SVG、:root、--tas-*、Google Fonts、Prepared by Treasure Dataを保持する。
外部JS・分析タグ・fetch・TD API keyなし。外部リソースはGoogle Fontsのみ。生成帰属はTreasure Work。
実績版のHTMLには集計値だけを埋め、個人・Cookie・会員・注文IDや生URLの任意queryを含めない。
埋め込み文字列をescapeし、JSONの `<` 等も安全に符号化する。集計項目の名称でも外部入力をそのままHTML化しない。
デスクトップと390px、タブのキーボード操作、表のスクロール、console errorを確認する。
WF成功とHTML更新は別。生成・QAに失敗したら前回HTMLを残す。外部公開は別承認。

作成: Treasure Work
