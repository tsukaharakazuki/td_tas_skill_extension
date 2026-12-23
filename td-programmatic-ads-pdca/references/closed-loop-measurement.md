# 配信状態・Web・広告APIを使うPDCA循環

## 評価の単位を「実際に適用したフィード状態」にする

policy_versionだけでは足りない。同じ重みでも商品・在庫・AI属性が変わるため、実際に出した全商品・全値を不変の `feed_state_id` として保存する。スコア設定、拡張辞書/モデル/プロンプト版、SKU別フラグ、媒体別出力列、媒体側のラベル利用・campaign設定の版を対応させる。

`deployment_id` は1回の反映操作。rollbackで同じfeed_state_idを再利用しても、新しいdeployment_idと期間を作る。過去の評価対象を後から書き換えない。

```
フィード状態・policyを確定
 → 承認付き連携
 → 媒体の処理結果・実反映を確認し適用期間を記録
 → 期間内の広告流入・商品閲覧・CVをWebで集計
 ＋ 広告APIで商品実績 / 検索語句 / campaign全体を別々に取得
 → 粒度・期間・遅延・欠損を揃えて評価
 → 改善仮説と新policy/属性候補
 → 件数・コスト・差分preview → 承認 → 次の状態へ
```

## 適用履歴の契約

| 表 | 主な列と役割 |
|---|---|
| `feed_states` | feed_state_id、snapshot、policy_version、拡張版、作成時刻。全内容の参照先 |
| `feed_state_products` | feed_state_id × product_key × market/language/feed_label。実際の列値とフラグ |
| `feed_deployments` | deployment_id、feed_state_id、scope_key、planned/exported/accepted/applied/failed、exported_at、accepted_at、observed_applied_at、evidence、certainty |
| `feed_applied_intervals` | scope_key、deployment_id、feed_state_id、effective_from、effective_to、confirmed。時刻はUTC Unix秒、区間は半開 `[from,to)` |
| `media_settings_history` | campaign/商品グループ/予算/入札/ラベル利用の設定版と適用時刻 |
| `pdca_evaluation_runs` | 評価版、状態/適用区間、広告抽出run、Web/購買snapshot、窓・timezone・指標定義、成熟度、除外理由、承認 |

scope_keyは媒体・アカウント・データソース・市場・言語等、同時に一つの状態が有効になる範囲。必要ならSKU単位に狭める。同じscopeの重複区間は停止、隙間はunknown、境界一致は後の区間へ入れる。未確認区間をconfirmedへ自動昇格しない。

ファイル生成時刻、SFTP成功、API受付成功は広告での適用時刻ではない。媒体の処理・エラー・商品別診断などで観測できた時刻と精度を保存する。媒体が商品別に非同期反映するなら全体が一瞬で切り替わったと仮定しない。不明な遷移期間はunknown / transitionとして除外する。状態との時間的一致は、各impressionが新しい属性を使ったことの証明ではない。

## Web側の広告流入→商品→CV

- td-js-sdkログの着地URL・referrer・UTM・クリック識別子・時刻・session/Cookie・商品イベント・注文IDを確認する。設定済みのValueTrack等でcampaign/adgroup/product IDを取得できるか確認する。未取得のIDは補完できたと偽らない。
- gclid / gbraid / wbraidは利用可能・同意済みの場合だけ保持し、内部の形式からcampaignや検索語句を復号・推測しない。集計型広告APIの全行とclick IDでJOINできるとは想定しない。
- UTMだけの場合はmedium/source/campaign対応を検証し、単なる全Web PVと広告流入を分ける。`utm_term`を実検索語句と断定しない。
- 広告でクリックした商品、LPの商品、閲覧した商品、購入した商品を別列にする。1セッションで複数商品を閲覧・購入しても、流入sessionや注文総額を繰返し加算しない。
- session起点/最終広告クリック/接点配分等のアトリビューションとlookbackを合意する。**選んだ広告接点時刻でfeed_stateを割り当て、その後のCVへ引き継ぐ**。CV発生時点の新feed状態へ付け替えない。広告接点不明はunknownとする。
- 同意拒否、クロスデバイス、ブラウザ制限、URL欠損、計測遅延をcoverageとして示す。Webで観測した購入と媒体の帰属CVは別指標にする。

## API日次データと期間境界

Adsのreport dateはアカウントのtimezoneで解釈する。IANA timezoneを取得し、各日の開始/終了を個別にUTCへ変換する。DST日を常に86,400秒としない。GAQLのBETWEENは両端を含むが、TD内部の期間は半開とし、終端の変換を明示する。

- 日次実績をfeed状態へ割り当てるのは、そのローカル日全体が一つのconfirmed区間に含まれる場合だけ。
- 日中に状態が切り替わる日や、一部に未確認・欠損区間がある日はmixed_or_unknownとして既定で比較から外す。単純な時間比でcost/CVを按分しない。
- 時間別指標が本当にAPIで取得でき、組合せも互換である場合だけ粒度を細かくする。取得できないhourやSKU×検索語句を創作しない。
- Webのイベント時刻では細かな割当ができても、API側が日次なら日次の限界を残す。データの細かさを揃えるために擬似的な精度を作らない。

`assets/evaluation-template/` に区間・イベント・日次割当SQLを示す。実テーブルの列・キーが未確定なので、顧客別に生成してQAするための例であり、そのままの自動配信WFではない。

## CV成熟度と数値の比較

- 通常の媒体CV指標は広告接点日の集計か、CV発生日の集計かを仕様で確認し、列名にbasisを残す。両者を混ぜない。媒体CVは小数になり得るため整数へ丸めない。
- APIは遡ってCV/価値が改定され得る。lookback窓と反映遅延を合意し、毎回直近N日を再取得する。最新の**完全成功した窓**で置換し、累積appendのSUMにしない。
- 比較する状態ごとに、同じ長さで成熟度の揃った接点期間とCV追跡窓を設ける。未成熟はprovisionalとして次回再評価する。
- 媒体のconversion valueと、POSのSKU純売上は同一ではない。注文全体価値の帰属、計測窓、返品、view-through、モデリング、通貨・税を区別する。
- Web CVと媒体CVを加算しない。コストは媒体、Webで観測したCVは別系列として扱い、定義を併記した派生指標のみ作る。

## 次cycleへの反映

商品別費用・露出・CVから「低露出で判定不能」「クリック後に離脱」「在庫制約」「高鮮度かつ効率良好」等を根拠とともに分ける。検索語句はcampaign/カテゴリの需要仮説・属性/Q&A候補へ利用するが、特定SKUで観測したqueryとはしない。

媒体指標を次のscoreに使う場合、feature_as_ofより未来のCVを混ぜない。学習期間と評価期間を分け、表示機会を得た商品だけが有利になるfeedback loopを確認する。新商品探索枠やholdoutは予算上限付きで提案し、勝手に開始しない。

新policy・属性を提案したら、対象商品数・入替え率・予算/カテゴリ偏り・根拠・予想する変化・検証期間をpreviewし、人の承認後に次deploymentへ進める。媒体からの結果が来るまで待つだけでなく、未成熟・API失敗・データ欠損なら「変更しない」という判断も残す。
