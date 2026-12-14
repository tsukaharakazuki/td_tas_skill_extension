# td-js-sdk-creator

Treasure Data のWeb計測・パーソナライズ連携を、ヒアリングとサイト調査に基づいて作成・更新するSkillです。スキル名は `td-js-sdk-creator` のまま、**td-js-sdk、td-web-sdk、RT 2.0のPublicブラウザ直接APIとサーバー中継**を扱います。

## 最初に用途と実装経路を選択

起動時にPersonalization Studio（Webコンテンツ最適化・In-Browser Messaging）の利用有無を確認します。Studioを使わない場合でも、独自RT 2.0を利用するかを確認します。

| 目的 | 実装 | 手順 |
|---|---|---|
| Personalization Studioの配信・自動描画 | td-web-sdk | [Web SDK](web-sdk/SKILL.md)。既存タグからの移行は[差分表](web-sdk/migration-from-js-sdk.md)も参照 |
| 独自の画面制御でRT 2.0をブラウザから直接利用 | Publicサービスの `/public/{DB}/{table}` へPOST | [Publicクライアント直接連携](client-side/SKILL.md) |
| サーバー専用キー・Privateトークン・サーバーロジックを使用 | 自社API / LambdaからTDへPOST | [サーバー経由](server-side/SKILL.md) |
| 通常のWeb計測（Studio・独自RT 2.0は使わない） | td-js-sdk | [SKILL.md](SKILL.md) のStep 0以降。特殊な指定がなければ、新規・更新とも確認した最新版を使用 |

SDKの有無と、APIの呼び出し方式は別です。独自RT 2.0はnative fetchでも利用できますが、Personalization Studioの自動描画の代替ではありません。移行・併用時はローダー・トリガー・APIの送信担当を棚卸しし、同じ論理イベントやDOM描画の重複を防ぎます。

### Public / Private とキーの区別

- **Write-Onlyキー**はブラウザへ配置可能な仕様として扱います。管理・読取キー・サーバー専用キーはブラウザへ出しません。
- **Public / PrivateはAPIキーではなくRTパーソナライズサービスの種類**です。既存Publicサービスが適合すれば再利用し、Privateしか無いときはPublicサービスと配下のトークンを別途作ります。既存Privateサービスは変更・削除しません。
- ガイドではサービス型は作成後変更不可。PublicにはIP制限を設定せず、Origin / CORSとPublicトークンを確認します。
- Public APIには非PIIだけを送り、ハッシュ化PIIも除外します。Sensitive属性が1つでも含まれるセクションは全体が `{}` になります。
- Private応答は機密値を含み得るため、ブラウザへの中継は承認したoffer名・aliasだけに制限します。

## 対応機能

- PlaywrightによるCookie・dataLayer・会員ID・ページ構造の読み取り調査
- SDKローダー、リージョン別初期化、PV、クリック計測 `trackClicks`
- 広告Cookie・パラメータの `collectTags`（td-js-sdk v4 / td-web-sdk。td-js-sdk v3では使わない）
- sessionStorageを使ったセッション管理。ストレージが使えない場合でもPVは継続
- ID Sync — Google DDP / Criteo / The Trade Desk / Amazon DSP / LiveRamp / DigitalGarage
- Profiles APIで取得したセグメントをGTM / Meta / TikTok / DLPO / GAMへ渡す
- PAPIは1PV目から各PVで呼び、結果をsessionStorageに格納・更新。エラー・時間切れ時は保存済みの値を使用
- セグメント集合の配信は1ページ1回。遅れたPAPI応答では保存のみ更新し、旧値と新値を重複送信しない
- Meta / TikTokは1回の配信処理内で6件ずつ分割。これは実装上の方針で、TikTok公式の上限ではない
- Personalization Studioへの移行時のローダー・初期化・ID取得・PV記法の差し替え
- RT 2.0のConsole設定、イベント/属性、Publicサービス、Sensitivity、ID Stitching、トークンの使い分け
- Public APIの非PIIフィールド制限・同一イベントの重複防止・タイムアウト・安全なテキスト表示
- サーバー中継の入力/テーブル許可リスト・秘密の環境変数管理・公開応答のoffer/alias制限

ID Sync、PAPI連携、クリック計測などは選んだものだけを生成します。タグ設置・GTM公開・TD設定の変更・API Gateway/Lambdaデプロイ・Workflow起動・キャンペーン開始は、このSkillの導入だけでは実行しません。P13NのPOSTはイベントの取り込み・評価を伴うため、実接続試験も対象・件数・影響を説明して明示承認後に行います。

## 上流の設計から相談する場合

MasterTable（一意ID＋フィルター列）・Parent Segmentの数、メール／同意などのPSアトリビュート、Engage Workspace、PersonalizationのRT構成から整理する場合は、[td-engage-personalization-setup](../td-engage-personalization-setup/README.md) を利用してください。合意済みの設計記録とタグ引継ぎ票を本Skillへ渡し、タグ実装を継続します。タグだけの依頼で上流設計を毎回やり直す必要はありません。

