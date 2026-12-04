# 導入先プロジェクトのひな形

設定・SQLテンプレートと実行プロジェクト生成用DAG、およびStudioでの実機テスト依頼・報告ひな形です。生成物は顧客環境のStudioで実機検証するまで、本番稼働確認済みとは扱いません。

完成後は、この内容をインストール済みSkillとは別の、利用者が選んだ作業フォルダへ配置します。

- config/project.json: config/project.example.jsonを基に確定した顧客設定。
- config/params.yml: 検証済みproject.jsonから生成するWF設定（未実装）。
- golden_path.dig、queries/: 設計DAGを実装するファイル群（未実装）。
- tdx.json: workflow_projectとdatabaseだけを記録。profile/siteを上書きしない（未生成）。
- MEMORY.md: 確定値・根拠・未確認・次の作業。
- reports/<run_id>/: QAを通過した集計bundleとHTML（未生成）。

workflow.plan.json自体はTDへpush・実行しません。生成器が `.dig` とSQLを出力します。

## Studioでの実機テストと返却

生成先 `docs/` にSTUDIO_TEST_REQUEST.md（Studioへ渡す依頼文）、STUDIO_TEST_GUIDE.md（E2E手順）、TEST_REPORT.template.md、TEST_SUMMARY.example.jsonを配置します。
手順に従って承認後にデプロイからHTML表示までテストし、結果は `reports/acceptance/<test-id>/` に保存してください。
不具合の修正差分・原因エラー・展開後SQL・型・期待／実測・再テストをまとめ、原本internal/と匿名化した返却候補handoff/を分離します。レビュー前は共有せず、外部送信は別承認です。
依頼文の同梱はテスト実行・削除・公開の自動承認ではありません。

## 初期状態

- source_mode=purchase_joinは例で、導入時に選択する。
- release_stage=design、publish=false。
- 日次scheduleは未設定・無効。
- 日時の意味、注文粒度、ID対応、商品粒度、金額、返品を確認してから実装する。
- 初回全履歴処理、TD書込・DELETE・push・runは影響と費用を説明して承認後。

顧客設定・MEMORY・実データ・HTMLをSkill公開リポジトリへ戻さない。

作成: Treasure Work
