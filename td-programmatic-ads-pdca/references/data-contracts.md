# データ契約と商品分析

## 共通の粒度

`product_key` は合意した配信単位の一意キー。SKU、親商品、market、languageを混同しない。複合キーは列を残して一意性を検証する。IDを勝手に数値化せず、先頭ゼロを保持する。

標準の中間表は次の通り。名前は顧客環境に合わせて変更する。

| 表 | 粒度・役割 |
|---|---|
| `feed_base_snapshot` | as_of × product_key。原本の列を保持し、最新版をtie-breakを含む決定規則で選ぶ |
| `product_sales_daily` | sales_date × canonical product_key。返品・取消・値引きを反映した数量・純売上・注文件数 |
| `product_web_daily` | event_date × canonical product_key。閲覧、同意済みユニークCookie、商品閲覧session、カート等 |
| `product_ad_daily` | report_date × platform × account × campaign × market等を含むproduct_key × attribution定義。商品別の費用・配信指標 |
| `ad_search_term_daily` | platform/account × campaign × 必要時ad_group × date × search_term × segment。SKUは持たせない |
| `ad_campaign_daily` | platform/account × campaign × date × 全取得segment。商品/語句とは別の合計 |
| `ad_import_runs` | report_run_id、report、要求窓、期待/実件数、完全成功、query/API版、抽出時刻。空結果も保持 |
| `feed_states` / `feed_state_products` | 実際の配信値一式の不変版と商品明細 |
| `feed_applied_intervals` | scope × deploymentの確認済み/未確認適用区間。半開時刻。詳細はclosed-loop-measurement |
| `product_features` | as_of × product_key。販売・Web・鮮度・分析の特徴量。欠損理由・分母・根拠の件数も保持 |
| `product_scores` | as_of × product_key × policy_version。目的別score/priority/reason |
| `product_enrichment_candidates` | product_key × input_snapshot × input_revision × field × model/prompt/rule_version。AIの提案・出典・審査状況 |
| `product_enrichment_approved` | 上記候補の承認済み有効版。原本と照合できない候補は有効化しない |
| `feed_candidate` | as_of × product_key。原本をLEFT JOINで保持し、承認済み拡張と目的別フラグを付与 |
| `feed_export_allowlist` | 媒体仕様に合う明示的な列だけ。連続スコア・顧客ID・内部根拠を外へ出さない |

特徴量とスコアは同じas_of、タイムゾーン、集計終了時点を使う。履歴はas_ofまたはsnapshot IDで分離する。latestを破壊的に置換する前に、同じas_ofの検証済みcandidateがあることを確認する。

## JOIN前の確認

1. スキーマとマスク済みサンプルを読む。必要なら件数・NULL・重複・期間を読むSQLを提案する。`LIMIT`だけで集計の負荷が小さくなるとは言わない。
2. 元テーブルの履歴・再送を明細キーまたはevent IDで重複排除する。最新行選択は同時刻時の順序も定義する。
3. 商品対応マップを作り、キー別に1対1 / 多対1を確認する。URLベースのWeb対応はqueryやcanonical URLの規則、未一致率を記録する。
4. 購買、Web、広告を個別に商品粒度へ事前集約してからBASEへLEFT JOINする。購買明細と閲覧明細を直接JOINしない。
5. JOIN前後のBASE件数、キー重複、照合率、未一致・隔離件数、売上・数量の差を検証する。NULL商品キー同士を結び付けない。
6. 親商品売上をSKUへ反復配賦してから再合計しない。配賦が必要なら均等・在庫比例など合意した規則と元合計一致を検証する。

## 購買の定義

- 注文合計が各明細に反復する場合にSUMしない。単価×個数、明細合計、注文合計のどれかを特定する。注文合計は注文粒度へ一度戻す。
- 返品は返品日基準 / 元購入日への戻しを選び、負値・全返品・部分返品・取消をテストする。純売上の負値を元マートから消さず、スコア入力へのclampだけ別に定義する。
- 異通貨を足さない。為替がない場合は市場・通貨別の比較に分ける。税・送料・値引きの扱いも固定する。
- 観測終了はas_ofより前。遅延到着用の再集計日数、販売中・在庫あり日数、欠損日を記録する。

## Web特徴量

PVと商品閲覧は別。商品詳細view / items内product IDなど、合意したイベントだけを商品へ付与する。GA4互換itemsをUNNESTするときはイベント粒度のPVを重複集計しない。

`view_count`、商品閲覧session数、同意済みunique Cookie、cart_countなどを期間別に集約する。Cookie数を人数とは呼ばない。顧客IDのMAXによる連携等を勝手に導入しない。セッション定義・タイムゾーン・bot除外を固定する。

`purchase_per_view`は同じ期間・商品キー・計測範囲の分子分母で計算し、分母0はNULL。POS全店売上÷Web閲覧をWeb CVRとは呼ばない。

## 商品軸RFM

商品単位の `R=as_ofから直近購入までの日数`、`F=期間内の購入注文件数（または販売数量、どちらか明記）`、`M=期間内純売上（または粗利）` を算出する。Rは小さいほど最近。Rの履歴スキャン範囲が有限なら「期間内未購入」と「未販売」を区別する。

顧客RFMとは別物。顧客RFM層の構成を商品へ集約する場合も、会員連携率と顧客単位の重複排除、分母を示し、顧客IDを外部フィードへ含めない。

## 商品コホート

- **発売コホート**: 商品を発売週/月に分け、発売後N日までの累計純売上・販売数量・日販・閲覧を同じ経過日で比較する。新しいコホートの未経過期間はNULLにして右側打切りを明示する。
- **商品初回購入顧客コホート**: 顧客×商品で初回購入週/月を確定し、その後の同一商品 / 同一カテゴリ再購入率を定義する。初回判定に十分な履歴がなければ「観測期間内初回」と表示する。
- 発売日なしで初回観測日を使う場合は別の指標名にする。顧客キーなしでは再購入コホートを作らない。
- 新商品の販売ポテンシャルは類似カテゴリ・価格帯・発売経過日を揃えたproxyとして説明する。検証済み予測モデルがなければ購入確率と呼ばない。

## QAの停止条件

キー欠損・重複、行の増殖、型不整合、対象外市場の混在、未来日時、as_of不一致、照合率の合意下限割れ、売上合計の許容差超過、主要入力の更新遅延では候補の昇格を止める。照合率の下限を勝手に99%等へ固定せず、ヒアリングで合意する。
