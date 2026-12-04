# データ契約 v1 — 詳細設計

状態: 設計。以下は実装予定の列と契約で、作成済みTDテーブルの一覧ではない。

## 1. 3つの入力能力

| 能力 | 条件 | 表示・制約 |
| --- | --- | --- |
| CVのみ | Thanks等。注文ID・商品が不足 | 観測CVと接続可能な閲覧。商品一致・実注文Fは算出しない |
| Web購入明細あり | 安定した注文ID、purchase商品配列 | Web計測上の注文・商品分析。全購買の正確性は計測範囲に依存 |
| 別購買が正 | `purchase_join` と確定した有効注文・明細 | 全有効注文を保持。Web未接続でも注文を落とさない |

モードは `web_only` / `purchase_join` の2つ。能力は設定とQAから別途算出する。別購買モードでWeb CVを足さない。
Web購入IDの完全性・注文商品配列の完全性・人物履歴は別の能力である。
商品名だけで同一商品を確定しない。標準は正規化商品ID、必要なら確認済みの一意なカテゴリIDへ粒度を下げる。

## 2. 共通型とキー

- TD `time`: BIGINT、UTC epoch秒。画面日付・日次境界のみ設定timezoneで扱う。
- `event_time` / `purchase_time` とソースの `source_partition_time` / `source_updated_at` を別列にする。
- 金額: DECIMAL(18,2)を初期契約とし、ソース精度が異なる場合は導入時に再確定。通貨を混ぜてSUMしない。
- 数量: DECIMAL(18,6)。商品数は数量ではなくDISTINCT正規化商品キーの件数。
- キー: STRING。`browser_key`、`customer_key`、`order_key`、`product_key`は異なる名前空間。
- 注文キーは `source_namespace + raw_order_id` の衝突しない組。店舗・システムで注文IDが再利用されるなら名前空間を分ける。
- ハッシュ化する場合はキーの構成要素、JSON serialization、NULL表現、encoding、hash版を固定する。区切り文字の単純連結で作らない。
- NULL、空文字、文字列null/undefined、空白の扱いを列ごとに明示する。IDの先頭ゼロは残す。
- セッションキーはブラウザ名空間付き。会員IDをセッション化のpartitionに使って別端末を一つにしない。
- 全raw URLやリファラは個人情報を含み得る。正規化では分析用host/pathと許可されたUTMだけを保持し、任意query/fragmentは配布HTMLに出さない。

## 3. 正規化の永続テーブル（3つ）

### gp_web_events — 1イベント1行

PK: `event_key`。同一キーの訂正はsource_updated_at等の確定した優先順位で最新を採用する。

| 列 | 型 | 契約 |
| --- | --- | --- |
| time / event_time | BIGINT | 同じ実イベント時刻。parse失敗は隔離し、取り込み日時で代用しない |
| event_key | STRING | ソースevent ID優先。無い場合のfingerprintは推定重複排除と明示 |
| source_namespace | STRING | キー名前空間 |
| source_partition_time / source_updated_at | BIGINT | ソース時刻。無い場合NULL |
| browser_key / customer_key | STRING | browser必須が標準。customerはNULL可 |
| source_session_id | STRING | SDK等のsession ID。品質確認済みの場合だけ使用 |
| event_kind | STRING | page_view / purchase_signal。他イベントは初版の経路から除く |
| event_order | BIGINT | 同一ブラウザ内の実際の順序が証明できる値。NULL可 |
| page_host / page_path | STRING | 許可対象ドメイン。分析用の安全な正規化値 |
| product_key / category_key | STRING | 詳細ページ商品の識別。非商品ページはNULL |
| source / medium / campaign / channel | STRING | ルールで分類。内部PVで新流入を生成しない |
| channel_rule_version | STRING | 再現性のための分類版 |
| web_order_key | STRING | CVログにある正規化注文キー。NULL可 |
| identity_quality / product_mapping_status | STRING | direct/unknown/ambiguous、matched/unmapped/not_applicable等 |

生イベントIDがなく同秒の同じURLだけしかない場合、再送と正当な再閲覧を完全には区別できない。キーを捏造して正確と報告しない。
購入商品の配列・金額等は入力アダプタが注文テーブルへ変換する。全payloadをこの表に保存する必須要件はない。

### gp_orders — 1注文1行

PK: `order_key`。Web-onlyで注文IDがない場合は `cv:<surrogate>` とし `order_key_quality=estimated`。

