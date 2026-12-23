# td-programmatic-ads-pdca

商品フィードを、配信目的に合う商品選定と継続的な改善に使うための対話型Skillです。TDのテーブル・実データの意味を確認し、顧客別のSQL / Workflowを構築します。

## できること

1. **商品選定**: フィードだけで足りない売上・Web関心・在庫等をヒアリングし、商品別マートと0〜1の連続スコアを設計。配信には目的別の0/1優先フラグを使います。
2. **属性拡張**: サイズ等の分類辞書をAIで提案し、承認後はSQLで再現。解釈が必要な情報はAIが根拠付き候補を作り、検証・承認したものをTDへ書き戻す運用を設計します。
3. **Google会話属性**: `question_and_answer`、`document_link`、`related_product`、`item_group_title`、`variant_option`、`popularity_rank` のうち根拠と用途があるものを追加します。
4. **広告API取込**: 既存取込を確認し、なければ利用できる媒体APIの取得WFも構築。Google Ads用にPOST/GAQL・OAuth更新・ページング・RAW保存のひな型を同梱します。
5. **配信状態別PDCA**: 実際のフィード状態と適用期間を保存し、その期間のWeb広告流入・商品・CVと媒体実績を評価。閾値・重み・属性の次案へつなげます。

`popularity_rank` は0〜100で高いほど人気。内部の0〜1 scoreや配信用の0/1とは別です。GoogleのAI検索への掲載や広告の売上増を保証するSkillではありません。

## 使い始める

このフォルダを利用環境のskillsディレクトリへ配置してください。Treasure Workでは同名Skillとして登録して使えます。補助ファイルもフォルダごと含めます。

```
/td-programmatic-ads-pdca
既存の商品フィードを、売上と発売日の鮮度で分類したいです。
新商品育成用と在庫消化用で、別々に優先フラグを付けたいです。
```

最初に対象フィード・目的・媒体・利用できる購買/Web/広告データを確認します。最初から全テーブルやAPIキーを求めません。フィード未作成の場合は [td-datafeed-workflow](../td-datafeed-workflow/) と連携します。独立インストールで相対リンクが開かない場合は [GitHub版](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-datafeed-workflow) を参照してください。

## 同梱物と実装範囲

| パス | 内容 |
|---|---|
| `SKILL.md` | ヒアリングから実装・確認までの実行手順 |
| `references/` | データ契約、RFM/コホート、スコア、AI書戻し、Google、WFと承認 |
| `assets/project-template/` | 正規化済みfeature表からgrowth score/flagを作るSQL・WFの例。書込みは既定で無効 |
| `assets/google-ads-import/` | Google Adsのaccount/campaign/商品/標準Shopping語句/PMax語句を取得するGAQL・専用Python・WF。API読取り/TD書込みとも既定で無効 |
| `assets/evaluation-template/` | 半開の適用区間QA、Web広告接点とAPI日次を状態へ割り当てるSQL例 |
| `examples/` | 架空の商品6件とpolicy |
| `scripts/score_reference.py` | 複数目的のオフライン参照計算。標準ライブラリのみ |
| `tests/` | 参照計算とテンプレートのローカルQA |
| `VALIDATION.md` | 検証結果・未実施項目 |

これは顧客別実装を構築するSkillであり、DB名・JOIN・モデル接続を推測して自動実行する製品ではありません。スコア用WFは単一growth目的の例、広告API用WFはGoogle Ads→RAW候補保存までの別プロジェクトです。購買/Web/RFM/コホート、複数目的TD SQL、AIバッチ、APIの完全成功QA・正規化・期間別評価・次policy接続、Googleフィード出力は、ヒアリング後に顧客環境へ合わせて生成・検証します。

### 循環の設計

**フィード状態確定 → 承認付き反映 → 実適用期間記録 → Webと広告APIの取込・評価 → 改善案 → 承認 → 次の状態** と進めます。検索語句とSKUは別ファクトのまま扱い、PMax語句をPLAだけの実績とは表示しません。API日次データで日中にフィードが切り替わった日は、時間比で按分せず比較から外します。遅延CVは合意した広告接点の状態へ帰属させ、CV発生日の新状態へ付け替えません。

詳しくは [配信状態別の循環](references/closed-loop-measurement.md) と [広告API取込](references/ad-platform-import.md) を参照してください。

添付ホワイトボードは「商品フィード→TDで補完/優先順位/AI拡張→媒体」という設計の参考にしました。顧客の原画像・固有情報は公開用パッケージに含めていません。

## ローカルテスト

```sh
python3 -I /absolute/td-programmatic-ads-pdca/tests/test_score_reference.py
python3 -I /absolute/td-programmatic-ads-pdca/tests/test_templates.py
python3 -I /absolute/td-programmatic-ads-pdca/tests/test_evaluation_templates.py
python3 -I /absolute/td-programmatic-ads-pdca/tests/test_google_ads_import.py
node /absolute/td-programmatic-ads-pdca/tests/test_workflow_guards.cjs
python3 -I /absolute/td-programmatic-ads-pdca/scripts/score_reference.py --input /absolute/td-programmatic-ads-pdca/examples/products.json --policy /absolute/td-programmatic-ads-pdca/examples/policy.json --output /absolute/new-scores.json
```

出力パスは未作成のファイルを指定します。既存ファイルは上書きしません。例ではeligible 5件×20%=最大1件のため、同点のうち商品キー順で `SKU-001` だけが1になります。欠損商品・非対象商品を削除しません。

## 安全性と公開

- TD接続、表作成・上書き、AI外部送信、Workflow push/run、本番feed昇格、媒体変更は実行前に範囲と影響を説明し承認を得ます。
- WF runはdry-runの確認後に明示承認が必要です。TD profileは変更しません。schedule・外部出力は同梱していません。
- 公開物には合成データと汎用仕様だけを含めます。実データ、承認履歴、秘密、添付画像は含めません。
- 公開先: https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-programmatic-ads-pdca

作成支援: [Treasure Work](https://work.treasure.ai/)
