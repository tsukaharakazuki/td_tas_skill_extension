# 分析指標・追加分析の仕様

状態: 詳細設計。SQLスケッチは契約説明用であり、TD実機未検証。

## 1. 注文と観測期間

- 単位は1有効注文×window_days。7日と30日それぞれの行を作り、両者をSUMしない。
- 別購買モードは、Web経路が無い注文を含む全有効注文を起点にLEFT JOINする。
- Web-onlyの推定CVはobserved_cv単位と表示する。安定した注文IDがなければ実注文Fは計算しない。
- 通常のウィンドウは [purchase_time-N日,purchase_time)。同秒は真の順序がある場合だけ購入前を採用できる。
- 最初のセッションは対象区間にpage_viewがあるもの。生涯初回流入ではない。
- 区間外のセッション先頭を参考情報として保持しても、商品集合は区間内に限定する。
- 関心は期間内の着地商品を優先し、なければ期間内の最初の信頼できる商品閲覧。同時刻異商品の順序不明はunknown。

## 2. 注文ごとの軸

### 購入結果（排他的）

関心商品A、完全な購入商品集合Pに対して:

| purchase_outcome | 条件 | 日本語 |
| --- | --- | --- |
| interest_only | P={A} | 関心商品のみ購入 |
| interest_plus_other | A∈P かつ DISTINCT商品数>1 | 関心＋他商品を購入 |
| other_only | A∉P | 他商品のみ購入 |
| unclassified | Web・関心・購入商品等を確定できない | 分類対象外 |

購入商品がpartial/unknownなら確定3群に入れない。既知A＋不明商品がある注文をinterest_onlyと断定しない。
商品ID粒度とカテゴリ粒度は別の計算で、同じ指標に混在させない。

### 回遊

- single_product: DISTINCT期間内閲覧商品数=1。
- multi_product: DISTINCT期間内閲覧商品数>=2。
- no_observed_product: 閲覧商品を観測できない。非閲覧の断定ではない。

単一Aを10PV見てもsingle_product。商品詳細以外の記事・トップ・検索ページは初版の商品回遊数に含めない。
回遊の有無を購入商品数から推定しない。

### 新規・既存

- existing: 当該注文より前の有効注文が確実に存在する。
- new: 安定した人物IDと十分な履歴、または信頼できる初回判定があり、過去注文なし。
- unknown: 人物ID・過去履歴等が不足し判定できない。

履歴全体がなくても過去注文が見つかればexistingは確定できる。見つからないことだけでnewとしない。
同秒複数注文に実順序がなければF順序を確定しない。

## 3. 全体指標と分母

| 指標 | 分子 / 分母 |
| --- | --- |
| 接続率 | 購入前Webを接続できた注文 / 全有効注文 |
| 関心・商品分類カバー率 | 確定3群の注文 / 全有効注文 |
| 関心商品のみ率 | interest_only / 確定3群の注文 |
| 関心商品を含む率 | (interest_only+interest_plus_other) / 確定3群の注文 |
| 他商品転換構成比 | other_only / 確定3群の注文 |
| 比較回遊構成比 | multi_product / 対象と明示した商品観測可能注文 |

すべてフィルタ後の同じ母集団で計算し、分母0はNULL。0%や無限大で代用しない。
全注文 = interest_only + interest_plus_other + other_only + unclassified。
不明理由の主分類はdata-contract.mdの優先順位で排他にする。複数QAフラグは足し上げない。
購入商品完全性（complete/partial/unknown）は7/30日で変わらない。Web経路の可視範囲・関心の分類可否は変わり得る。

**初版は購入注文内の構成を説明する。未購入者を含むCVR・因果効果・施策による増分売上は計算しない。**

## 4. 商品のつながり

### 4.1 関心×購入ヒートマップ

母集団は確定3群の注文。1注文でA+Bを買えば2セルに入る。セル合計は全注文数と一致しない。
同一注文の同一購入商品は1回だけ計上する。セルに注文売上を重複して配賦しない。

### 4.2 閲覧→購入（view_purchase）

U=当該ウィンドウでWeb接続でき、正の既知商品閲覧があり、購入商品集合が完全な注文。
最初の商品の順序が曖昧でも閲覧集合が確定していれば、Uには含められる。このため確定経路3群とは分母が異なる場合がある。
閲覧集合の欠損を完全な非閲覧として扱わず、把握した計測範囲と商品対応率を注記する。

- N=|U|、a=Aを閲覧した注文数、b=Bを購入した注文数、j=その両方。
- support=j/N、confidence=j/a、lift=(j/a)/(b/N)。
- j<=a、j<=b、a<=N、b<=Nを検証。分母0はNULL。
- A→BとB→Aは別。A→Aも同一商品との連動として扱える。

例: N=100、a=40、b=20、j=12なら支持率12%、条件付き割合30%、lift=1.5。
これは購入済み注文の関連であり「A閲覧者の30%が購入した」という全訪問者のCVRではない。

