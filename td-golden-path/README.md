# td-golden-path

**流入 → 関心商品 → 商品・サービス回遊 → 購入商品**に絞った、Treasure AI Studio向け分析Skill。

> 現在はローカル実装・合成検証段階です。設定からDigdag／SQLを生成するコンパイラと、集計bundleからHTMLを作るレンダラーがあります。対応入力形・抽出経路等には未対応／未検証部分があります。実機テストは顧客環境のTreasure AI Studioでデプロイから画面表示まで行い、不具合・修正・再テスト結果を出力する運用です。現時点で顧客環境の実機テストは行っていません。

## まず見るもの

- [HTML画面モック](examples/dashboard-design.html) — 架空の1,000注文。3タブと購入前7/30日が切り替わります。
- [設計概要](DESIGN.md) — 目的とスコープ。
- [データ契約](references/data-contract.md) / [分析仕様](references/analysis.md)。
- [更新・復旧](references/operations.md) / [実装計画](references/implementation-plan.md)。
- [検証結果](VALIDATION.md)。

モックはHTMLとしてローカル／Studioで開いてください。GitHub上のHTMLソース表示は画面プレビューではありません。

## 分析内容

### 本体

- 関心商品のみ購入／関心＋他商品購入／他商品のみ購入。
- 単一商品だけの閲覧／複数商品の比較回遊。
- 関心商品×購入商品、閲覧→購入ペア、購入併買。
- 購入時点の新規・既存・不明の比較。

### 依頼時の別レポート

- F1→F2、F4→F5の成熟コホート比較。
- 説明できるクラスタ候補、分類SQL案、施策・商品案内の仮説。

RFM125区分、複数アトリビューション、広告費連携、総合スコア、自動配信は含みません。

## 入力は2モード

| モード | 購入の正 | 制限 |
| --- | --- | --- |
| web_only | Web CV | Thanks URLだけなら購入商品は通常不明。注文IDなしは観測CVで、実注文Fではない |
| purchase_join | 有効な別購買データ | Web CVなしの注文も保持。注文・会員ID等の対応を確認する |

**商品欠損・Web未接続・履歴不足は別物です。** 不明を他商品購入や新規として数えません。
購入前7/30日と、日次の7日洗い替えも別の設定です。

## 仕組み

```text
初回Hive全履歴整形／日次7日洗い替え
  ↓ ステージQA後にDELETE＋INSERT
正規化Web・注文・明細
  ↓ 購入前7/30日を参照
共通経路・商品マート
  ↓ run単位QA・公開判定
StudioでHTMLを生成／更新
```

画面は全体像／商品のつながり／新規・既存の3タブと常設QA。
WFとHTML更新は別処理。初版のHTML定期自動更新は含みません。

## 設定と導入の設計

1. [ヒアリング](references/hearing.md)で日時・粒度・キー・購入の正を確定。
2. [設定例](templates/project/config/project.example.json)から導入先 `config/project.json` を作成。
3. [設定契約](references/configuration.md)と [DAG](templates/project/workflow.plan.json)に沿ってWF・SQLを実装。
4. 境界fixture、TD少期間、全量相当を検証し、承認後にデプロイ・実行。
5. QA成功した同一runの集計からHTMLを更新。

例示configは未確定値を含むため実行不可です。認証・profile・siteをテンプレートに埋め込みません。
参照Skillは同じリポジトリの `td-sql-workflow-reference` と `td-tas-dashboard-template`。兄弟フォルダ未導入時の取得を手順化します。

## 顧客環境のTreasure AI Studioでテストする

実機検証は顧客環境のStudioで行います。この開発チャットへの顧客DB・生データ提出は不要です。

- [Studioに渡す依頼文](templates/project/docs/STUDIO_TEST_REQUEST.md)
- [E2Eテスト・不具合対応・返却形式](references/studio-testing.md)
- [修正報告Markdownひな形](templates/project/docs/TEST_REPORT.template.md)
- [機械可読の要約JSONひな形](templates/project/docs/TEST_SUMMARY.example.json)

コンパイラはこれらを生成プロジェクトの `docs/` に同梱します。ファイル配置だけでテストや外部送信は実行しません。
Studioには承認後に初回・日次・再実行・QA・集計抽出・HTML表示まで確認させ、不具合があれば最小diff・エラー・展開後SQL・型情報・期待／実測・途中更新・再テストを出力させます。
返却候補は `reports/acceptance/<test-id>/handoff/` に分け、匿名化と人のレビュー後にだけ共有します。不具合なし・中断時も結果を記録します。

## ローカルの設計検査

Python標準ライブラリだけを使い、TD・GitHubへの書込やネットワーク通信を行いません。

```text
python3 -I scripts/check_design.py
python3 -I -m unittest discover -s tests -v
```

これは設定・DAG・リンク・参照fixtureの検査であり、TD SQLやWorkflow実行成功の証明ではありません。

## 配布先

https://github.com/tsukaharakazuki/td_tas_skill_extension の `td-golden-path/` として追加予定。
[公開手順](references/publishing.md)と `marketplace-entry.json` を用意しています。現時点でcommit・push・公開はしていません。
顧客設定、実データ、実データHTMLは配布物へ入れません。

作成: Treasure Work
