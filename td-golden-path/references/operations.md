# 更新・復旧とQA — 詳細設計

状態: 設計。実行可能な `.dig` とSQLはまだ配布しない。

## 1. 2種類の設定と実行モード

- 人が編集する唯一の業務設定は `config/project.json`。公開例は `project.example.json`。
- 将来の初期化ツールがこれを検証し、Digdag用 `config/params.yml` と `tdx.json` を生成する。生成物の手修正と `-p` の上書きを併用しない。
- params.ymlは展開済みleaf値を含むYAML/JSON-compatible構造。nested `_export`の多重展開を前提にしない。
- tdx.jsonにprofile・siteは出力しない。Treasure Workの現在のアカウントを維持する。
- `run.mode`: initial / daily / rebuild。initial=全利用可能履歴の正規化、daily=既定7日、rebuild=明示した業務日範囲。
- source_mode等の意味が変わる変更はconfig_digestを変え、影響範囲を再構築する。商品粒度・キー生成規則の変更を日次7日だけに適用して履歴を混在させない。

## 2. 時間の具体例

論理日付Dをtimezoneの日付境界とする。実際の起動時刻ではなく論理sessionから決める。

| 項目 | 例: D=2026-12-04、Asia/Tokyo |
| --- | --- |
| 日次の通常置換 | [2026-11-27 00:00, 2026-12-04 00:00) JST |
| 分析対象の購入 | [D-90日, D)。90日は初期値、設定変更可 |
| 経路のWeb参照下限 | 最古の対象購入-30日 |
| セッション復元コンテキスト | 上記よりさらに1日前。左側欠損は別途判定 |
| 購買履歴 | 新規既存・Fのため対象購入より前も参照 |

過去30日参照はローリング7日整形とは独立。分析マートは毎回、設定した購入対象期間を再計算する。
再購入分析は別レポートであり、分析対象購入終了日から90日先を勝手に読みに行かない。観測終了日を固定して成熟判定する。

## 3. ソース走査と遅延・訂正

業務時刻フィルタとTD partition `time` フィルタは別に設計する。

- raw.time=購入日時と確認できたソース: 適切なTD_TIME_RANGEでbusiness-day partitionを絞れる。
- raw.time=取り込み日時: 取り込み側の走査区間で新着・訂正キーを検出し、そのキーの完全な最新状態を取得する。
- latest_snapshot: 現在のスナップショットに取消・消滅の意味が含まれるか確認する。
- append_only: 不変レコードか、再送があるかを確認する。
- CDC: update key・update time・delete tombstoneを確認する。未実装のソース形は個別アダプタを先に作る。
- 変更検出の根拠がない場合、7日以前の訂正を自動追跡できない。この場合は導入時に長期間再構築の周期を決め、その鮮度制限を表示する。
- 訂正を検出できたのに対象外期間として黙って捨てない。追加partitionを完全再構築できるなら拡張し、できなければrunを止める。
- 元購入日が変更された場合、旧日と新日の両方を対象にする。取消・全返品の削除は最新の有効行だけを見ると見落とすため、旧状態と変更キーも参照する。

### replacement_manifest

DELETE前にテーブルごとに次を固定し、復旧完了まで保持する。

```text
run_id / source_snapshot / config_digest
対象テーブル
置換する業務日の半開区間一覧（重ならない区間へ正規化）
各区間のステージ全行数・キー数・金額・NULL数
訂正キー、旧購入日、新購入日、取消・削除の件数
ソース走査区間と、全行再取得できた根拠
```

**DELETEする全partition範囲について完全な置換データが必要。**
訂正1件だけ抽出して、その日の全行をDELETEしてはならない。
大きな履歴をキーDELETEで更新する最適化は後段。初版はbusiness-day単位の完全置換を標準にする。
ステージの0行を自動的に異常とはしない。取消で本当に0行になったのか、入力欠落なのかをチェックする。

## 4. 日次の処理順

設計DAGは `templates/project/workflow.plan.json`。

1. **preflight**: 設定検証、ソース権限、前回状態、同時実行、承認範囲、スキャン見積もりを確認。
2. **resolve_window**: 論理日付・epoch境界・run_id・config_digestを確定。
3. **stage_web / stage_orders / stage_order_items**: Hiveで置換範囲の完全データを、run別ステージへ作成。
4. **qa_stage**: キー・型・粒度・親子・時刻・金額・置換範囲の完全性を確認。ここまで本体DELETE禁止。
5. **delete_web → insert_web → delete_orders → insert_orders → delete_items → insert_items**: TrinoでDELETE、HiveでINSERT。初回は確定した全履歴範囲を対象とし、既存表への影響を別途承認する。
6. **qa_normalized**: ステージと置換後の同範囲を照合する。
7. **sessionize / order_history**: 分析用一時表をHiveで作成。履歴注文順序は今回の正規化後状態で計算。
8. **build_paths / build_views**: 全対象注文×[7,30]をLEFT JOINで保持。購入前のWebだけを対応させる。
9. **aggregate_summary / aggregate_pairs**: 画面向け集計を作る。co_purchaseはwindow_days=0で1回。
10. **qa_release**: run全体の整合・母数・集計・欠損・時間を確認。
11. **publish**: publish_requestedで、全hard QA成功・必須成果物ありの場合だけpublished記録を追記。