## 導入

### GitHub URLから利用する

このフォルダのURLを対応環境へ渡し、`SKILL.md` と関連ファイルを読み込んで導入するよう依頼します。PR確認中は、URLの `main` をPRブランチ名またはコミットSHAへ置き換えてください。

```text
https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-js-sdk-creator
```

### Skillフォルダとして配置する

フォルダ全体を `.claude/skills/td-js-sdk-creator/` へ配置します。`web-sdk/`、`client-side/`、`server-side/`、各サブリファレンス、`scripts/` を省かないでください。

Treasure WorkではSkillの導入機能を使えます。別のSkill対応環境では、利用可能なファイル読込・質問・ブラウザ・Web取得ツールへ読み替えます。Playwrightがない場合の調査手順は `cookie-analysis/SKILL.md` を参照してください。

### プラグインとして登録する

このリポジトリの `.claude-plugin/marketplace.json` に、他のSkillと同じ形式で登録しています。[marketplace-entry.json](marketplace-entry.json) は同じ登録内容の断片です。別marketplaceへ追加するときは `plugins` 配列へ追記し、既存の登録全体を置換しないでください。

## 依頼例

```text
TDのGTMタグを作りたい。最初にPersonalization Studioを使うか確認して、
SDKと必要な計測・連携機能を選んでください。
```

```text
既存のtd-js-sdkタグをPersonalization Studio用のtd-web-sdkへ移行したい。
いきなり設置せず、記法と送信先の差分・残す機能・同意設定を先に整理してください。
```

```text
PAPIのセグメントをGTMとTikTokへ渡したい。
1PV目から取得してsessionStorageを更新し、2PV目以降も二重送信しない構成にしてください。
```

```text
Studioの自動描画は使わず、RT 2.0のPublic APIで独自の文言を表示したい。
PublicサービスとWrite-Onlyキーを使い、非PII項目だけを送ってください。
```

```text
PrivateのRT 2.0サービスを自社サーバー経由で使いたい。
ブラウザにはキーやPrivateトークンを出さず、公開してよいoffer/aliasだけを返す構成にしてください。
```

## 同梱物

```text
td-js-sdk-creator/
  SKILL.md                     # 入口・用途/経路選択・JS SDK経路
  README.md
  NOTICE.md                    # 出典・キー/サービス種別・公開境界
  VALIDATION.md                # 検証範囲と既知の制約
  marketplace-entry.json
  cookie-analysis/SKILL.md
  datalayer/SKILL.md
  session-management/SKILL.md
  collect-tags/SKILL.md
  track-clicks/SKILL.md
  event-tracking/SKILL.md
  endpoints/SKILL.md
  id-sync/SKILL.md
  audience-sync/SKILL.md
  web-sdk/
    SKILL.md
    migration-from-js-sdk.md
  client-side/SKILL.md         # RT 2.0 Publicブラウザ直接連携
  server-side/SKILL.md         # RT 2.0サーバー中継
  scripts/
    test-audience-sync.cjs     # 共通セグメント連携（32件）
    test-client-side.cjs       # Public API例（36件）
    test-server-side.cjs       # サーバー/ブラウザ中継例（22件）
    test-web-sdk.cjs           # 同意・リージョン・イベント許可リスト（11件）
```

## テスト

Node.js 18以降を使います。追加パッケージは不要です。

```bash
node <skill_dir>/scripts/test-audience-sync.cjs
node <skill_dir>/scripts/test-client-side.cjs
node <skill_dir>/scripts/test-server-side.cjs
node <skill_dir>/scripts/test-web-sdk.cjs
```

現在のMarkdownのコード例から検証対象を抽出し、合計101件のオフライン・モック検証を行います。SDK・広告ベンダー・TDへのネットワーク送信はありません。成功したモック検証を、実サイト・SDK本体・TDの認可/CORS・属性反映・広告ベンダーの受信成功としては扱いません。

## 公開パッケージに含めないもの

顧客・案件のタグ、APIキー、Audience Token、WP13n-Token、アカウントID、会員情報、サイトのCookie、録画・スクリーンショット、ローカル絶対パス、会話履歴は含めません。Write-Onlyキーがブラウザ配置可能であることと、顧客固有の実値を汎用配布Skillに入れることは別です。

例外として、Google DDP連携には元の公開ジェネレーターが使う共通の公開write keyが必要で、`id-sync/SKILL.md` に仕様値として含みます。顧客のwrite keyとは別です。詳細は [NOTICE.md](NOTICE.md) を参照してください。

## 制約

Web SDKは参照時点でBetaです。接続先・対応機能・取り込み経路・同意設計は、対象環境と最新の公式資料で確認します。Personalization設定時のDB取り込み、SSC、広告側のパートナーID、GAMの初回広告タイミング、Public/Privateの応答差などの確認事項は [VALIDATION.md](VALIDATION.md) にまとめています。

作成支援: Treasure Work