| 列 | 型 | 契約 |
| --- | --- | --- |
| time / purchase_time | BIGINT | 実購入時刻。ソースtimeの意味を確認済みであること |
| order_key / source_namespace | STRING | 注文の同一性 |
| customer_key | STRING | 安定した購買者ID。ゲスト・不明はNULL可 |
| order_key_quality | STRING | exact / estimated |
| purchase_source | STRING | web / separate_purchase |
| order_amount / currency | DECIMAL / STRING | 注文金額は1回だけ保持。金額不明はNULL、ゼロで代用しない |
| order_status | STRING | effective。取消等は置換時に除外、監査件数はQAへ |
| purchase_completeness | STRING | complete / partial / unknown。商品配列と商品対応の欠損を含む |
| observed_order_index | BIGINT | 履歴内注文順序。マート作成時に再計算し、正規化時の固定列にはしない |
| history_complete_before_order | BOOLEAN | 生涯の有効注文履歴、または信頼できる事前累計が確認済み |
| source_updated_at / source_partition_time | BIGINT | 訂正・遅延検出の根拠 |

`observed_order_index` は論理的な派生値であり、正規化物理テーブルには持たせず一時的な注文履歴表で計算する。
履歴が不完全でも、信頼できる過去注文が見つかった注文は既存と判定できる。過去注文が見えないだけでは新規としない。

### gp_order_items — 1有効明細1行

PK: `order_key, line_key`。同一商品が別明細に2回現れることを許す。

| 列 | 型 | 契約 |
| --- | --- | --- |
| time / purchase_time | BIGINT | ヘッダーと同じ購入時刻。時刻訂正時には旧partitionも消す |
| order_key / line_key | STRING | 明細ID。ソースになければアダプタの安定生成規則が必要 |
| product_key / category_key | STRING | 変換後キー。対応不能はNULL＋unmapped |
| quantity | DECIMAL | 有効数量。返品・取消処理後の定義を確認 |
| line_amount | DECIMAL | 単価×数量、または確認済み明細額。繰返し注文合計を入れない |
| product_mapping_status | STRING | matched / unmapped |

商品集合同士の比較では `DISTINCT(order_key, product_key)` を使い、明細キーの重複排除と混同しない。
商品不明の明細が1つでもあれば、既知商品があっても原則partial。商品一致の3群へ確定分類しない。
注文ヘッダーしかなければitemsは空でよい。LEFT JOINで注文を残しcompleteness=unknownとする。
税・送料・ポイント・値引きによりSUM(line_amount)≠order_amountの場合は許容するが、差の業務定義を記録する。

## 4. 入力アダプタ

- `web_only`: CVログを注文へ、items配列等を明細へ変換。注文IDのある再送purchaseは同じ注文にする。
- 注文IDなし: 同一ブラウザ・同一セッション内のCVを最大30分の**最初のCVからの区間**でまとめる推定案。無限に連鎖する移動窓にしない。時間内に複数実注文があり得る制限を報告する。
- `purchase_join`: 購買ソースの最新有効レコードからヘッダーと明細を作る。Web CVは接続の証拠としてだけ使う。
- 入力はline_rows / order_rows / item_arrayの3形を受ける設計。header_and_linesの2テーブル構成は導入時の薄いアダプタで対応し、本体へ業務固有のJOINを広げない。
- 各形を標準の3テーブルへ落とした後は共通処理。アダプタSQLはHive、後段Trinoと分離する。
- 返品は「最新の有効明細・有効数量」に反映できるソースを標準とする。返品伝票だけで元注文へ戻せない場合は未対応ではなく要アダプタとし、売上を黙って計上しない。

## 5. ID接続

優先順位は、同一性を確認した注文ID照合 → 直接の会員ID一致 → 確認済みの同一セッション内補完。

1. 注文IDが双方で同じ名前空間・同じ意味であると確認した場合、CVと注文を1対1で対応させる。
2. customer_keyが記録されたイベントは、注文のcustomer_keyと直接対応させる。
3. 匿名イベントの同一セッション補完は、購入時点までに観測された会員が一意で、ログアウト・別会員・不整合がない場合に限る。
4. 複数Cookieを全履歴の最頻会員へまとめない。未承認のセッション跨ぎCookie名寄せはしない。
5. 注文IDで得たブラウザだけを理由に、そのブラウザの30日全ログを無条件に購買者へ渡さない。匿名の過去セッションを含める場合は別途確認したID対応と有効期間が必要。
6. 注文IDと会員IDが矛盾する、別顧客に同じ注文IDが対応する等はambiguous。確定リンクとして使わない。
7. 購入より後のログインを、その購入前行動へ遡及適用しない。接続品質は各注文の時点で判定する。

結果には `link_method=order_id/member_id/session_unique/none/ambiguous` を残す。
注文に対応するイベントの和集合をevent_keyで重複排除し、注文自体は1行を維持する。
同じ会員の複数端末を含めた場合、複数セッションを並べるがセッションは結合しない。

## 6. セッション境界と入口

セッション化はマート作成時の一時表で行う。初版で永続gp_sessionsを増やさない。

