# 検証記録

## 範囲

ローカルの設計検査、Workflow／SQL生成、共通分析SQLの合成データ検証、HTMLレンダラー、Studio向けの実機テスト・修正報告文書を対象とする。
顧客環境のデプロイ・TD実機E2Eは未実施。下記の初期設計段階の結果は履歴であり、最新の追加結果は末尾に記録する。

## 検査方法

- `python3 -I scripts/check_design.py`: 設定の構造、非実行DAGの順序とQAゲート、文書リンク、Skill frontmatter、外部JS禁止・ブランド・架空表示。
- `python3 -I -m unittest discover -s tests -v`: 上記チェックの異常系と、独立した小さな参照fixtureの意味確認。
- ブラウザ: 3タブ、7/30日、QA、固定の購入併買、390pxの表示。

## 実行結果（2026-12-04）

- オフライン設計チェック: PASS。
- Python unittest: **19件すべてPASS**。TD SQLではなく構造checkerと参照fixtureのテスト。
- ブラウザ: 7日で全1,000／接続800／分類700、30日で全1,000／接続900／分類840。両方で合成QA6項目PASS。
- 購入併買: 母集団940注文、7/30切替で表全体が変化しないことを確認。
- 3タブ: それぞれ選択状態が切り替わり、可視パネルが常に1つ。
- 1440pxと390px: 各タブでページ全体の横はみ出しなし。表は内部スクロール。デスクトップ・モバイルのスクリーンショットも目視確認。
- 外部JavaScript: 0件。最終リロード後のconsole error/warning: 0件。
- 初回ブラウザ検査ではfavicon.icoの404が1件あったため、空のdata faviconを指定して修正し、再検査済み。
- 画像: `examples/dashboard-desktop.png`、`examples/dashboard-mobile.png`。

これらはG0と架空画面の確認。G1以降の生成SQL検証・TD実機検証は未実施。

## 検査の限界

- check_design.pyは使用中のJSON Schemaキーワードだけを扱う構造checkerで、完全なJSON Schema実装ではない。
- 設定例のプレースホルダは設計段階では許容し、運用可能という意味ではない。
- 参照fixtureはPythonで期待値を説明するもので、生成TD SQLを実行するテストではない。
- モックは集約した架空データで、実データの型・件数・日時・JOIN品質を検証しない。
- TDアクセス、書き込み、削除、push、Workflow実行、schedule設定、GitHubへの変更・公開は行っていない。

作成: Treasure Work

## 実装の検証（ローカル・合成データのみ）

- 生成器: `scripts/compile_project.py` が確認済み `project.json` から、`golden_path.dig`、SQL、`config/params.yml`、`tdx.json`（workflow_projectのみ）を生成する。TDへの接続・push・実行・スケジュール設定はしない。
- 合成fixture: `tests/fixtures/synthetic_purchase_join.json` と `synthetic_web_only.json`。表名・列名・商品名はすべて架空。
- 未確定の例（`project.example.json`）は validation で拒否されることを確認。
- `python3 -I -m unittest discover -s tests`: 標準ライブラリのみで88件中、sqlglot・PyYAMLを使う21件はスキップ。
- `.venv/bin/python3 -I -m unittest discover -s tests`: 88件すべて合格。内容は、未置換プレースホルダなし、tdx.jsonがプロジェクトポインタのみ、--profile/site/-pなし、schedule無効、publish既定false、各gateが書込より前、web_onlyに購入明細ステージなし、マートのDIGDAG_INSERT_LINEの個数、dig のYAML構文、生成SQLがHive/Trinoの方言として構文解析できること。
- 構文解析（sqlglot）は文の形式確認まで。Hive/Trino/TDの実行結果、TD関数の意味、DELETE/INSERTの挙動、td_ddl の作成動作は未検証。

### まだ検証していないこと

- 生成SQLの**意味**（正規化の結果が設計どおりか）をDuckDB等で実行した検証。
- TD上の少期間実行、性能、同時実行の排他、失敗後の再実行。
- 初回のtd_ddl作成後に、テーブルスキーマなしでinsert_intoが成立するか。
- `${moment(...).startOf('day').unix()}` などのDigdag式が対象のDigdagで期待どおり評価されるか。
- source_snapshot は現時点では実行ID（run_${session_id}）で、ソース側の実スナップショットではない。

## 顧客環境Studioでの実機テスト・修正報告の同梱

- 実機テストは顧客環境のTreasure AI Studioで実施し、デプロイ→Workflow→QA→集計抽出→HTML表示までを確認する運用とした。実機テストはまだ行っていない。
- `references/studio-testing.md` にE01〜E12のチェック、承認、停止／修正、原本と返却候補の分離、匿名化、返却内容を定義した。
- `templates/project/docs/` にStudioへの依頼文、Markdown修正報告、JSON要約のひな形を追加した。
- 生成器は手順ガイドを含む4ファイルを生成先docsへ配置するだけで、テストや外部送信を実行しない。
- 追加テスト: 両入力モードの生成先に4ファイルが原文どおり同梱されること、未実施・未レビュー・未共有が初期状態であること、再コンパイルしても既存の顧客受入報告を上書きしないこと。
- 実行結果: 設計チェックPASS、標準ライブラリでは95件中23件skipで残りPASS、ローカル`.venv`では**95件すべてPASS**。
- 合成分析SQLの実行テストは含むが、ソース正規化SQLを含めた顧客環境E2E成功を意味しない。顧客データの取得・TD変更・GitHub公開は行っていない。
