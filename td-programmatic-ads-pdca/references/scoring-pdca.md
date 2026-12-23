# スコア設計・0/1フラグ・PDCA

## スコアと媒体フラグを分ける

- TD内部は目的別に `<purpose>_score`（DOUBLE、0〜1 / NULL）と `<purpose>_priority`（0 / 1）、`reason`、as_of、policy_versionを保持する。
- スコアは配分判断用の指標であり、購入確率でもAI confidenceでもない。SQLで算出できる指標はWFへ実装する。
- 外部フィードには合意した0/1だけを明示マッピングする。Googleでは利用中の `custom_label_0`〜`custom_label_4` を棚卸しして空き枠を承認してもらう。文字列 `"0"` / `"1"` として送る場合も、内部は整数で検証する。スコアを `sale_price`、`availability`、`popularity_rank` に流用しない。
- 優先0は削除・販売不可・在庫なしとは違う。priority=0の商品もBASEと候補フィードに残す。
- 媒体側の設定なしに、ラベル1だけで自動的に露出・入札が増えるとは言わない。

## 推奨する説明可能な初期方式

```
normalized_j = clamp((x_j - frozen_low_j) / (frozen_high_j - frozen_low_j), 0, 1)
score_k = SUM(weight_kj * normalized_j) / SUM(weight_kj)
```

重みは有限・非負・合計>0。軸の方向を明示し、小さいほど良い指標は必要に応じて `1-normalized` にする。lower=upperなら定義不能としてNULLか事前合意した固定値を使い、0除算しない。

- 参照範囲・カテゴリ内比較・外れ値処理はpolicy_versionに固定する。日々のmin/maxやpercent_rankをそのまま使うと、同じ商品のscoreが母集団だけで変わる。動的正規化は選択した場合だけ、別バージョンとして記録する。
- 販売速度は `純売上 / 観測済み販売可能日数` 等。分母はas_ofまで、発売前・販売可能日0はNULL。単純な累計売上は長期販売品に偏る。
- 鮮度例は `max(0, 1 - days_since_release / freshness_horizon_days)`。未来発売日は別の販売可否チェックで除外し、発売日欠損を今日扱いしない。
- 最低閲覧・購入件数、在庫、販売可能、許可された市場等をeligibilityに反映する。低観測新商品は専用ポリシーへ分けるか、根拠不足として扱う。
- 必須featureがNULLならscore=NULL、priority=0、reason=insufficient_featuresを既定にする。欠損を0にする / 残り重みへ再配分する場合は別途合意し、比較条件が変わることを説明する。

### 複数目的

`growth`、`clearance` 等ごとに特徴量・重み・閾値・上限を持つ。単一の総合scoreへ勝手に統合しない。同じ商品の複数フラグが1になる場合の媒体側ルール（併用、排他、優先順）を合意する。排他が必要ならSQLを別途作り、目的別結果と最終割当を両方残す。

## 二軸分類の例

売上軸は純売上 / 日販 / カテゴリ内販売速度のどれかを確定する。鮮度軸は発売経過日数で定義する。各軸の高低境界を記録し、4象限ごとの商品件数・在庫・スコア分布・売上を見せる。

「高鮮度×高売上」だけを優先すると、新発売・未露出の商品を落とすことがある。最低観測数を満たさない群は「売上低」ではなく「観測不足」とし、必要なら予算上限付きの探索群を別提案する。探索群・配信変更は自動起動しない。

## 閾値と件数上限

既定の説明可能な方式は次の通り。

1. eligible=trueの件数Eを求める。score=NULLのeligible商品もEへ含める。
2. `score >= threshold` のeligible商品のみ候補にする。
3. `capacity=floor(max_priority_share * E)` を上限にする。0件も許可し、勝手に最低1件にしない。
4. score降順、product_key昇順で一意に並べ、capacity以内を1にする。閾値だけの方式なら上限率1にする。
5. その他は0とし、ineligible / insufficient_features / below_threshold / capacity_limitを理由に残す。

「上位20%」と「閾値0.65以上」は同義ではない。上記は閾値を満たした中で最大20%であり、必ず20%選ぶ保証ではない。`score=threshold` は候補に含む。浮動小数の丸め桁をSQLと参照実装で揃える。

日々の入替えが激しければ、最低維持日数、enter/exitの二重閾値、変更率上限を提案する。前回有効フラグと履歴が必要であり、同梱の単純方式へ実装済みと扱わない。在庫切れ等の安全除外は維持期間より優先する。

## PDCAの記録と承認

評価の接続は [配信状態別の循環](closed-loop-measurement.md)、取得は [広告API取込](ad-platform-import.md) に従う。policyを作った日ではなく、実際のfeed状態が確認できた期間を比較する。API取込がなければ対応可否を調べ、利用価値があれば取得WFも構築する。

各cycleで次を保存する。

- 仮説、主指標とguardrail、変更前後policy、入力snapshot・期間・タイムゾーン、承認者、更新理由。
- eligible母数、NULL・根拠不足、選択件数、前回との入替え率、追加/除外例、在庫・カテゴリ偏り。
- 配信実績があれば商品別表示・クリック・費用・CV・売上、CTR / CVR / CPA / ROASの分子分母・計測範囲・アトリビューション窓。
- 比較は成熟した同じ長さの期間で行い、売上計上遅延、曜日、季節、セール、価格、在庫、予算変更を注記する。

まずshadow modeで候補だけ作り、現行配信に接続しない。可能なら商品群・カテゴリ・市場単位のholdoutやswitchbackを設計する。SKU間の代替・同一親商品間の混入を避ける。単純な前後比較を因果効果・増分と断言しない。

閾値・重みは新policy_versionとして提案→件数/差分preview→承認→小規模検証→昇格の順。予算・入札・campaign・schedule・本番エクスポートは個別の承認対象。失敗時は最後の検証済みsnapshotとpolicyへ戻すが、既に外部送信した内容の取消しを保証しない。

## オフライン参照実装

`scripts/score_reference.py` は正規化済みfeatureの重み・閾値・上限・同点処理だけを検査する。TD SQLエンジン、前処理、購買予測、AI属性、媒体反映の実装ではない。

`examples/policy.json` と `examples/products.json` を使い、新しい出力ファイルへ実行する。

```sh
python3 -I /absolute/skill/scripts/score_reference.py --input /absolute/skill/examples/products.json --policy /absolute/skill/examples/policy.json --output /absolute/new-scores.json
```

顧客向けSQLを生成後、同じ合成データをTDの承認済み検証領域で計算し、この参照結果と比較する。静的検査だけでSQLの正しさを保証しない。
