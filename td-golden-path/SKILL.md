---
name: td-golden-path
description: Use when the user wants to analyze inflow to landing products, product browsing and final purchases with Treasure Data, including ゴールデンパス分析, 流入商品と購入商品の比較, 回遊と購買, 閲覧購買バスケット, F1からF2, F4からF5, or td-golden-path. Supports web-only CV or authoritative purchase joins, 7/30-day lookbacks, Hive normalization, QA-gated HTML updates in Treasure AI Studio, and on-demand cluster and action suggestions. Does not run campaigns or calculate ad attribution scores.
---

# td-golden-path

流入 → 最初に確認できた関心商品 → 商品・サービス回遊 → 購入商品を分析する。
利用者の言語で応答する。既存の別Skillを変更・複製せず、このSkillの範囲で構築する。

## 配布段階と安全境界

**この版はローカル実装・合成検証段階。生成器・SQL・HTMLレンダラーはあるが、顧客環境でのTD実機検証は未実施。**
`templates/project/workflow.plan.json` から `scripts/compile_project.py` が `.dig` とSQLを生成する。
ローカル検査を、TD実機成功・すべての入力形に対応済みと説明しない。未対応能力を先に確認する。
実機テストは顧客環境のTreasure AI Studioで行い、[テスト・修正報告手順](references/studio-testing.md)に従う。

- 現在のTD profileを切り替えたり `--profile` で上書きしない。
- 認証エラーはTreasure WorkのSettings → Add Account / Re-authenticateへ案内する。
- 読み取りクエリも対象期間・負荷・承認範囲を確認する。サンプルに `LIMIT` があっても全表集計が軽いとはみなさない。
- TD書き込み・DELETE・push・schedule変更の前に対象と影響を説明して確認する。
- `tdx wf run` は `--dry-run` → 処理・外部送信・規模の説明 → 明示承認の順とする。コマンド構文は現行 `--help` で確認する。
- GitHub公開・外部共有は別の承認事項。顧客設定、実テーブル名、APIキー、抽出データ、実データ入りHTMLを公開しない。
- 配信、CRM更新、セグメント登録を実行しない。提案とSQL案の生成までとする。

## 最初に行うこと

1. 導入先プロジェクトの `MEMORY.md` と `config/project.json` があれば読み、確定事項を再質問しない。
2. 新規構築／最新化／追加分析／設定変更のどれかを判定する。
3. 新規なら [ヒアリング](references/hearing.md)の必須項目を少数ずつ確認する。
4. `web_only` または `purchase_join` を明示的に選ぶ。Web CVがあっても、購買テーブルを正にする要望なら後者にする。
5. 対象のDB・テーブルが提示されたら、許可された範囲のスキーマ・少期間サンプルで日時・粒度・キーを確認する。

## 構築の流れ

### 1. データ契約を確定する

[データ契約](references/data-contract.md)に従い、次を確定する。

- Webの実イベント日時、購買の実購入日時とtimezone。ソースのTD `time` を自動採用しない。
- WebイベントID、Cookie、会員ID、セッションID、注文キー、明細キー、訂正・取消の表現。
- 閲覧と購買で比較する商品粒度。SKUと品番を混ぜない。
- Web CVの商品データの有無・完全性、購買履歴の充足、JOIN可能範囲。
- 不足項目はNULL・unknown・未確認として扱い、推測で埋めない。

### 2. 設定案と確認結果を提示する

`templates/project/config/project.example.json` を基に、顧客ごとの `config/project.json` を作る。
表現はJSONだが設定ファイルとして扱い、CLIの実行時パラメータで挙動を変えない。
SQL式はソース正規化用Hive式。Trino式をそのまま混在させない。
`config-schema.json` は設定項目の契約。例示値と `__SET_ME__` は本番値ではない。

以下を提示して確認を取る。

- 採用モード、購入の正、対象期間、出力先、必要な読取・書込範囲。
- 取得できる分析／できない分析、未確認事項、初回全履歴処理の規模。
- 通常7日洗い替え、7/30日参照、遅延・訂正時の再処理方針。

### 3. Workflowを実装・検証する

[更新・復旧仕様](references/operations.md)と `workflow.plan.json` を処理契約として使う。
SQL・Workflowの構文は同リポジトリの `td-sql-workflow-reference` を参照する。
兄弟Skillが未配置なら、インストール先を確認するか、利用者が指定したリポジトリの資料を読み取る。兄弟ディレクトリの存在を決めつけない。