### 4.3 購入併買（co_purchase）

U=購入商品集合が完全な全有効注文。Web未接続も含む。購入前windowに依存しないためwindow_days=0で1回だけ保存する。
N=|U|、a=A購入、b=B購入、j=A+B購入。

- support=j/N、lift=(j/N)/((a/N)*(b/N))。
- A<Bで1組だけ保存。confidenceを表示するならj/aとj/bを別方向で明記する。
- 3商品購入は3組へ入る。ペア件数や注文売上を合算して全体を作らない。

view_purchaseとUが違うため、支持率・liftをそのまま優劣比較しない。
最低支持件数20は初期案。少数は警告し、単に高liftだから有望と断定しない。
大量閲覧・大量明細による組合せ数を見積もり、勝手なTop N切捨てや無表示のサンプリングをしない。

## 5. F1→F2 / F4→F5（別レポート）

- Fは注文明細でなく有効な注文の累計順序。信頼できる生涯順序または事前累計が必要。
- F1→F2とF4→F5は別コホート。起点注文の時点・観測終了日・対象商品粒度を記録する。
- 既定案の追跡H=90日で、起点tから次回注文t'が `t<t'<=t+H日` にあるか判定する。
- 分母は `t+H日<=data_as_of` の成熟した起点注文。未成熟は別件数として表示する。
- 途中で履歴が途切れる人は、単に未転換とせず観測不明を区別する。
- 指標: 成熟起点数、到達数、到達率、到達日数中央値、起点／次回商品の組合せ、間の回遊。
- 次回到達の売上構成や商品の関連を示し、「その商品がロイヤル化させた」とは断定しない。
- F5到達をロイヤルの代理指標と呼ぶ。会社固有のロイヤル定義は別途確認する。

説明用SQLスケッチ（Trino系、テーブル・列は導入先で確定し、実機QAする）:

```sql
WITH cohort AS (
  SELECT customer_key, order_index, purchase_time AS origin_time,
         next_purchase_time
  FROM verified_lifetime_orders
  WHERE order_index = 1 -- F4→F5なら4。履歴内連番を代入しない
    AND history_complete_before_order
), mature AS (
  SELECT * FROM cohort
  WHERE origin_time + 90 * 86400 <= :data_as_of_epoch
)
SELECT COUNT(*) AS eligible_origins,
       SUM(CASE WHEN next_purchase_time > origin_time
                 AND next_purchase_time <= origin_time + 90 * 86400
                THEN 1 ELSE 0 END) AS reached
FROM mature;
```

`:data_as_of_epoch`は説明上のプレースホルダ。tdxの実行パラメータ構文ではない。

## 6. クラスタ候補と施策（依頼時）

最初はルール分類を提案し、実データで件数・安定性・欠損・重複を確認する。

| 分析上の候補 | 事実の例 | 施策仮説 |
| --- | --- | --- |
| 単品指名型 | 単一閲覧＋関心のみ購入 | 商品理解・再購入導線を簡潔にする |
| 比較後指名型 | 複数閲覧＋関心のみ購入 | 比較表、選び方、レビューを案内 |
| 他商品転換型 | 他商品のみ購入 | 閲覧→購買の支持ある関連商品・代替を案内 |
| 併買型 | 関心＋他商品を購入 | 使い合わせ・セットの仮説を検証 |
| 判定保留 | 観測・商品の欠損 | 配信対象化より先に計測と対応率を改善 |

これは購買後の分析ラベル。そのまま購入前の配信判定へ転用しない。
施策用は基準日時点の閲覧・過去購入だけで特徴を作り、未来のpurchase_outcomeを使わない。

SQL案の型:

```sql
SELECT customer_key,
       CASE WHEN recent_distinct_products = 1 THEN 'single_interest'
            WHEN recent_distinct_products >= 2 THEN 'comparing'
            ELSE 'insufficient_observation' END AS suggested_segment
FROM features_as_of_reference_time;
```

特徴表は基準日より未来を含まないこと、同意・オプトアウト・配信可否を別に確認することを提案へ記載する。
本Skillは対象を配信・activationしない。

## 7. 要望との対応

| 利用者の軸 | 成果物 |
| --- | --- |
| 1-1 関心と購入の同異 | 3分類、関心×購入ヒートマップ |
| 1-2 単品か回遊か | browse_type×purchase_outcome |
| 1-3 他商品転換の閲覧傾向 | other_onlyの閲覧集合・商品ペア・代表経路 |
| 1-4 連動バスケット | view_purchase / co_purchaseを別表示 |
| 2-1 Frequency・新規既存 | 注文ヘッダー・購入時点区分・観測範囲 |
| 2-2 F1→F2・F4→F5 | 成熟コホートの別レポート |
| 3-1 クラスタ案・SQL | 件数根拠付きルール分類とas-of特徴SQL案 |
| 3-2 施策・商品提案 | 観測事実→仮説→対象→案内商品→検証指標 |

作成: Treasure Work
