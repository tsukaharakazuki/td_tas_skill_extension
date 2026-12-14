# 公式出典と仕様の確度

調査日：2026-12-14。公開ドキュメントを参照。対象アカウントの実機確認は未実施。製品世代・提供機能・UI・権限で差があり得るため、実設定前に再確認する。以下は要約であり、公式資料の転載ではない。

## Parent Segment・MasterTable・権限

- **S1** [Parent Segments](https://docs.treasure.ai/products/customer-data-platform/data-workbench/parent-segments#working-with-parent-segments) — MasterTable／Attributes／Behaviorsの役割と結合、内部profile IDの生成・変更注意。設計するRT Profile Keyと区別する。別属性テーブルをPSへ登録する構成と、行動履歴をBehaviorsとして扱う役割分担の根拠。
- **S2** [Creating Parent Segments](https://docs.treasure.ai/products/customer-data-platform/data-workbench/parent-segments/creating-parent-segments#optional-specify-attribute-filters) — MasterTable内の分類列を使う任意Attribute Filters。短い原文：`Attribute Filters only support text format values.` 別表から登録するAttributesのメールデータとは区別する。フィルターのAND／ORや結合適用順序、NULL処理まで断定しない。
- **S3** [June 2024 Release Note](https://docs.treasure.ai/release-notes/2024/june-2024-release-note) — Market-level Access ControlでMasterTableをmarket／brand属性の条件により複数PSへ分ける構成を説明。共通MasterTable利用は公式対応で、ブランドごとの物理MasterTable分割は必須ではない。
- **S4** [Data Workbench Permissions](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-data-workbench-permissions) ／ [Audience Studio Permissions](https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-audience-studio-permissions-using-td-console) — PS操作・可視性、属性／行動カラム、Owner権限、Raw Data Access等。フィルターと権限を分けて確認する。

## Engage・配信・同意

- **S5** [Workspaces and Permissions](https://docs.treasure.ai/products/marketing-cloud/engage-studio/permissions) — Workspaceへ利用可能なPS等を割り当てる。短い原文：`Select which CDP segments are visible for targeting within this workspace.` 同一PSの複数Workspace共有・個数制約は本調査で確認できず。
- **S6** [Engage Setup](https://docs.treasure.ai/products/marketing-cloud/engage-studio/engage-setup) ／ [Engage CLI](https://docs.treasure.ai/treasure-code/commands/engage) — セットアップ導線、Workspace ConfigurationのPS／domain。attach／detachの存在から共有可否を推論しない。
- **S7** [Always-on／Batch Campaigns](https://docs.treasure.ai/products/marketing-cloud/engage-studio/always-on-campaigns#batch-campaigns) — V1 Authentication、CampaignとJourney／ActivationのPS整合、Live後の送信要求、起動後PS変更不可。
- **S8** [Real-time Triggered Campaigns](https://docs.treasure.ai/products/marketing-cloud/engage-studio/real-time-triggered-campaigns#create-the-campaign) — RT 2.0、1trigger＝1recipient、payload由来の差し込み、Liveとtrigger有効化の順序。
- **S9** [Real-time Trigger Activation](https://docs.treasure.ai/products/marketing-cloud/engage-studio/real-time-trigger-activation-for-engage) — Streaming Authentication、recipient／payload、Workspace／Campaign指定など技術設定。
- **S10** [Mobile In-App Setup](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/mobile-inapp/setup-and-prerequisites#set-up-the-campaign-decisioning-objects) — PS、Realtime Personalization entry、Personalization Section。Publishとpayload、アプリSDKの関係。
- **S11** [Mobile In-App SDK Prerequisites](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/mobile-inapp/sdk-integration-prerequisites) — アプリSDK側の準備と、必要時のID stitching。Webのタグとは別。
- **S12** [Bulk Email Delivery](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/email/bulk-delivery) — activation出力 `email` の宛先マッピング。V0を含む方式別ガイドを全経路のWorkspace設定へ一般化しない。
- **S13** [Email Delivery Events Table](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/email/email-delivery-events-table) — `td_log_member_id` はログ／分析突合用。重複要求のSuppressed、SES suppression、配信停止の除外を区別。
- **S14** [One-click Unsubscribe](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/email/one-click-unsubscribe) — 個別ガイドはGlobal groupと解除者除外Workflowの手動構築を説明。短い原文：`Marketers must manually build workflows to exclude unsubscribed users from campaigns.` 自動配信抑止は将来追加との記述あり。
- **S15** [Subscription Events Table](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/email/subscription-events-table) — 解除の識別子email_address、ドメイン別配信DB、PS属性などによる除外。
- **S16** [2025年12月リリースノート](https://docs.treasure.ai/ja/release-notes/2025/december-2025-release-note) — topicとドメイン／Workspace横断、automatic subscription updatesの説明。S14と対象機能・世代の整合確認が必要。

## RT 2.0・Personalization・SDK

- **S17** [Creating a Real-time Configuration](https://docs.treasure.ai/products/customer-data-platform/real-time/creating-a-real-time-configuration#real-time-configuration-pages) — event tableから単一PSへのRT routing、Launch後の変更制約を説明。短い原文：`Each event table can only be routed to a single parent segment's real-time system.` **Legacy表記を含むため、現行RT 2.0の全経路へ無条件適用しない**。S21からのリンクはあるが、適用範囲を対象構成で確認する。
- **S18** [RT 2.0 Configuration and Initialization](https://docs.treasure.ai/products/customer-data-platform/real-time/real-time-2-0-configuration-and-initialization#overview) — Profile KeyはPS作成時に定義し後から変更不可。
- **S19** [RT Personalization 2.0 Server-side Use Case Guide](https://docs.treasure.ai/products/customer-data-platform/real-time/real-time-personalization-2-0-server-side-use-case-guide) — Profileのprimary keyの一意性・安定性。
- **S20** [Personalization Getting Started](https://docs.treasure.ai/products/marketing-cloud/personalization-studio/getting-started#step-1-set-up-parent-segment--real-time-configuration) — batch PSとRT 2.0の両方が必要。reactorのPS接続、SDK、有効化申請。資料の識別情報とAPIキー本体を区別する。
- **S21** [RT 2.0 Getting Started](https://docs.treasure.ai/products/customer-data-platform/real-time/getting-started#setup-workflow) — event tables／definitions、batch／RT attributes、stitching、Profile Keyの設定導線。
- **S22** [TD Web SDK Integration](https://docs.treasure.ai/products/marketing-cloud/engage-studio/experiences/sdk-integration#step-2--initialize-the-sdk) — personalization endpoint／token、RT APIへのevent routing。DB保存の有無を全経路で断定できる根拠ではない。
- **S23** [Creating Personalization Campaigns](https://docs.treasure.ai/products/marketing-cloud/personalization-studio/creating-campaigns) — PS、audience、page／spot、creative、優先順、Preview／Launch。初回launchのDB作成権限に言及。Previewの完全隔離は本調査で確認できず。
- **S24** [Personalization Web SDK Integration](https://docs.treasure.ai/products/marketing-cloud/personalization-studio/web-sdk-integration) — SDKが顧客識別・評価・creative取得・DOM置換・効果計測を担当し、失敗時default表示。iframe編集のブラウザ要件はセキュリティ担当と確認。

## 本Skillの設計推奨（製品制限ではない）

S1〜S3の役割分担を踏まえ、本Skillでは次を推奨する。公式資料に「他の列を置けない」「分割すれば自動解決する」と記載されているという意味ではない。

- **MasterTableの最小化**：業務列は一意で安定したID 1つ＋PSフィルター用分類列のみを基本とする。TDシステム時刻列は業務属性に数えない。メール・同意・一意キーに選ばないサービス会員ID・人物対応・その他顧客属性は、別属性テーブルを安定キーでPSのAttributes／アトリビュートに登録する。閲覧・購入等の履歴はBehaviorsに残す。
- **サービス別メールと同意**：サービス範囲を限定したAttributes定義（取得元・テーブル・結合キー・対象列・PS表示名）から、実Campaign／Activation／Triggerの宛先map・除外処理まで追跡する。S7〜S12の方式差を確認し、PS分割だけでメール選択やWorkspaceの個数関係が自動解決するとは扱わない。別メールを格納するためだけのMasterTable分割は推奨しない。
- **結合QA**：MasterTableと別属性テーブルの双方でキーのNULL・重複・型／名前空間・未結合、期待する多重度（cardinality）、結合前後の件数、複数属性行・宛先候補の選択規則を検証する。フィルターが結合や同意を自動補正する前提にしない。Behaviorsの1対多履歴は別に検証する。

## 本調査で確認できないこと

1. 同一PSの複数Engage Workspaceへの割当可否・個数制約。
2. Workspaceごとの別email列／member ID／lookupの固定可否。
3. 現行機能の解除範囲・自動suppression・反映時間。S14とS16の差は未解消。
4. Attribute Filterが行動結合やRTへ及ぶ正確な範囲、重複・NULLの自動処理。
5. S17のrouting・変更制約が対象RT 2.0／SDK／API経路に適用されるか。
6. 単一サイト・単一SDKで複数PS／reactorを扱う方式、RT入力のDB永続化経路。

これらは「製品非対応」ではなく**未確認**。推奨案の前提なら仮設計に留め、管理者・アカウント担当・サポートへ質問し、回答の適用環境・日付・根拠を非公開の設計記録へ残す。

関連実装Skill：[td-js-sdk-creator](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-js-sdk-creator)。SDK実装は同Skillへ集約し、本Skillでは複製しない。
