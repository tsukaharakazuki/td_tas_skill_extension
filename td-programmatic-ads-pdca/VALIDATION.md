# 検証記録

確認日: 2026-12-23。作成支援: [Treasure Work](https://work.treasure.ai/)。

## 実施済み

| 項目 | 結果・範囲 |
|---|---|
| Python参照計算 | 42テスト成功。重み、NULL、不正値、同点、閾値、上限0、複数目的、並び順、CLIの上書き拒否等 |
| SQLテンプレートのロジック | 17テスト成功。SQLiteの互換SELECT部分とPython参照値を比較し、QAの重複・欠損・出力改変検知を確認 |
| Google Ads import | 21テスト成功。OAuth/POST/headers、pageToken、401更新、429 retry、上限/失敗の停止、redaction、全完了後append、空結果manifest、query版、run ID、TD sinkをすべてmockで検証 |
| 適用期間の論理 | 16テスト成功。半開境界、重複/逆転/未知区間、scope分離、API日の途中切替、可変日長の入力、Web接点基準、queryとSKUの非結合を確認 |
| Workflow guard | Node.jsで35チェック成功。承認フラグの型、時刻、識別子、非有限値、負の重み、上限率等 |
| YAML | RubyのYAML parserでSKILL.md frontmatter、main.dig、params.ymlの構文を確認 |
| パッケージ | 相対リンク、参照SQLパス、Skill本体200行未満、cacheファイルなしを確認 |
| 最新資料 | td-datafeed-workflow、td-sql-workflow-reference、td-skillsの必要章、Google6属性とMerchant APIの資料を確認。revisionはreferences/sources.md |
| CLI仕様 | 現環境の `tdx wf --help` と `tdx wf run --help` を確認。runのdry-runが存在し、standalone validateはなかった |

## 再実行

```sh
python3 -I /absolute/skill/tests/test_score_reference.py
python3 -I /absolute/skill/tests/test_templates.py
python3 -I /absolute/skill/tests/test_google_ads_import.py
python3 -I /absolute/skill/tests/test_evaluation_templates.py
node /absolute/skill/tests/test_workflow_guards.cjs
```

Pythonのテストは標準ライブラリのみで計96テスト成功。JS guard検査にはNode.jsを使う。上記テストは外部通信をmockし、TDや外部サービスへ接続しない。実取込のpytd/pandas依存とOAuth・API・TD権限は顧客環境で別途確認する。

## 解釈の限界

- SQLiteによる検証は **TD Trinoの構文・型・DECIMAL・NaN・collationの検証ではない**。SQLがTDで実行成功したとは言わない。
- capacityはTD SQLではDECIMAL、Pythonでは10進表記由来の有理数を使う。SQLiteではDECIMALの精度を再現しないため、テンプレートがDECIMALを使用することを構造確認し、数値境界はPython参照テストで確認した。TD実機で0.57×100=57等を照合すること。
- Node.jsはTD DigdagのJavaScript engineではない。YAML parseもoperator・式のTD上での実行を保証しない。
- scorerのNULL判定はeligibility判定より先。必須featureが欠ける非対象商品はinsufficient_features、その他の非対象はineligibleで、いずれもflag=0。
- スコアWFはgrowth目的の例。別途Google Ads→RAW候補保存のWFを追加したが、全cycleは自動接続していない。ソース別JOIN、RFM/コホート、複数目的TD SQL、AIバッチ/import、API manifest受理・正規化/期間成績/次policy接続、Google feed serializerは顧客別に生成する。
- API取込はmockのみ。GAQLの全選択列の組合せ、OAuth、quota、実ネットワーク応答、pytdロード、Custom Script image、適用時刻の観測を実機確認していない。APIのv26 field referenceを読んだことと、実queryの受理成功は区別する。
- DSTテストは23時間分の境界を与えて割当を確認したもので、timezone変換そのものを検証したものではない。

## 未実施

- 顧客データ・TDテーブルへの接続、読取りクエリ、SQL実機実行、書込み、Workflow push/run。
- AI商品候補の実生成、バッチ費用測定、TDへの実import。
- Google公式TSV ZIPの実読込み、Merchant Center preview、API送信、媒体での受理・反映・性能評価。
- 既存広告設定の変更、配信、schedule登録、本番出力。
- Google Ads APIの実アカウント認証、GAQLの実行、広告実績のTD取込。

## 顧客環境で追加するQA

購入明細と注文総額の差、返品・取消、通貨、在庫あり日、発売前・発売日欠損、遅延データ、URLの商品対応、JOIN照合率・売上保存、初回判定の履歴不足、未経過コホート、商品キーの非ASCII同点順、AI根拠の正しさ、未知サイズ、入力版の陳腐化、Google複合属性の特殊文字を確認する。

本番データや外部媒体に接続する前に、schema、対象数・期間・書込み先、費用、副作用を示して承認を得る。実機未実行の状態を隠さない。