- 正規化はHiveを標準にする。DELETEはTrino（Workflow上のengine値は `presto`）。
- HiveでWITH＋WF出力を使う場合、CTE後・最終SELECT直前に `-- DIGDAG_INSERT_LINE` を置く。
- ステージ作成・QAをDELETE前に完了し、同一範囲の再DELETE＋再INSERTで復旧できるようにする。
- マートはrun単位で作り、全QA成功後だけ公開対象とする。失敗runの一部を混ぜない。
- 静的確認 → 境界合成データ → 少期間の隔離出力 → 本番相当の順で検証する。
- 初回全量・日次・期間再構築は設定で選ぶ。scheduleは明示承認まで有効にしない。
- 実機確認は顧客環境のStudioで行う。この開発チャットへの顧客データ提出を前提にしない。

### 4. HTMLを作成・更新する

[画面契約](references/dashboard.md)に従う。
`td-tas-dashboard-template/template.html` を出発点とし、公式SVG・ブランド変数・フッターを維持する。
導入先にテンプレートがなければ、公開済みの同テンプレートを取得してプロジェクト内へ固定配置し、参照revisionを記録する。実行時に毎回mainから取得しない。

- 3タブは全体像／商品のつながり／新規・既存。
- 成功した同一runの集計・QA・メタデータだけを取得する。
- 7日と30日は切替であり合算しない。購入注文ベースの構成比をCVRと呼ばない。
- 不明・部分欠損・未接続・分母・履歴不足を表示する。
- 個人ID・注文ID・クエリ付き生URLをHTMLに埋め込まない。外部JSを読み込まない。
- 更新失敗時は前回成功HTMLを残す。WF実行だけでHTMLが自動更新されるとは説明しない。
- `examples/dashboard-design.html` は架空データによる設計モックであり実績ではない。

### 5. Studioで最後までテストし、修正報告を出す

[実機テスト手順](references/studio-testing.md)と、生成先 `docs/STUDIO_TEST_REQUEST.md` を読む。

- 承認後にデプロイ→初回／日次／再実行→QA→集計抽出・bundle→HTML生成・Studio表示まで確認する。実機で未到達なら成功としない。
- 失敗時はエラーだけでなく、Skill元revision、失敗タスク、実ジョブの展開後SQLと型、期待／実測、途中のDELETE/INSERT、修正差分、後続再テストを記録する。
- 生成SQLだけの応急処置なら、恒久修正すべきPython／テンプレート／設定も示す。ゲートや分析定義を勝手に弱めない。
- 中断・未修正・原因不明・不具合なしでも、導入先 `reports/acceptance/<test-id>/` にreport.mdとsummary.jsonを出す。
- 顧客内の原本internal/と返却候補handoff/を分け、差分・最小合成repro・安全に編集した証拠だけを返却候補にする。
- 秘密・個人ID・実DB/table等を除去し、人のレビューまではready_to_share=false。自動送信・GitHub公開をしない。
- 最終回答は到達点・未解決件数・再テスト・保存先・匿名化レビュー状況・必要な承認を示す。

## 分析時に守る定義

[分析仕様](references/analysis.md)を参照する。

- 着地ページと最初の閲覧商品を分離し、関心の推定根拠を表示する。
- 関心商品のみ／関心＋他商品／他商品のみを排他的に分類する。購入商品の部分欠損を確定分類しない。
- DISTINCT閲覧商品数で単品閲覧と比較回遊を分ける。
- 閲覧→購買と購入併買は別の母集団・別の関係として集計する。
- 注文明細数をFrequencyにしない。注文時点の過去注文履歴で新規・既存を判定する。
- Thanks URLだけで購入商品を推定しない。期間内初回を生涯F1と呼ばない。

## 依頼時だけ行う追加分析

- F1→F2／F4→F5を別コホート・同じ追跡期間で分析し、未成熟対象を分母から分離する。
- クラスタ候補は件数・特徴・欠損・重複を確認して、説明可能な分類とSQL案を提示する。
- 実績分類と施策用分類を区別する。施策用SQLに基準日より未来の購買結果を使わない。
- 施策は観測事実→仮説→対象→商品・訴求→検証指標の順で示し、効果を断定しない。

## 報告と引き継ぎ

毎回、次の形で報告する。

1. 実施内容と結果。設計／静的確認／合成検証／TD実行のどこまでか。
2. 購入の正、対象期間、run、取得できた分析と制限。
3. QA結果、未確認事項、次の安全な一手。
4. 生成ファイルと閲覧先。TD書き込み・外部送信の有無。

導入先 `MEMORY.md` に確定設定・根拠・未確認・次の作業を追記する。Skill配布フォルダに顧客の運用状態を書かない。

## 参照先

- [概要](README.md) / [設計概要](DESIGN.md)
- [実装・検証計画](references/implementation-plan.md) / [公開手順](references/publishing.md)

作成: Treasure Work