セッション表等はrunステージ内の一時成果物で、公開表を不用意に増やさない。
`publish=false`ならQA成功後もvalidatedに留め、HTMLの本番更新対象にしない。

## 5. エンジンと出力

- 正規化・セッション・注文明細展開・大きなJOINはHive。
- DELETE・小さなQA・集計・公開記録はTrinoを初期案とする。メモリ不足時は集計もHive化し、意味比較を行う。
- WFのTrino系engine名は `presto`。`trino`へ機械置換しない。
- WITHを含むHive出力ではCTE後の最終SELECT直前にマーカー。Trinoでは不要。
- `create_table`による上書きと`insert_into`によるappendを区別する。TrinoのDROP+CTASをatomic swapと呼ばない。
- マートはrun_idで世代を分ける。同じ物理表の全件DROP+CTASで前回成功runを消さない。
- 部分再実行で同じrunのマートを作り直すときは、そのrunの該当成果物だけを消して再作成する。

## 6. 排他と障害復旧

DELETE＋INSERTはトランザクションではない。正規化表の更新中、他用途の一貫読み取りを保証しない。
公開済みrunの集計・HTMLは別世代として維持する。

| 失敗箇所 | 復旧方針 |
| --- | --- |
| ステージ作成・stage QA | 本体は未変更。同じsnapshotでステージを再作成 |
| DELETE後、INSERT前 | 当該manifest範囲を再DELETEし、保持した検証済みステージを全量INSERT |
| INSERTの途中・終了後、完了記録前 | 同様に再DELETE＋全量INSERT。INSERTだけを再試行しない |
| 正規化3表の一部だけ完了 | 同じmanifestの3表を再照合・必要なら全置換してからマートへ進む |
| マート・集計・release QA | 非公開のrun成果物だけ再作成。published runに混ぜない |
| published記録後、HTML作成前 | 同じpublished runを読み直してHTML生成。TDの再集計は不要 |
| HTML生成・QA中 | 前回成功HTMLを残す。新ファイルの検証後に置換 |

- ステージは復旧期間（初期案14日）まで保持し、進行中runを自動削除しない。
- 正規化入力は同一run中に固定されたsnapshot／上限watermarkで読む。固定できない場合は再現性の制限を示し、書込前の再照合を要件とする。
- 同時実行禁止をSQLの「実行中0件」照会だけで保証しない。これは競合可能な事前チェックにすぎない。
- 初版導入は単一実行元・手動直列運用を標準とする。定期化前にTD hosted環境で実際の重複起動制御を検証する。検証できない場合は無人スケジュールを有効にしない。
- グループ `_retry` でINSERTだけが重複しないよう、置換グループ全体の復旧境界を決める。

## 7. run状態と公開対象

状態: planned → staged → normalized → built → validated → published。失敗はfailed記録を追加。
状態記録はappend-only、同じrun内state_sequenceを増やす。完了時刻の近さで別runを混ぜない。

publishedの条件:

- hard QAがすべてpass。
- 必須マート・集計・QAの件数記録とschema_versionが一致。
- 同じsource_snapshot/config_digestの成果物。
- run.publish=trueの承認済み設定。

HTMLはpublished runを1つ固定して取得する。通常は最新data_endのpublished runを選び、同じdata_endでは後に成功したrevisionを採用する。
過去日のrebuildを最新日付より優先しない。特定runを閲覧する操作は可能だが、本番HTMLを古い日に戻す操作は別に確認する。

## 8. hard QA / warning

| hard failure（公開不可） | warning（能力制限を表示） |
| --- | --- |
| 日時parse失敗があるのに時刻を代替 | 想定より低い接続率・関心取得率 |
| 注文・明細・イベントのPK重複 | もともと商品明細が無い／履歴不足 |
| 対象注文がpathsから消える・増える | 少数支持件数のペア |
| 3分類＋unclassified≠全対象注文 | セッション左側欠損・同秒順序不明 |
| 商品マスタ多重JOINで注文・売上が増える | 観測CVの推定重複排除 |
| manifest範囲外削除、ステージとの差分 | 税・送料等による説明済み金額差 |
| 購入後イベント混入 | 日次対象外の訂正を検知できないソース |
| ペアで joint>A または joint>B、分母0の非NULL比率 | 一部商品マッピング未対応 |
| 部分欠損注文を確定3分類へ混入 | 生涯F判定ができないが過去注文で既存確認可能 |
| 同一session再実行で件数・金額が変わる | 定義どおりの新規・既存unknown |

日時不正や重複は勝手に黙殺しない。隔離を認める場合は、別途承認した件数・割合・能力制限を契約化する。
既定の低接続率閾値50%は警告用の例示値で、業務の正解率基準ではない。

## 9. 保持・サイズ

- gp_web_eventsは初回全履歴を整形する方針。保存期間を縮める場合、分析対象最古購入より最大lookback＋必要contextを必ず残す。
- gp_orders/itemsはF判定に必要な履歴を保持する。無承認で履歴を削らない。
- run別マートは初期案で成功runを直近3世代、失敗ステージ14日保持。published参照中のrunは削除不可。
- 長期化で負荷が上がったら、最初に対象購入期間・商品粒度・JOINの事前重複排除を見直す。初版から細粒度差分依存を増やさない。
- cleanupは本体とは別の管理操作。削除対象をプレビューし、承認してから実行する。

作成: Treasure Work