- SDKセッションIDが信頼できれば利用。そうでなければbrowser_keyごと30分無操作で分割する。
- 集計対象の購入期間より最大30日前＋既定1日コンテキストを読む。1日で必ずセッション開始が分かるとは仮定しない。
- 読取開始から途切れず続くセッションは左側欠損。SDKセッションIDがあっても真の先頭PVが見えなければ同様。
- bounded input先頭を新規セッション開始と偽らず、`session_left_censored`を残す。
- 購入前ウィンドウにpage_viewがある最初のセッションを入口とする。purchase_signalだけのセッションを流入・回遊の証拠にしない。
- 先頭PVが期間外でも、確認できれば実際の着地URL・流入を参考情報として保持する。ただし期間外の商品閲覧を関心商品・閲覧数・バスケットへ混ぜない。
- 関心商品は、実際の着地が期間内の商品詳細ならその商品。それ以外は期間内で最初の信頼できる商品閲覧。前後順が不明で異なる商品が同着なら関心不明。
- 同秒時刻のイベントは真のevent_orderがあるときだけ購買前後を確定できる。IDの辞書順だけで推定した前後を実際の順序と呼ばない。

## 7. 分析マートと画面用集計

公開先は正規化DBとは分離する。以下のPKにはすべて `run_id` を含める。1回のrun内では1注文×各ウィンドウは必ず1行。

| 表 | run内PK | 主な列 |
| --- | --- | --- |
| gp_order_paths | order_key, window_days | time=purchase_time、link_method、entry_session、landing_path、entry_before_window、interest_product_key、interest_basis、distinct_view_products、browse_type、purchase_outcome、unclassified_reason、customer_status、order_index、order_amount、currency |
| gp_order_views | order_key, window_days, product_key | time=purchase_time、first_view_time、last_view_time、view_count、first_order_known。画面には個別行を出さない |
| gp_summary | window_days, channel, customer_status, interest_key, purchase_outcome, browse_type, currency | order_count、order_amount_sum、amount_known_count、unique_customers。NULL keyを表示用の不明キーへ整える |
| gp_pairs | pair_type, window_days, channel, customer_status, product_a, product_b | joint_orders、antecedent_orders、consequent_orders、universe_orders、support、confidence、lift、low_support |
| gp_runs | run_id, state_sequence | time=state記録時刻、status、logical_session、data_end、config_digest、source_snapshot、schema_version、row_counts、QA集計、publish_requested |
| gp_qa | run_id, check_id, scope | time=記録時刻、severity、actual、expected、status、message |

- `purchase_outcome`: interest_only / interest_plus_other / other_only / unclassified。
- `browse_type`: single_product / multi_product / no_observed_product。no_observed_productは「本当に見なかった」の断定ではない。
- `customer_status`: new / existing / unknown。customer_key欠損、履歴不足をunknown理由で分ける。
- `unclassified_reason`: no_web_path / no_interest / interest_tie / purchase_partial / purchase_unknown / identity_ambiguous等。排他的な主理由と複数QAフラグは別にする。
- 主理由優先: identity_ambiguous → no_web_path → purchase_unknown → purchase_partial → interest_tie → no_interest。
- `gp_summary` の加算可能指標はorder_count・order_amount_sum等。unique_customersは軸をまたいでSUMしない。利用可能フィルタ粒度の正確な別集計がない場合、上位集計の人数を表示しない。
- `gp_pairs` のview_purchaseは7/30ごと。co_purchaseはwindow_days=0（ウィンドウ非依存）で1回だけ作る。
- 共購入のペアはA<Bで保存し、対称表現に限る。A→Bのconfidenceを両向き表示するなら先行母数も方向ごと計算する。
- 商品ペアや購入商品を展開したテーブルで注文売上をSUMしない。売上は注文ヘッダー／排他的summaryでのみ合計する。

### 回遊順序の保持

商品集合・種類数だけでなく、`gp_order_paths.view_product_sequence_json` に期間内の商品閲覧順をJSON文字列で保持する。
連続する同一商品はまとめるが、A→B→Aの再閲覧は残す。時刻＋真のevent_orderで順序を決め、同秒の順序が不明なら同時候補の集合として保持する。
商品別first/lastだけから完全な経路を再構成しない。画面用の短縮経路を作る場合、短縮の有無と元のステップ数を表示し、回遊種類数・ペアの母集団は短縮しない。
モックのviews配列は商品集合であり順序を証明するデータではないため、矢印を付けず閲覧商品集合として表示する。

## 8. runと公開

正規化3表は最新状態。マート・集計・QAはrunで分離し、古い成功runを保持する。
`gp_runs`は追記の状態履歴。status=publishedの行が公開コミット記録となる。SQLのUPDATEや原子的な複数表swapを仮定しない。
HTML側は先にpublished runを1つ固定して全クエリにそのrun_idを指定する。別run混在は禁止。
各表のtimeは用途に応じるため、run特定にtimeの近さを使わない。

## 9. 未確定を残してよい範囲

公開テンプレートではDB名や列式をプレースホルダにできる。個別実行前には実日時・source snapshot・粒度・キー・金額・ID接続・再処理と承認範囲を確定する。
これらを確定できない場合は該当能力を制限するか実行を止め、成功と報告しない。

作成: Treasure Work
