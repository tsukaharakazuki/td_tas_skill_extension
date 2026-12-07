# 出典・配布上の注意

- 構成と業務手順の参照元は、利用者が指定したtd-tas-cjo-engageおよび同リポジトリのメール関連Skillです。
  https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-tas-cjo-engage
- 本パッケージのPython補助スクリプト・テストは本用途向けの新規実装であり、元SkillのAPI更新用スクリプトや認証実装を同梱しません。
- 製品名・APIフィールド・CLI構文はそれぞれの提供元に属します。公開ドキュメントへの参照をREADME.mdに記載しています。
- 本NOTICEはオープンソースライセンスの付与を意味しません。公開・再配布時の利用条件は配布者が決定し、必要な権利と第三者資料の条件を確認してください。
- 配布物には顧客のメール本文、実環境レスポンス、認証情報、個別workspace設定を含めないでください。

- `beefree_to_design.py` とそのテストは、利用者提供のBeefree→ブロック変換リファレンス（2026-12-07）を基に、入力検証・非上書き・近似変換の報告を整備したもの。元の引き継ぎ資料そのものや顧客の識別情報・本文は同梱しない。

作成支援: Treasure Work

- エディタ経路（`scripts/me.mjs`・`scripts/lib/`・`assets/`・`references/editor-*.md`・`tests/editor/`）は、利用者から提供された `engage-mail-editor`（2026-12-06 版）を統合したもの。統合時に、保存先を案件フォルダ配下に変え、既存テンプレートの直接更新に対する確認を追加した。提供元の条件は、配布者が確認すること。
