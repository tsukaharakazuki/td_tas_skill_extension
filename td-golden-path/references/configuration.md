# 設定契約

## 1. ファイル

- 配布例: `templates/project/config/project.example.json`。
- 導入先の唯一の業務設定: `config/project.json`。
- 構造定義: `templates/project/config/config-schema.json`（JSON Schema draft 2020-12）。
- JSONは設定を機械検証しやすくするために採用。将来の初期化ツールがWF向けparams.ymlを生成する。JSONとYAMLを二重に手編集しない。

この版はdesignであり、params.yml・tdx.json・実行WFは未生成。設定例を直接TDへ送らない。

## 2. 項目群

| 設定 | 内容 | 実行前の扱い |
| --- | --- | --- |
| schema_version | 設定契約版、現在1 | 異なる版は止める |
| release_stage | design / implementation_ready | 現配布はdesign。値の書換だけでは実行可能にならない |
| project | slug、timezone、正規化DB、マートDB | profile/siteは含めない。2DBは別を標準 |
| source_mode | web_only / purchase_join | 排他的。別購買モードでWeb CVを注文に足さない |
| web | テーブル、日時、イベント・人物・sessionキー、URL、商品、CV | 単一ソース別名srcに対するHive式 |
| purchase | テーブル、入力形、日時、注文・明細・顧客・商品、金額、返品 | web_onlyならこの群は未使用。空表を余分に生む分岐を増やさない |
| product | 比較粒度、キー変換、マスタ | キー変換はidentity / mapping_table / adapter / unconfirmed。unconfirmedでは商品一致を確定しない |
| identity | 注文ID・会員IDの照合確認、セッション内補完 | 真の対応を確認してからフラグを変更する |
| history | 生涯履歴の確認、任意の過去注文累計 | 件数式があるだけで時点整合を保証しない |
| run | 初回／日次／再構築、対象日、7日洗い替え、7/30日参照 | nowではなく論理日付、publish既定false |
| qa | 低支持件数20件、カバー率警告50%等 | 初期値は例示。警告を無断でhard失敗へ変えない |
| optional_analysis | [1,2]/[4,5]、追跡90日、ML/activation無効 | 日次必須DAGへ入れない |

## 3. 式・列・日時

- `*_expr` と `*_condition` は顧客設定として確定したHive SQL式。クライアントから送られる任意文字列を実行するAPIにはしない。
- 入力アダプタのソース別名はsrc。例: `TD_TIME_PARSE(src.ordered_at, 'JST')`。
- Unixミリ秒なら秒への変換、日時文字列ならparseを明示する。数値だからepoch秒と決めつけない。
- `partition_time_role`: business_time / ingestion_time / other / unconfirmed。
- `snapshot_kind`: append_only / latest_snapshot / cdc / unconfirmed。
- 空・NULLの式は未提供能力として扱う。`__SET_ME__` は必須未確定で実行不可。
- 商品IDは列式、または商品詳細pathに対するcapture regexで取得する。URL regexのgroup1をIDにし、URLクエリの任意値を商品名にしない。
- 商品マスタ・変換表のスキーマが必要な場合は、一意な入力キー→比較キーの薄いアダプタを導入先で追加する。公開設定に顧客固有JOINを入れない。

## 4. 金額・返品

`purchase.order_amount_policy`:

- sum_line_amount: 税等を含む確認済み明細額を注文で合計。
- repeated_order_total: 各明細の注文合計が同じと検証できれば1回だけ採用。不一致なら停止。
- header_amount: ヘッダー1行にある金額。
- unavailable: 金額なし。件数分析のみで、金額指標を0表示しない。
- unconfirmed: 未確定。

`return_handling`: effective_snapshot / adapter_required / unconfirmed。
例のcurrency=JPYは例示値であり、導入先の実通貨を確認する。
`quantity_expr`が無い場合、数量が1と自動推定できると確認したときだけ明示的に1を設定する。

## 5. モード別必須確認

### 共通

実日時とtimezone、partitionの意味、page_view条件、有効条件、内部ホスト、出力先、ソースの読取可能期間。
Cookieがない入力は、安定した端末・セッション識別の代案を確定しない限り経路分析を開始しない。

### web_only

CV条件が必須。注文IDなしなら推定CV集約、商品配列なしなら商品比較不可。
商品配列はid/quantity/line_amount等の実JSON構造を確認してアダプタを作る。GA4と断定しない。

### purchase_join

実購買日時、注文キー、顧客キー、粒度、金額方針、取消・返品、最新状態を取得する方法。
顧客キーが無い注文は保持するが、注文ID等で接続できなければWeb経路はunknown。

## 6. 既定値の範囲

- refresh_days=7、analysis_days=90、lookback_days=[7,30]、session_timeout_seconds=1800。
- session_context_days=1は左境界の復元余地であり、真のセッション先頭が必ず復元できる保証ではない。
- followup_days=90は追加F転換分析の案。7/30日経路とは別。
- history_scope=all_availableは初回整形対象方針であり、無確認全表スキャンの許可ではない。
- run.publish=false、automatic_clustering=false、automatic_activation=false。
- lookback_daysの追加・延長は可能だが、影響する読取・保持・費用・画面を再検証する。
- cross_session_cookie_stitching=trueは初版標準では扱わない。時点整合が確認されたIDマッピングの別設計が必要。

## 7. 変更時の再構築

DB・ソース・日時・注文／商品／人物キー・返品・チャネル分類の意味が変わる場合は影響履歴を再構築する。
分析期間・表示閾値の変更だけなら、保持済み正規化データの範囲を確認してマート再作成で対応できる。
どの変更もconfig_digestとMEMORY.mdに理由を残す。

作成: Treasure Work
