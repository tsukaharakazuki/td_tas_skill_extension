# td_tas_skill_extension

Treasure Data / Treasure AI Studio 向けの Claude スキル・プラグイン集です。

## 解説ページ

| モジュール | 解説ページ |
|---|---|
| [td-crm-pdca-automation](./td-crm-pdca-automation) | [CRM施策PDCA Skill 活用ガイド](https://tsukaharakazuki.github.io/td_tas_skill_extension/td-crm-pdca-automation/) |
| [recommendation-engine-workflow](./recommendation-engine-workflow) | [レコメンドWorkflow活用ガイド](https://tsukaharakazuki.github.io/td_tas_skill_extension/recommendation-engine-workflow/) |

## Skillパッケージ

| フォルダ | 内容 |
|---|---|
| [customer-slide-skill-builder](./customer-slide-skill-builder) | ロゴ・企業カラー・既存PPTX／Googleスライドから企業別スライド作成Skillを生成。最小5枚のクリーン見本、人のデザイン承認、オンデマンド拡張、150MB未満の容量ゲートを備える（TD社内テンプレートは同梱せず、Studio実機未検証） |
| [td-id-unification-setup](./td-id-unification-setup) | 非エンジニアと対話し、information_schemaとマスク済みSQLサンプルから入力/照合キーを提案。公式ID Unification WF・日本語Excel設定台帳・オフラインHTML列リネージュを生成するSkill（実行承認制、ローカル検証済・TD実機未実行） |
| [td-skills-compact](./td-skills-compact) | Claude Desktopにドラッグ&ドロップで追加できるTD向けSkill 23個(SQL / tdx / Workflow) |
| [td-ad-purchase-analytics](./td-ad-purchase-analytics) | 広告からの新規Cookie獲得・会員化・長期購買を追跡し、TD WorkflowとブランドHTMLダッシュボードを構築するSkill |
| [td-programmatic-ads-pdca](./td-programmatic-ads-pdca) | 商品フィードの0〜1スコア/配信用0/1、AI属性/Google会話属性に加え、Google Ads等のAPI取込WFと実適用期間別のWeb・媒体実績による承認制PDCAを構築するSkill（ローカル/mock検証済・TD/媒体実機未実行） |
| [cart-browser-abandonment-workflow](./cart-browser-abandonment-workflow) | カート放棄のみ／ブラウザ放棄のみ／両方をヒアリングで選び、共通設定・購入除外・頻度キャップを備えたメール配信Workflowを構築するSkill |
| [td-sql-workflow-reference](./td-sql-workflow-reference) | TD SQL作成・Trino/Hive移行・メモリエラー・Digdagデバッグを統合し、意味互換QAとオフライン補助チェックを備えるSkill |
| [td2td-region-migration-builder](./td2td-region-migration-builder) | US (us01) → Tokyo (jp01) のテーブル移行を支援するSkill。移行候補とLast Importの確認、Hiveによる全件転送、25表単位の独立バッチ生成（1,000タスク上限対策）、移行完了ログと安全な復旧手順を含む（転送は承認制・既定で無効） |
| [td-tas-cjo-engage](./td-tas-cjo-engage) | Treasure AI StudioでCJOジャーニーの新規作成・改修（テストジャーニー必須）とEngage Studioの契約確認・セットアップ・メール（AOC / テンプレート / プレーンテキスト）を行うSkill |
| [td-engage-studio-analytics-builder](./td-engage-studio-analytics-builder) | Engage Studio（メール / LINE）の配信結果を全体・メッセージ単位で集計するWFを構築し、TDブランドのHTMLダッシュボードと日次HTMLメールレポートを作るSkill |
| [td-engage-line-creator](./td-engage-line-creator) | AI StudioのチャットとiframeエディタでLINEコンテンツを作成。ネイティブText v2・Imagemap、Flex代替、コピー下書き保存、Campaign YAMLと承認付き新規下書き登録手順、グリッド＋タブのリッチメニューを提供。紐付けはYAML準備・dry-runまで（配信・起動・本番紐付けなし。FlexはCLI対応状況により手動貼付） |
| [td-wf-line-creator](./td-wf-line-creator) | Engage Studioを使わない企業向け。同じiframeエディタでLINEの全メッセージ型（テキスト・LINE絵文字・スタンプ・画像・動画・音声・位置情報・クーポン・イメージマップ・テンプレート・Flex）とリッチメニューを作り、Treasure Workflow（PythonでMessaging APIを直接呼ぶ）で送信。初期設定ヒアリング、Audience Studioの変数・セグメントSQL、送信ログ`store_messaging_api`、UTM・ハッシュ化したクリックKEYでのLINE UID↔会員ID突合、テスト送信（dry-run→承認）と承認制の本番を提供（ローカル検証済・TD/LINE実機未実行） |
| [td-engage-personalization-setup](./td-engage-personalization-setup) | 非エンジニアのマーケター向けに、MasterTableを一意IDとフィルター列に絞り、メール・同意などをPSのアトリビュートへ登録する推奨構成と、Parent Segment・Engage Workspace・Personalization／RTを図解で比較し、設定支援と既存TD SDK Skillへの引継ぎを行うSkillセット（公開資料で未確認の仕様は確認ゲート化） |
| [td-js-sdk-creator](./td-js-sdk-creator) | Personalization Studio・独自RT 2.0・通常計測の用途を確認し、td-js-sdk／td-web-sdk／Publicブラウザ直接API／サーバー中継を選択。GTMタグ・ID Sync・PAPI連携・SDK移行を支援するSkill |
| [td-pbp-policy-builder](./td-pbp-policy-builder) | 既存PBPを読み取り専用で棚卸し・日本語要約・Excel化し、ユースケース別の対話で新規ポリシーを設計するSkill。希望時はGoogle Sheets、承認後のみ新規・未割当ポリシーをAPI作成（既存変更・利用者割当なし） |
| [td-column-level-access-control](./td-column-level-access-control) | information_schemaで全DBの列を棚卸しし、実値を出さないサンプル確認とAIの個人情報候補（要人確認）からPIIタグを設計。Saved Query / WF（実行ログ）/ Connectorの作成元を再開可能に調査し、DROP→CREATEでタグが消える処理の修正案、承認後のタグ設定、ポリシー×ユーザー×タグのExcel報告まで行うSkill |
| [td-golden-path](./td-golden-path) | 流入 → 関心商品 → 回遊 → 購入の道筋を、Web CVまたは購買データとの結合で分析し、7日・30日の購入前経路、閲覧→購買・購入併買、新規既存をStudio用HTMLにまとめるSkill（設計・ローカル検証段階。顧客環境での実機テストは未実施） |
