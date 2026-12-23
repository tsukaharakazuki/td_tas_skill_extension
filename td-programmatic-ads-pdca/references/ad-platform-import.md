# 広告PFのAPI取込WF

## 既存取込を先に探す

広告の最適化を依頼されたら、既存の媒体別TDデータ・Connector・取込WFがあるか確認する。利用できるものがあれば再利用し、同じAPIを二重取得しない。なければAPI権限、必要なレポート粒度、費用・quota、履歴範囲を確認して取込WFを作る。

参考: [td_api_import](https://github.com/tsukaharakazuki/td_onb_pkg/tree/main/td_api_import)。確認revisionは `454204311071420867bd292e520559019a3af802`、2026-12-23確認。実ファイルは直下の `td_api_import.dig`、`config/params.yml`、`pyscript/api2td.py`。

同テンプレートのGET、認証、ページング、retry、config駆動、py>/Custom Script、pytd bulk importの書き方を参考にする。ただし **現在の実装はGET型で、Google AdsのPOST・GAQL・OAuth更新を設定だけで表現できない**。Google Adsには専用アダプターを使う。元テンプレートのreplace/swapを履歴データへそのまま移植しない。

## 媒体共通のヒアリング

- 媒体、対象広告アカウント、管理アカウントとの関係、campaign種別、Merchant/catalog対応。
- 既存データの所在と粒度、APIアクセス権・審査状態、保持可能な履歴、権利・利用規約。
- 商品IDの範囲、市場/言語/feed label、日次/時間別、計測timezone/通貨、CV action・帰属窓・基準日。
- 必要な商品実績、campaign合計、query/検索テーマ、広告/placement実績を選ぶ。取得できない組合せを先に除く。
- 遡及日数、実行頻度、レート制限、API費用、最大行数、失敗時の連絡/再開、RAW保持期間、検索語句への閲覧権限。

Google Workspaceの接続とGoogle Ads APIの権限は別。OAuth client ID/secret、refresh token、developer tokenは既存のsecret管理から参照し、チャット・設定ファイル・公開物へ値を貼らせない。Google OAuthのadwords scopeが広くても、取込WFは検索/レポート取得だけとし、campaignや入札を変更するAPIを含めない。

## Google Ads v26: 役割を分ける

| レポート | FROM | 保持する粒度・注意 |
|---|---|---|
| アカウント設定 | `customer` | customer_id、currency_code、time_zone |
| campaign日次合計 | `campaign` | account × campaign × date。PMax合計は全チャネルになり得る |
| 商品別実績 | `shopping_performance_view` | account × campaign × date × merchant_id/item_id/feed_label/language/country。商品キーの意味を照合 |
| 標準Shoppingの検索語句 | `search_term_view` | account × campaign × ad_group × date × search_term。PMaxを含まない |
| PMaxの検索語句 | `campaign_search_term_view` | account × campaign × date × search_term。keyword関連segmentを選ぶとPMaxが除外されるため付けない |
| 検索テーマ・カテゴリ傾向（任意） | `campaign_search_term_insight` | campaign × category等。必要ならcampaignごとに別queryを作る。列互換性を確認して採用 |

基本指標は表示、クリック、cost_micros、conversions、conversions_value。ただし全viewで全指標が使えるわけではない。たとえばinsightカテゴリにcost_microsを勝手に追加しない。search_volumeには型・粒度の制約があり、通常のimpressionやquery完全件数に置き換えない。

insightはカテゴリ分析が基本だが、v26には `segments.search_term` もある。「個別語句は一切取れない」と断言しない。search_volumeとの組合せ制限があるため、語句実績は専用view、カテゴリ需要はinsightを第一候補にして分離する。campaign/期間制約・フィールド互換性を確認してから生成する。取れないなら無理に有効化しない。

### 検索語句とSKUを掛け合わせない

商品viewと語句viewをcampaign/dateだけでJOINして、各検索語句へ商品別費用・CVを配賦しない。多対多による増幅と偽の「query×SKU成績」を作るためである。両者は別ファクトのまま、同じfeed状態の評価画面/集計へ並べる。

queryデータには非表示・privacy制限がある。全queryの合計とcampaign合計の不一致を欠陥と決めつけず、隠れた語句をゼロで埋めたり推測して復元したりしない。比較可能なチャネル・期間・指標の範囲でのみcoverageを示す。差分を特定SKUや未知queryへ配賦しない。

PMaxの語句viewを **PLAだけの検索語句** と表示しない。検索/Shopping等の広告形式が混在し得る。`ad_network_type` はnetworkであり、Shopping対Textという広告形式の証明にはならない。APIが形式別の指標を文書化して提供する場合だけ分離する。Google Ads画面で選べる切り口が同じAPIにもあると仮定しない。

## 同梱の取込テンプレート

`assets/google-ads-import/` を顧客の非公開プロジェクトへコピーし、Google Adsの権限・対象・期間・出力先を確定して使う。

- `import.dig`: 承認guard→専用py>→RAW候補保存。scheduleなし、広告変更・フィード送信なし。
- `config/params.yml`: API読取りとTD書込みを別々に無効化。全レポートも初期無効。例の日付は顧客合意ではない。
- `queries/*.gaql`: アカウント、campaign、商品、標準Shopping語句、PMax語句の5例。`{{start_date}}` / `{{end_date}}` だけを型検証後に置換する。
- `pyscript/google_ads.py`: OAuth refresh、HTTPS POST search、pageToken、bounded retry、全report完了後のRAW一括append。承認された環境でのみ実行する。
- 出力列はtime、record_type、report_name、report_run_id、customer_id、api_version、window_start_date/window_end_date、row_index、raw_json。元の型・ネストをraw_jsonへ保持する。

専用collectorは取得上限を超えた場合に切り捨てて成功扱いにせず失敗する。大量データは日/アカウント/reportで分割する。APIの実環境でGAQL互換性やquotaは未確認なので、最初は最小期間で読取りの承認を得て試す。

### REST・認証

OAuth更新は `https://oauth2.googleapis.com/token`、レポートは `https://googleads.googleapis.com/v26/customers/{customer_id}/googleAds:search` へPOSTする。Bearer access token、developer-token、必要時login-customer-idを使う。customer IDのdashは除く。SearchはqueryとpageTokenをbodyへ入れ、nextPageTokenがある限り続ける。GETのcursor設定をそのまま使わず、pageSizeを勝手に追加しない。

429/一時的な5xxだけbounded retryし、401はtokenを一度更新して同じページを再試行する。権限・期限切れversion・非互換fieldはqueryを変えて黙って続行せず停止する。redirect先へ認証情報を転送しない。API version変更は明示的な新query版として検証する。

Custom Script imageは参考WFに合わせて `treasuredata/customscript-python:3.12.11-td4`。pandas/pytdの利用可否は顧客環境で確認する。TDのendpointは現在アカウントのものを明示し、自動的に別リージョンやprofileへ切り替えない。秘密値・raw応答・検索語句はログへ出さない。

## 完全成功・遡及修正・ゼロ件を管理する

1. report/date/指定windowごとに全page完了を確認する。全reportを取得できるまでTDへ書き込まない。
2. 完了manifestをRAWと同じrun_idで保存する。record_type=run_manifest、report_name=__run_manifest__、raw_jsonにreport件数、query_version、実際に実行したGAQLを記録する。0件reportもmanifestが必要。GAQLや語句を含むRAWにはアクセス制限を付ける。run_id=autoは呼出しごとに新規IDを発行する。明示IDの再利用で内容が変わった場合は隔離する。
3. 取込後、manifestの期待件数と重複除外後RAW件数、page失敗なし、query版/日付/対象accountを検証する。部分取込や異なる内容の同一run_idは隔離する。manifestの存在だけで成功としない。
4. account/report/日付ごとに **最新の完全成功した取得窓** を選び、その窓の結果だけを正規化する。古いRAWへ新しい値を足さない。元の行が後日消えることもあるため、自然キーごとにlatestを取るだけでは不十分。
5. 成功した0件の窓は「観測行なし」という有効な新snapshotであり、過去の非ゼロ行を残さない。ただしprivacy非表示・非対応・取得失敗を真のゼロと同一視しない。statusを別管理する。
6. `cost_micros`は整数として保存し、金額化は1,000,000で割る。conversionsは小数を許容。通貨別、CV action/basis別に保持する。全dimensionsを自然キーへ含める。同一account/report/dateの取得が並行しないよう制御し、完了順・抽出時刻と受理する版のルールを固定する。

正規化・manifest QA・日次snapshotの公開は同梱collectorとは別の顧客別SQL/WFで構築する。全成功したaccount/report/windowだけを下流に渡し、既存の検証済みsnapshotを破壊しない。初回書込み先は検証用RAW表とし、replaceや本番表swapは行わない。

## 他媒体への拡張

Meta、Microsoft Advertising、Yahoo等も同じ評価契約へ正規化できるか検討する。各APIの認証、version、非同期report job、paging、quota、帰属窓、商品粒度、推定指標・privacy制約を公式資料で確認する。GoogleのGAQL、列名、CV定義、OAuthを他媒体へコピーしない。

新しい媒体adapterは「利用可能なデータか確認→対象reportを選ぶ→専用WFを作る→RAW/完全成功管理→正規化→適用期間別評価へ接続」の順に構築する。未対応媒体を対応済みと表示しない。

## 出典（2026-12-23確認）

- [商品実績v26](https://developers.google.com/google-ads/api/fields/v26/shopping_performance_view)
- [標準語句view](https://developers.google.com/google-ads/api/fields/v26/search_term_view)
- [campaign語句view](https://developers.google.com/google-ads/api/fields/v26/campaign_search_term_view)
- [campaign insight](https://developers.google.com/google-ads/api/fields/v26/campaign_search_term_insight)
- [PMax reporting](https://developers.google.com/google-ads/api/performance-max/campaign-criterion-reporting)
- [REST Search/SearchStream](https://developers.google.com/google-ads/api/rest/common/search)
- [REST認証](https://developers.google.com/google-ads/api/rest/auth)
- [CVレポート](https://developers.google.com/google-ads/api/docs/conversions/reporting)
