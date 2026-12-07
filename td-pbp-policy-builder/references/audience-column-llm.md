# Audience Studio・列アクセス・LLM・AI Studio向けPBP設計リファレンス

調査日: 2026-12-07。公式公開ドキュメントおよび公開OpenAPIを確認。本書は、マーケターとの対話で権限設計を行うSkillと設計ワークブックのための調査資料であり、実環境の権限確認・変更結果ではない。

対象: Audience Studio（フォルダー、Profiles、予測、Activation Template、Journey、Traffic Control、Composableを含む）、Audience Column Visibility、タグベース列制御、DB単位の列制御、LLM Project、AI Studio用ポリシーエクスポート。
対象外: Database/Workflow/Authenticationポリシー全般、汎用ポリシー作成・適用CRUD。それらは別資料に委ねる。列マスキングの迂回条件、結果持ち出し、Activation実行主体についてのみ、対象機能に不可欠な境界として触れる。

以下では **「公式仕様」** と **「設計推奨」** を分ける。UIラベル、APIのキー、Skill内部の設計項目を混同しない。APIキーの秘密値は取得も記録もしていない。

## 1. 最初に説明する権限の重なり

マーケター向けには、次のように説明する。

> 「どの部屋で作業できるか」「顧客の値を画面で見せるか」「配信には使ってよいか」「AIが生データを読めるか」は別の設定です。『PIIを隠す』だけでは配信禁止にもAIへの持ち出し禁止にもなりません。

| 層 | 制御するもの | 代替できないもの |
|---|---|---|
| Audience Studio権限 | Parent Segment、フォルダー、Profiles、各機能の操作 | 元データへの直接クエリ制御や同意管理 |
| Audience Column Visibility | Parent Segmentの属性・行動をClear/PII/Blockedにするアプリケーション側の可視性・利用制御 | 元テーブルの列マスキング |
| タグベースColumn-level Access Control | タグ付き物理列のNone/View/Masked | どのフォルダーで作業できるか、配信同意 |
| Raw Data Access | LLMエージェント等によるParent Segmentの生データクエリ | 列アクセス、LLM Projectへのアクセス |
| LLM Project | どのプロジェクトでチャット・編集・公開できるか | データそのもののアクセス許可 |
| AI Studio connectorのポリシー指定 | ユーザーに付与済みのポリシーから、接続に使うものを絞る | 新しい権限の付与、ユーザーにない権限の追加 |

**公式仕様: 加算型（union）であり、制限ポリシーを後から足しても、広い許可を打ち消せない。**

- 列制御: `View > Masked > None`。`None + Masked = Masked`、`View + Masked = View`、`None + View = View`。
- Audience列可視性: `Clear > PII > Blocked`。複数ポリシーのうち最も制限の少ないものが有効。機能有効時にParent Segmentの可視性が未設定だとClear扱いになるため、未設定ポリシーが制限を解除することがある。
- フォルダー: 祖先のFull Controlは子孫に伝わる。子にViewを追加してもFull Controlを縮められない。
- **AI Studio connectorだけは別段階の絞り込み**: connectorで選択したポリシーIDとユーザーに付与されたポリシーIDの共通部分を使用する。「選択した各ポリシーの全許可をAND条件で満たす」という意味ではない。選ばれた中の広い許可の混在も確認する。

設計推奨: 個別ポリシーだけでなく、対象者に付いている**全ポリシーと祖先フォルダーの許可**で実効権限をレビューする。「禁止を追加」ではなく「広すぎる許可を除く／対象を狭める」が必要。

出典: [列制御](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-column-level-access-control-permissions)、[Audience可視性の合成](https://docs.treasure.ai/products/control-panel/security/policies/how-is-audience-studio-visibility-affected-by-column-visibility-types)、[フォルダー継承](https://docs.treasure.ai/products/customer-data-platform/audience-studio/segment/folder/folder-based-permissions)、[connector](https://docs.treasure.ai/products/ai-studio/connections/treasure-data)。

## 2. Audience Studioの作業範囲を決める

### 2.1 基本のUIと対象範囲

公式UIは `None` / `Full access` / `Limited Access`。

- `None`: ナビゲーションから非表示となり、機能にもアクセスできない。
- `Full access`: 全機能への広いアクセス。Profiles、フォルダー、予測スコア、Profiles API Tokens等を含む。安全な初期値とはしない。
- `Limited Access`: Parent Segmentを選択し、その中の全フォルダーまたは特定フォルダーに権限を設定。許可したParent Segmentのみが見える。
- `Full Control`選択時は`View`も選択される。公式はViewを残すことを推奨。特定フォルダーのprofile count更新にはそのフォルダーのFull Controlが必要。

| 範囲 | 権限 | 公式が説明する操作・注意 |
|---|---|---|
| 選択Parent Segmentの全フォルダー | Full Control | フォルダーと内容の表示・作成・削除・変更。Profilesには別途Profile Viewが必要。予測スコア、関連Profiles API Tokensも表示される |
| 全フォルダー | View | フォルダーと内容の閲覧。ProfilesにはProfiles Viewと少なくともViewが必要 |
| 特定フォルダー | Full Control | 指定フォルダーの表示・編集。Profilesには別のProfile View。基本設定記事では予測スコア・関連API Tokensは無効と説明 |
| 特定フォルダー | View | 指定フォルダーの閲覧。Profilesには別のProfiles View |

`Profile View`と`Profiles View`は記事中で表記揺れがある。これを別々のAPI権限名として実装しない。

フォルダー権限は子孫と内容の各エンティティに及ぶ。親フォルダーへのFull Controlがなければ、その親の下に兄弟フォルダーを作れない。一般ユーザーが他ユーザーへ権限を付与する機能ではなく、管理者が設定する。

### 2.2 クエリ主体とRaw Data Access

- 通常のセグメント操作はParent Segment OwnerのDB権限でクエリされる。現在のユーザーのフォルダー権限と、所有者が利用可能なデータ範囲は別。
- Audience設定記事はActivationクエリをActivation Ownerの認証情報で実行すると説明する。
- **LLMエージェントのraw queryは実行ユーザーの権限**を使い、Knowledge Base updaterの権限ではない。フォルダーのViewだけでは生クエリを許可しない。
- Parent Segment単位に`Raw Data Access`を`Query` / `None`で設定する。さらに列アクセスも必要。
- 同記事には、PBP有効時（例: `pbp_pii`）にColumn Level Access Controlの`Policy default accessibility`を`View`にしないと、Raw Data AccessがQueryでも失敗し得るとの注意がある。`pbp_pii`は記事中の例であり、APIキーとして利用しない。

**設計推奨:** このViewの説明を全顧客への無条件な既定値にしない。列制御の最小権限設計と衝突するため、タグ・列ルール・他ポリシーの合成後の値を確認し、最小の承認済み設定で実クエリテストする。「動かないからColumns fullを追加」は禁止する。

出典: [Audience基本](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-audience-studio-permissions)、[Console設定・Raw Data Access](https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-audience-studio-permissions-using-td-console)、[フォルダー](https://docs.treasure.ai/products/customer-data-platform/audience-studio/segment/folder/folder-based-permissions)。

### 2.3 Activation Template・Journey・Traffic Control

#### Activations / Activation Templates

| UI権限 | できること |
|---|---|
| None | 利用不可 |
| Template Access | 公開済みテンプレートからActivationを作成 |
| Limited Access | Activationの作成・編集・コピー・削除。公開済みテンプレート利用可。テンプレート作成・公開は不可 |
| Full Access | Activationとテンプレートの作成・編集・コピー・削除、ドラフトテンプレート公開 |

対象は選択Parent Segmentとフォルダー。Integrations Hubの`View`または`Full`も前提。Authenticationの詳細権限は別資料に渡し、本書から推測して付与しない。

#### Journey（記事はBETA表記）

| UI権限 | 公式が説明する操作 |
|---|---|
| None | 利用不可 |
| View Only Access / View Access | 閲覧のみ |
| Edit Access | 作成・変更・移動・削除 |
| Full Access | 上記に加えlaunch |

- Limited Audience StudioでParent Segment未選択ならJourneyも利用不可。
- フォルダーがViewのみならJourney側で強い権限を選んでも閲覧に制限される構成表がある。編集には該当フォルダーのFull Controlも必要。
- PBP有効化時、Audience Studio `None`はJourney `None`、`Full` / `Limited`はJourney `Full`へマップされると記事が説明。既存利用者の移行時は意図せぬlaunch権限を検査する。
- Traffic ControlにはJourneyのEdit AccessかFull Accessが必要との記述がある。

#### Traffic Control

`None`（非表示）、`View Access`（priority groupsとcappingの閲覧）、`Full Access`（作成・変更・削除）。PBPが利用できない場合は全ユーザーが制限なしと記事が説明する。

**資料の注意:** Traffic Control記事は「Audience Studio Full Accessが必要」と書く一方でLimited AccessからParent Segmentを追加する手順も説明する。Journey記事の前提もあるため、すべての組合せを確定した仕様としてコード化しない。対象環境で確認する。

**設計推奨:** 「セグメント作成担当」「配信設定担当」「Journey起動担当」「テンプレート公開者」を分離する。Template Accessは安全性を高める選択肢だが、配信先や出力PIIの適切性まで保証するものではない。

出典: [Activation Template](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-activation-template-permissions)、[Journey](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-journey-permissions-for-batch-journeys)、[Traffic Control](https://docs.treasure.ai/products/control-panel/security/policies/pbp-traffic-control-permissions)。

### 2.4 予測スコアとComposable

予測スコア専用記事はモデル格納フォルダーと入力データの権限を区別する。

- Full Control + Viewでモデル削除・複製可。作成・編集・学習にはtraining population、scoring target、positive samplesの3入力へのアクセスが必要。
- training populationとscoring targetはParent SegmentのAll Profiles、またはBatch Segmentの格納フォルダーへのアクセス。positive samplesにはBatch Segment格納フォルダーへのアクセスが必要。
- feature suggestionはpositive samplesの`View+`、train/retrainは3入力すべての`View+`を要求。`View+`の厳密なAPI権限対応は記事が定義していない。
- Viewのみでは変更を試みても保存できず、モデル削除・複製・学習・閾値保存・スコアからのセグメント作成も不可。
- trained modelのperformance chartは閲覧可能だが、モデル入力フォルダーにView+がなければ入力セグメントの名前・リンクは隠れる。
- 個人profile表示にはAudience Studio Full Access、または当該Parent Segmentの全フォルダーFull Controlが必要と専用記事は説明。基本設定記事のProfile View条件も併せて検証する。
- 親セグメントのscoring再実行はモデルフォルダーではなくParent Segment側の権限に依存。training statusの表示には別のWorkflowアクセスが必要と記載されるが、その権限設計は本書対象外。

**基本設定記事との差:** 基本設定記事は特定フォルダーで予測スコアを無効と説明する一方、予測スコア専用記事はフォルダー単位のモデル操作を説明する。実際の機能バージョン・エンティティ配置を確認し、「特定フォルダーなら全予測機能が必ず使える」とも「一切使えない」とも自動判定しない。

Composable Parent Segmentも同じAudience Studio権限体系。選択一覧で`Composable`タグを表示し、None / Full access / Limited access、選択Parent Segment内の全／特定フォルダーを設定する。Snowflake/Databricks/BigQuery接続方法は対象外。**Composableという一覧上のタグと、列のPolicy Tagを混同しない。**

出典: [予測スコア専用](https://docs.treasure.ai/products/control-panel/security/policies/predictive-scoring-and-folder-based-permission-overview-1)、[Audience基本設定](https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-audience-studio-permissions-using-td-console)、[Composable](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-composable-audience-studio-permissions)。

## 3. Audience Column Visibility: 「見せない」と「送らない」は違う

これはParent Segmentの**属性・行動ごと**に設定する制御。物理テーブル列のタグベースColumn-level Access Controlとは別機能。利用には機能有効化が必要。

| 可視性 | 個人値表示 | 集計／候補値表示 | 新しいセグメントルールで利用 | Activation出力 |
|---|---:|---:|---:|---:|
| Clear | 可 | 可 | 可 | 可 |
| PII | 不可 | 不可 | 不可 | **可** |
| Blocked | 不可 | 不可 | 不可 | 不可 |

「PIIなら条件には自由に使える」という説明はしない。概説ページは一部値をセグメントやActivationで使用できると広く述べるが、詳細表とUI影響ページはPIIを新規ルール候補に出さず、Activation mappingには出す。

### 3.1 機能別の影響

- Batch / real-time segments、funnel stage: 新規ルール候補はClearのみ。
- 既存ルールの権限が厳しい利用者への表示: Clearは名前・値、PIIは名前を残して値をマスク、Blockedは名前と値を隠す。
- Profiles: 個人の属性・行動はClearのみ表示。行動の`Duration`と`Time`は例外として可視性にかかわらず表示される。
- Predictive scoring: 特徴量候補・suggestion・trend・model detailsはClearを対象。サンプルprofileもProfilesの制御に従う。
- Profiles API token: 返却attributeとして選択できるのはClear。lookup keyはClearとPIIを選択可。Blockedはどちらも不可。既存tokenでPIIの選択名が見えることと、新たな返却attributeとして選べることは別。
- Activation mapping: ClearとPIIは出力元として選択可。Blockedは不可。
- Segment Insights: ダッシュボードに入れても、PII/Blocked属性を含むチャートは表示できない。ダッシュボード編集ができても制限列の編集・削除は不可。
- BlockedはProfiles API token、予測、A/B test等のbackend利用も禁止し、対象属性・行動の更新が拒否されると設定記事が説明する。

### 3.2 デフォルト、複数ポリシー、Activationの実行リスク

- UIの初期一般設定はClear。公式設定記事は**Blockedを推奨**。
- デフォルトを変えただけでは原則として新規列に適用される。既存列にも適用したい場合は`Reset all to default`を使用。既存設定を消す操作なので事前比較が必要。
- 列個別設定がParent Segmentの一般設定より優先。
- 複数ポリシーではClearがPII/Blockedより優先。未設定Parent SegmentがClear扱いになることにも注意。
- Activationの作成・保存には、ルール列にClear、出力列にClearまたはPIIが必要。権限のないmapping列を残したままでは編集保存できない。
- 可視性影響記事では、**Activationのlast updaterの権限**で実行可否を判定すると説明。その人が十分な権限を持つ限り他人も実行でき、その人の権限低下後は他人の実行やスケジュール実行も失敗し得る。
- 基本Audience設定記事の「Activation Ownerの認証情報でクエリ」と上記の「last updaterの可視性で実行認可」は別の説明。所有者と最終更新者を同一と決めつけず、両方を記録・テストする。

**設計推奨:** メールアドレスを「担当者には表示しないが配信に必要」とする場合はPIIが候補。一方で「この列を外部に出してはいけない」ならPIIでは不十分。Blocked、出力mapping、配信先、他ポリシー、API token等を組み合わせて設計する。可視性変更時には既存segment、token、model、Activationの影響を一覧化する。

**表記不整合:** 設定記事は「four column visibility types」と書くが、表・説明はClear/PII/Blockedの3種類のみ。未記載の第4値を推測で追加しない。

出典: [概説](https://docs.treasure.ai/products/control-panel/security/policies/about-audience-column-visibility-control)、[設定と既定値](https://docs.treasure.ai/products/control-panel/security/policies/setting-audience-column-visibility)、[機能別の詳細と実行主体](https://docs.treasure.ai/products/control-panel/security/policies/how-is-audience-studio-visibility-affected-by-column-visibility-types)。

## 4. タグベースの列制御: None / View / Masked

### 4.1 タグと可視性の区別

- `Policy Tag`: ポリシーを通じて列アクセスを制御するための分類。**1列につき最大1個**。
- `Resource Tag`: 検索・整理のための分類。Resource Tagを付けただけで列アクセス制御になるとは扱わない。
- `PII`という名前のPolicy Tagと、Audienceの`PII` visibilityは別設定。
- タグ色の`Recommended for PII`等は表示上の選択。色はタイプ・説明と独立して変更できる。色を選んだだけでマスク／非表示／配信停止にはならない。
- システムタグは編集不可。カスタムタグの名前とタイプは作成後変更不可で、説明・色は変更可。ポリシー参照中のタグは削除不可。
- DB PBP有効時、Restricted UserはDB editがあってもPolicy Tagの付け外し不可。Resource Tagはeditで付け外し可。queryのみではいずれも閲覧のみ。タグ自体の作成・削除は管理者のみ。タグを外して制御を迂回できる立場を分離する。

### 4.2 物理列のアクセス結果

| Accessibility | プレビュー | クエリ |
|---|---|---|
| None | 値を表示しない／空欄 | 列のSELECTはAccess Denied |
| View | 生値 | 生値 |
| Masked | stringはhash、その他はnull | stringはhash、数値等はnull |

- 初期`Policy default accessibility`はNone。Viewにも変更可。未タグ・新規列へのデフォルトの影響を設計する。
- プレビューは取り込み時キャッシュと型を使用するので、型変更後にクエリとマスク結果が異なる場合がある。プレビューだけでは検証を完了しない。
- PBP列制御有効化時、既存ユーザー全員に`Columns full`が付与され、以前の広い列アクセスを維持する。Masked/Noneを有効にしたい利用者から、このような広い許可を除かないと加算で打ち消される。
- 一般解説は、他人が作成したquery resultの閲覧や、データを露出・exportする他の経路も制限すると説明する。ただし本調査の各記事は全API経路／全query engineの完全な対応表を示していない。「あらゆる経路で必ず同じ」と断言せず、利用経路を試験する。

### 4.3 AIにPIIを読ませないための重要な境界

公式PIIガイド:

1. 対象物理列にタグを付ける。
2. ガイドの例は列のdefaultをView、PIIタグをMaskedとする。
3. 該当データへのアクセスは`Query Only`とし、`Full` / `Edit`はマスキングを迂回するため避ける。
4. 利用者を`Columns full`から除く。より広い列許可が残っていないか確認。
5. LLM Projectパネルも適切に制限する。データ層マスキングと「どのagentにchatできるか」は別々に設計。

- デフォルトのTreasure AI-Managed Audience Agentも列タグに従う。独自の安全なagentだけを許す構成ではLLM ProjectのLimitedが典型例として説明される。
- マスキング後のPIIがクエリされればSHA-256 hashとしてagentに渡るとガイドは説明。hashを「完全匿名化」「再識別不可能」と表現しない。
- タグは**個々の物理テーブル列**に付く。Parent Segment出力からsource tableへ遡って伝播しない。agentがsource tableも直接クエリ可能なら、そちらのPII列にも別途タグが必要。
- Parent Segment refresh後は論理名で再構築された出力列へ再接続されるとガイドは説明する。sourceまで自動継承される意味ではない。
- promptに「PIIを表示しない」と書くのは補助策であり非決定的。クエリが実行された時点のデータ層で保護する。AI Studioのprompt/skillはCDPを出る前にマスクされた値を復元できない。
- AI Studioではquery実行許可だけでは結果をchatへ取得できず、CDPの`Download`許可も必要とAI Studioセキュリティ資料が説明する。結果はCDP外のagent実行環境へ渡る。詳細なDatabase権限設計は別担当に引き継ぐ。

### 4.4 上限値の資料不一致

- PIIガイドはaccountあたり25,000 column annotationsと記載し、超過はquery遅延・失敗の恐れと説明。
- 上限一覧はcolumnあたり5、tableあたり20、all databasesで10,000 column annotationsと記載。
- タグ作成記事もtableあたり20 tagsと記載。

**設計推奨:** 25,000を無条件で実装上限にしない。環境・契約・最新仕様を確認するまで差異を未解決事項にし、大量一括タグ付けを停止。スキーマ全列への一律タグ付けより、必要な機密列に絞る。1列1Policy Tagという分類制約は、annotation総数の制約と別。

出典: [列ポリシー](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-column-level-access-control-permissions)、[導入時のColumns full](https://docs.treasure.ai/products/control-panel/security/tag-management/implementing-column-level-access-control)、[列制御概説](https://docs.treasure.ai/products/control-panel/security/tag-management/about-column-level-access-control)、[タグ分類](https://docs.treasure.ai/products/control-panel/security/tag-management/about-tags)、[タグ管理](https://docs.treasure.ai/products/control-panel/security/tag-management/creating-editing-and-deleting-tags)、[列タグの権限](https://docs.treasure.ai/products/control-panel/security/tag-management/understanding-access-control-for-column-tags)、[AI向けPII保護](https://docs.treasure.ai/products/customer-data-platform/ai-agent-foundry/security/configure-column-level-access-control-for-pii)、[AI Studio access control](https://docs.treasure.ai/products/ai-studio/security/access-control)、[上限一覧](https://docs.treasure.ai/requirements-and-limitations/list-of-upper-limits-max-on-treasure-data)。

## 5. DB単位の列制御: UIでは見えないAPI専用設定

**公式仕様:** DBスコープ付き列ルールはAPI only。Consoleでは表示・作成・編集・削除できない。Consoleだけを見た棚卸しでは完全にならない。

```json
{
  "column_permissions": [
    {"tags": ["non-PII"], "except": false, "scope": {"type": "db", "names": ["db1"]}},
    {"tags": ["PII"], "except": true, "scope": {"type": "db", "names": ["db2"]}}
  ]
}
```

これは公式例の構造であり、実在環境への投入用ではない。`non-PII`/`PII`/DB名は実際の定義を確認する。

| 判定対象 | db1 | db2 | その他DB |
|---|---|---|---|
| non-PIIタグ | View | View | None |
| PIIタグ | None | None | None |
| タグなし | None | View | None |

前提は必要なDB権限があり、他ルールでアクセスが追加されていないこと。列制御下でも`time`列は読み取り可能と専用記事は明示。

### 5.1 確認できたフィールドと変更時の注意

- `scope: {"type":"db","names":[...]}`。IDではなく**DB名**。1〜100件。OpenAPIは名前に`^[0-9a-z_]{3,128}$`を指定。
- scope省略／nullは全DB対象。DB改名時はnamesの更新が必要。
- `except: false`は列挙タグに一致する列、`except: true`は列挙タグ以外（未タグ含む）への許可。
- `except`は**明示的denyではない**。他のルールのgrantを取り消さない。
- unscopedの「PII以外をView」とdb1限定の「non-PIIだけをView」を混在させると、未タグ列がグローバルルールから許可される。
- 取得は`GET /v3/access_control/policies/{policy_id}/column_permissions`、変更は同じパスへのPATCH。
- **PATCHはcolumn rules全体の置換**。新規scoped ruleだけを送ると、既存のunscoped ruleも消え得る。保持分を含む完全な配列を作り、前後GETで比較する。
- 利用には列制御有効化と管理者API keyが必要と記事に明記。秘密値をワークブック・Skill出力・ログに保存しない。
- `https://api.treasuredata.com`は記事の例。対象siteのendpointを別資料に従って確定し、既定siteへ勝手に適用しない。

**設計推奨:** strictなDB境界はscoped/unscoped ruleを全件展開して判定。グローバルルールを残したまま「このDBだけ制限できた」と表示しない。scoped hashとunscoped Viewの合成なども、広い許可がないことを確認し実クエリする。APIのschemaだけから未記載の特別なdeny precedenceを発明しない。

出典: [DBスコープ専用ガイド](https://docs.treasure.ai/products/control-panel/security/policies/database-scoped-column-level-access-control)、[列タグAPI例](https://docs.treasure.ai/products/control-panel/security/tag-management/tag-based-access-control-using-the-rest-api)、[現行OpenAPI](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)。

## 6. LLM Projectの利用・開発・公開を分ける

公式UIは`Control Panel > Security > Policies > General LLM Access`。

- `None`: AI FrameworkのLLM Projectへアクセスさせない。当該ポリシーの設定であり、別ポリシーの広い許可を打ち消すdenyと解釈しない。
- `Full`: Projectおよび関連assetの作成・表示・編集・削除。
- `Limited Access`: ProjectをAddし、鉛筆アイコンで個別の許可を指定。
- UIはFull accessまたは4個の個別許可を選ぶと説明し、4個全部を選ぶとFull access表示になる。ただし本文は4個の名前を記載していない。
- 現行OpenAPIは個別operationとして`edit`、`chat`、`publish_internal_integration`、`publish_external_integration`を定義し、包括的な`full`も定義する。UIの各checkboxとの表示対応は実画面確認が必要。
- PBP未使用時はユーザー単位の権限設定があり、旧ユーザー設定記事はNone/FullとAI Frameworkのcustom agent・prompt・integration・generic chatを説明する。PBPのProject別設定と同じ画面・同じ粒度として扱わない。

**設計推奨:** 利用者には対象Projectのchatだけを第一候補とし、開発者のedit、内部公開、外部公開を別々の要件として尋ねる。`edit`が自動的に`chat`や公開を内包する等の未記載の包含関係は推測しない。Projectへのchat許可は、データ・列・Raw Data Accessの許可を追加するものではない。

出典: [LLM PBP](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-llm-permissions)、[PBP未使用時のユーザー設定（LLM/Audience部分のみ参照）](https://docs.treasure.ai/products/control-panel/security/policies/setting-workflow-and-audience-studio-llm-permissions)、[OpenAPI](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)。

## 7. API実装で使ってよい、証拠のある名前

この表は現行公開OpenAPIの`AccessControlPermissions`と`AccessControlColumnPermission`に基づく。**人間向けUIラベルをそのままAPIキーにしない。** 汎用作成／適用CRUDの手順は本書の範囲外。

### 7.1 Audience / LLMのresourceキー

各resource値はobjectの配列で、要素は単数形の`operation`を持つ。`operations`ではない。

| resourceキー | operationの列挙値 | スコープのフィールド・注意 |
|---|---|---|
| `Segmentation` | `full` | 広い機能権限。細かな制限の代わりに自動付与しない |
| `MasterSegmentConfigs` | `view`, `edit`, `owner_manage` | グローバルな複数形resource |
| `MasterSegmentConfig` | `view`, `edit` | `id`必須、文字列 |
| `SegmentAllFolders` | `view`, `edit` | `audience_id`必須、文字列 |
| `SegmentFolder` | `view`, `edit` | `id`必須、文字列 |
| `Profiles` | `view` | `audience_id`必須、文字列 |
| `ProfilesApiToken` | `full` | `audience_id`必須。TDユーザーのAPI keyとは別のProfiles API token機能 |
| `ActivationTemplate` | `view`, `full`, `template_access` | このschemaには個別scopeフィールドなし。UIの4段階から機械的に1対1変換しない |
| `TrafficControls` | `full`, `view` | 複数形resource |
| `TrafficControl` | `full`, `view` | `audience_id`必須 |
| `Journeys` | `full`, `edit`, `view` | 複数形resource |
| `Journey` | `full`, `edit`, `view` | `audience_id`必須。`id`ではない |
| `LlmProject` | `full`, `edit`, `chat`, `publish_internal_integration`, `publish_external_integration` | `project_id`はfull以外の4 operationで必要とdescriptionに明記。文字列 |
| `RawDataAccess` | `query` | `audience_id`文字列。schema上はoperationのみrequiredだが、対象Parent Segmentを省略した意味を推測しない |
| `MasterSegmentColumn` | `view_clear`, `view_pii`, `blocked` | `column_identifiers`文字列。例: `1$attribute.customers.age,1$attribute.customers.first_name`。`view_non_pii`は現行enumにない |
| `MasterSegmentAllColumns` | `view_clear`, `view_pii`, `blocked_only_for_migration_purpose` | `audience_id`文字列。個別列の`blocked`と同じenumではない。migration-purpose値を通常のBlocked作成に流用しない |

併記される別resource: `CookieConsent`は`view` / `edit` / `full`、`UniversalConsent`は`full`。これらの存在はPII visibilityが同意状態ではないこととも整合するが、詳細な同意管理機能の権限設計は本調査対象外。

`PersonalizationStudio`の`full`も現行schemaに存在する。Audience Studioの`Segmentation`とは別resourceであり、必要性未確認のまま一緒に付けない。本書ではPersonalization Studioの詳細調査はしていない。

**APIとUIのギャップ:** ConsoleではAudience defaultをBlockedにできると説明される一方、現行APIの`MasterSegmentAllColumns`には通常の`blocked`がない。default BlockedのAPI表現を推測で生成しない。手動設定・既存公式レスポンスの確認・サポート確認を要する未解決項目にする。個別列のidentifierも例から未知のbehavior形式を発明せず、確認できた正式identifierだけ使う。

### 7.2 列制御のAPI形

`AccessControlColumnPermission`は`tags`必須。`except`はnullable boolean、`masking`はnullable stringでenumは`hash`のみ、`scope`はnullable object。scopeがある場合は`type`と`names`必須。

| 公式例 | 意味 |
|---|---|
| `{"tags":[]}` | accessibilityなし |
| `{"tags":[],"except":true}` | 全タグにView |
| `{"tags":["PII"],"except":true}` | PII以外にView。後から増えたタグも対象になり得る |
| `{"tags":["PII"]}` | PIIをView |
| `{"tags":["PII"],"masking":"hash"}` | PIIをMasked |

`deny`、`mask`、`allow`等の別フィールドや、`masking: "null"`を創作しない。`except: true`を禁止フラグと誤訳しない。

### 7.3 タグAPIの補助証拠と移行注意

タグ定義・付与を自動化する場合だけ参照する補助情報。

- column annotation付与の公式routeはdata-definition repositoryの`POST /v1/column-annotation/bulk`。例は`tableId` queryと`relationships.annotation-type.data.id/type`、`relationships.column.data.id/type`を使う。
- annotated schema API本文のparameter表記は`tableID`、別例のqueryは`tableId`で表記揺れがある。大小文字を推測で統一して実行しない。
- `attributes.sensitive`はUIタグ付けではサポート終了。APIではlegacy schema annotationとの後方互換用に残る。`sensitive: true`を現行Policy Tag付与・マスキングの代わりにしない。
- タグ定義の`name`がPermission Policy APIから参照される。表示色やhumanReadableNameをそのままpolicyの`tags`に入れない。

**設計推奨:** 公開schemaに値があることは、その操作の業務承認を意味しない。ワークブックではUI label、resource、operation、scope、identifier、根拠URLを別列にし、未解決マッピングは`要確認`にする。

出典: [現行OpenAPI（機械可読schemaの基準）](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)、[列タグAPI例](https://docs.treasure.ai/products/control-panel/security/tag-management/tag-based-access-control-using-the-rest-api)、[Annotated schema APIs](https://docs.treasure.ai/products/control-panel/security/tag-management/annotated-schema-apis-for-data-classification)、[タグ付与API・sensitiveのlegacy注意](https://docs.treasure.ai/products/control-panel/security/tag-management/attaching-and-searching-for-tags-using-the-rest-api)。

## 8. AI Studioへのexport: 権限定義のコピーではない

### 8.1 公式の操作・意味

1. Administratorまたはdelegated administratorでConsoleの`Control Panel > Policies`を開く。
2. **1〜20ポリシー**を選択する。0件または21件以上はExport不可。
3. `Export` → `Export policy definition`。
4. `Copy to Clipboard`でJSON全体をコピーし、AI Studio connector追加時の`Policy export document`へそのまま貼る。

確認できたJSONキーは`version`、`site`、`stage`、`account_id`、`policy_ids`。**中身はポリシーIDとアカウント・環境情報であり、各ポリシーのpermission定義ではない。** サンプルの値を使い回さず、同じCDPアカウント・環境からexportする。編集するとvalidation/connectionエラーになり得る。

- connectorにはユーザー自身に付いたポリシーのうち、選択したものだけが渡る。権限の追加には使えない。
- `Policy export document`は**任意**。空欄はconnector側の追加制限なしで、各ユーザー自身の権限範囲で動く。空欄は「アクセスなし」ではない。
- 各人が自分の接続をauthorizeする。connector資料は個人接続ごとにTD sub-userを作成し、shared service accountを設定する方式ではないと説明する。本書では認証実装は調査しない。
- `Assigned policies`で接続に渡ったもの、`Pinned Policies` / `View document`でconnector指定を確認できる。

### 8.2 持ち出し・変更リスク

- 既存connectorのpoliciesは編集不可と資料に明記。差し替えにはconnectorの置換が必要で、全memberの接続が削除され各人の再authorizeが必要。free accountは削除してpolicy変更する操作ができない。
- アカウント／環境違いのJSONは接続失敗の原因。ユーザーに該当policyが付いていない場合は一部または全部のアクセスがなくなる。
- JSONにはsecretそのものはないが、account/site/stage/policy IDという内部構成情報がある。**設計推奨:** 公開配布ワークブック、例示資料、外部共有ログには実値を載せない。
- exportがpermissionのsnapshotではないので、export JSONだけを権限監査の証拠にしない。**設計推奨:** export日時、対象policyの定義、ユーザー割当、実効権限試験を別に記録する。後日のpolicy変更の反映タイミングはこのexport記事からは確定できないため、変更後に実接続で再確認する。
- Auto modeでは`tdx` commandが承認なしで動く場合があるとconnector資料が警告する。承認promptだけをセキュリティ境界にせず、connectorとPBPを最小化する。
- agentの実行環境へデータを渡す経路は、download・列制御・出力内容も審査する。「UIでPII非表示」だけをAI持ち出し対策にしない。

本調査で確認したexport手順はConsole UI。専用export APIのendpointやJSONを手作りする手順は、このページにはない。Skillがexport文書を推測生成しない。

出典: [Export手順](https://docs.treasure.ai/products/control-panel/security/policies/exporting-policies-for-ai-studio)、[connector・任意入力・変更制限](https://docs.treasure.ai/products/ai-studio/connections/treasure-data)、[AI Studio security](https://docs.treasure.ai/products/ai-studio/security/access-control)。

## 9. ConsentとPIIを分離して質問する

**公式の区別:** glossaryのPIIはPersonally Identifiable Informationというデータ分類。Cookie ConsentはCookie設定前に本人の同意を集めるbanner/SDKの仕組み。Audience visibilityのPIIは、担当者への非表示と一定利用を制御する設定であり、本人の配信同意を表す値ではない。

**設計推奨（業務設計）:**

- 「メールアドレスを担当者に見せますか」と「その顧客へこの用途で配信してよいですか」を別の設問にする。
- PII visibilityでメールをActivationへ出せることは、配信同意済みを意味しない。
- Cookie同意だけでメール配信同意や他チャネル同意まであると扱わない。
- セグメント条件・除外リスト・配信先の抑止設定に使う、実在する同意／取消／退会等の項目を確認する。項目名・法的要件・同意ロジックは顧客の承認事項で、Skillが推定しない。
- workbookに「可視性・機密区分」と「利用目的・対象チャネル・同意根拠・取消反映・除外ロジック」を別欄で持つ。後者はTD APIの列permissionキーではない。

出典: [Glossary](https://docs.treasure.ai/products/glossary)、[PIIでもActivation利用可](https://docs.treasure.ai/products/control-panel/security/policies/setting-audience-column-visibility)、[CookieConsent/UniversalConsentが別resourceであることの証拠](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)。

## 10. 対話Skillとモダンワークブックへの落とし込み（設計推奨）

ここは製品仕様ではなく、上記仕様から導く再利用可能な設計手順。

### 10.1 マーケター向けの対話順

一度にAPI用語を並べず、業務の場面から数問ずつ進める。

1. **誰の仕事か**: 「施策を見るだけ／対象者を作る／配信設定／配信開始／AIに質問／agentを開発・公開」のどれか。複数の役割を分離。
2. **どの仕事場か**: Parent Segmentの実名とID、全フォルダーか特定フォルダーか。URLからIDを推測しない。情報がなければ未確定とする。
3. **個人値を見せる必要か**: 全列一括ではなく、メール・会員ID・住所等について「画面表示」「条件利用」「配信出力」「AIクエリ」を分ける。
4. **どこへ出してよいか**: Activation、Profiles API、AI Studio結果取得を別チャネルとして聞く。同意条件・配信先の承認も別項目。
5. **AIは利用だけか開発もか**: Projectごとのchat/edit/内部公開/外部公開。Raw Data Access要否。source tableへの直接アクセス要否。
6. **既存許可の確認**: Columns full、全フォルダーFull Control、unscoped column rule、Clear未設定、広いLLM fullの混在を確認。設計だけで実効権限確認済みにしない。
7. **UI/APIで設定できるか**: DBスコープ列制御はAPI-onlyとして明示。Audience default BlockedのAPI表現等の未確定事項を停止条件に。
8. **レビューと承認**: 日本語のbefore/after、影響対象、持ち出し、失敗時の戻し方を提示。API実行は別段階の明示承認にする。

### 10.2 ワークブックの推奨構成

以下のsheet名・フィールド名は**Skillの内部設計**であり、TD APIキーではない。

| シート | 主な情報・UI |
|---|---|
| はじめに | 手順、作成時点、対象site/account、調査範囲、未確認事項、凡例 |
| 業務ロール | 日本語の役割・できること・できないこと、担当部門、承認者 |
| 対象一覧 | Parent Segment/Folder/Projectの実名と確認済みID、全件か個別か、証拠 |
| 顧客情報の扱い | 物理列、Audience属性、Policy Tag、visibility、None/View/Masked、source/outputの区別 |
| 同意と持ち出し | 利用目的、チャネル、同意根拠、除外条件、Activation/Profiles API/AIへの出力可否 |
| 権限設計 | UIラベルとAPI resource/operation/scopeを別列にした一覧、根拠URL、設定経路UI/API/manual |
| 実効権限レビュー | ユーザーの全policy、祖先folder、広いgrant、Columns full、scoped/unscoped、最終結果、衝突理由 |
| テスト | 誰が・どの経路で・何が見える／送れるべきか、期待、実測、証跡、合否 |
| 変更承認 | 前後差分、保持すべき既存ルール、削除影響、rollback、承認者、承認日時、実行結果 |
| 根拠と未解決 | URL、確認日、UI/API差異、上限差異、要サポート確認 |

表示: filter、固定見出し、入力規則、役割別の集約、読みやすい日本語、広い権限・持ち出し・未確認の警告表示。状態は`設計中 / 要確認 / 承認待ち / 承認済み / 適用済み / 検証済み`を分け、色だけでなく文字でも示す。秘密値と顧客実データのサンプルは含めない。

### 10.3 安全な初期案

- Audience Studioは必要なParent Segmentとフォルダーだけ。最初はView、Profiles表示なし。Full Controlは編集理由がある範囲だけ。
- Audience visibilityはBlockedを起点に、業務上必要な非機密属性だけClear。PIIは「非表示だがActivationで使用する」要件に限って検討。既存列へのresetは別承認。
- 物理列はdefault Noneを最小権限の起点とする。業務上必要な列／tagを明示する方式と、default View + PII Maskedという公式レシピを比較し、未タグ列の露出を理解して選ぶ。
- Raw Data Accessは不要ならNone。必要なParent SegmentだけQuery。LLM Projectは必要なProjectのchatから検討。
- 外部公開、全Project full、全Profiles API Tokens、全フォルダーFull Control、グローバルViewは既定で追加しない。
- AI StudioのPolicy export documentは空欄の意味を明示し、制限不要との明示承認がない限り、必要なpolicyのみを選んだexportを検討。
- PBP設計・workbook生成はread-onlyの設計工程。適用を依頼されても、未確認ID・未解決schema・未承認diffがあれば停止。

### 10.4 任意API適用の承認ゲート

この調査では実行していない。将来の実装時は次をすべて満たす。

1. 対象site/account、policy ID、利用者、対象resource IDを確認する。
2. 現在の完全な定義・column rulesを取得し、別の設計工程で作った案と比較する。
3. 追加許可、削除許可、他利用者への影響、scoped/unscoped、PII持ち出し、全置換箇所を日本語で示す。
4. 秘密値を含めない計画とpayload previewを提示し、対象・差分に対する明示承認を得る。
5. 承認された範囲のみ変更する。column_permissions PATCHは完全配列置換なので保持分を欠かさない。
6. GETで保存状態を比較し、対象ユーザーの権限で正例と負例をテストする。管理者アカウントでの成功だけでは完了にしない。
7. 失敗・想定外露出・不整合があれば停止し、承認済みrollback計画に従う。自動的なFull付与による修復をしない。

根拠となる製品仕様: [DBスコープAPIの置換・合成](https://docs.treasure.ai/products/control-panel/security/policies/database-scoped-column-level-access-control)、[可視性の既定値・合成](https://docs.treasure.ai/products/control-panel/security/policies/how-is-audience-studio-visibility-affected-by-column-visibility-types)、[PII保護の迂回条件](https://docs.treasure.ai/products/customer-data-platform/ai-agent-foundry/security/configure-column-level-access-control-for-pii)、[connector制限](https://docs.treasure.ai/products/ai-studio/connections/treasure-data)。

## 11. 具体的ユースケースと受入試験（設計推奨）

| ケース | 初期案 | 必須の負例・確認 |
|---|---|---|
| ブランド担当が自社の顧客層を作る | 対象Parent Segment・担当folderだけFull Control、Profilesは不要ならoff。非機密の条件項目をClear、メールはPII等を検討 | 他ブランドfolderが見えない／編集できない。メール生値がprofileやルール候補に出ない。親folderのFull Controlが残らない |
| メール担当は宛先を見ずに配信設定 | 承認済みtemplateを使うTemplate Access、メールはPII、承認されたmappingのみ | PIIでもメール出力が可能であることを説明。同意なし・取消済みが除外されることを別試験。Blocked項目はmapping候補にない |
| 分析者にはメールをhashで渡す | 物理列Policy Tag + Masked、Columns fullを除外、Query Only、必要なデータ範囲のみ | source/output両方のPII、他のView grant、Full/Edit迂回、previewとqueryの差、`time`例外を確認。hashを匿名化と呼ばない |
| AI利用者は承認済み顧客agentだけ利用 | 対象LLM Project chat、必要な場合のみRaw Data Access query、列制御、限定connector policy | 別Projectの編集・内部/外部公開ができない。source queryで生PIIが返らない。結果取得にはdownload境界も審査 |
| 子会社ごとに同名tagの列許可を変える | DB名scopeを指定し、全ルールをAPIで棚卸し | unscoped ruleから未タグ列等にアクセスが復活しない。Consoleに見えないruleを無視しない。DB改名後のscopeを点検 |
| Journeyの企画と開始を分離 | 企画者はEdit、開始承認者は必要範囲のFull。folder制御も一致 | Editでlaunch不可、Viewのみfolderでは編集不可。PBP移行時に自動Journey Fullが残っていない |
| 退職・担当変更でPIIを絞る | 全policyとowner/last updater依存を確認して権限を縮小 | 既存Activationのmanual/scheduled run、既存rule/token/modelの表示・編集に影響がないか、または意図した停止になっているか |

受入試験の基本セット:

- 正例: 必要なParent Segment/folder/Projectが使える。
- 負例: 他部門範囲、Profiles、生PII、Blocked mapping、未承認Project編集・公開が使えない。
- union負例: 別policyからClear/View/Fullが残っていない。
- query経路: 通常Audience操作、agent raw query、source table直接参照、preview、結果取得を区別。
- lifecycle: 新規列、refresh、DB改名、最終更新者変更、policy割当変更後を確認。
- connector: exportなし・対象policyあり・対象policy未割当で期待どおりか。実行可能と結果をchatへ持ち出せることを区別。

仕様根拠: [Audience設定](https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-audience-studio-permissions-using-td-console)、[可視性の機能影響](https://docs.treasure.ai/products/control-panel/security/policies/how-is-audience-studio-visibility-affected-by-column-visibility-types)、[列制御](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-column-level-access-control-permissions)、[AI向けPII](https://docs.treasure.ai/products/customer-data-platform/ai-agent-foundry/security/configure-column-level-access-control-for-pii)、[Journey](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-journey-permissions-for-batch-journeys)。

## 12. 未解決事項・取り違えてはいけない点

| 項目 | 調査時点の扱い |
|---|---|
| Audience visibilityの「4種類」 | 本文の実体は3種類。第4値を創作しない |
| default BlockedのAPI表現 | UI説明とAllColumns enumに差。migration用enumを一般用途へ流用しない |
| 予測スコアの特定folder利用 | 基本設定と専用記事で粒度が異なる。機能version・対象配置を確認 |
| 個人profile表示条件 | 基本記事のProfile Viewと予測記事の全folder要件を合わせてテスト |
| Traffic Control前提 | Full必須という文章とLimited設定手順が併存。Journey前提も確認 |
| 物理列default Viewのレシピ | 公式のAI recipeとdefault Noneによるallowlist設計は目的が異なる。一律にViewへ変更しない |
| annotation上限 | 25,000と10,000が併存。現在の環境を確認 |
| タグAPI tableId/tableID | パラメーター表記差。推測実行しない |
| export後のpolicy変更反映タイミング | export文書はID参照だが、更新反映タイミングの保証は当該記事では未確認 |
| 全API/engineの列制御対応 | 参照記事に完全なmatrixなし。使う経路で検証 |
| None / Blocked / except | 他policyを打ち消すdenyではない。`except`は対象選択でありdenyフラグではない |
| PII / consent / hash | それぞれ分類・利用同意・表現変換。相互代替しない |

根拠: 本書各節に示した公式URLおよび[公開OpenAPI](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)。不明な点は「要確認」とし、架空のpermission/API keyや自動的なFull grantで埋めない。

## 13. 訪問URL一覧・取得不能／対象外の記録

### 13.1 本文を取得・確認した公式ページ

以下はすべて取得成功。WebFetchを入口とし、重要なリンクとAPI enumは公開のpage-data/OpenAPIを直接取得して補完した。外部サービスへ顧客名・個人情報は送信していない。ログインを要するTD実アカウントのAPIは一切呼んでいない。

1. https://docs.treasure.ai/products/control-panel/security/policies
2. https://docs.treasure.ai/products/control-panel/security/policies/policy-based-audience-studio-permissions
3. https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-audience-studio-permissions-using-td-console
4. https://docs.treasure.ai/products/control-panel/security/policies/policy-based-composable-audience-studio-permissions
5. https://docs.treasure.ai/products/control-panel/security/policies/policy-based-activation-template-permissions
6. https://docs.treasure.ai/products/control-panel/security/policies/pbp-traffic-control-permissions
7. https://docs.treasure.ai/products/control-panel/security/policies/predictive-scoring-and-folder-based-permission-overview-1
8. https://docs.treasure.ai/products/control-panel/security/policies/policy-based-journey-permissions-for-batch-journeys
9. https://docs.treasure.ai/products/control-panel/security/policies/about-audience-column-visibility-control
10. https://docs.treasure.ai/products/control-panel/security/policies/setting-audience-column-visibility
11. https://docs.treasure.ai/products/control-panel/security/policies/how-is-audience-studio-visibility-affected-by-column-visibility-types
12. https://docs.treasure.ai/products/customer-data-platform/audience-studio/segment/folder/folder-based-permissions
13. https://docs.treasure.ai/products/control-panel/security/policies/policy-based-column-level-access-control-permissions
14. https://docs.treasure.ai/products/control-panel/security/policies/database-scoped-column-level-access-control
15. https://docs.treasure.ai/products/control-panel/security/tag-management/about-column-level-access-control
16. https://docs.treasure.ai/products/control-panel/security/tag-management/implementing-column-level-access-control
17. https://docs.treasure.ai/products/control-panel/security/tag-management/about-tags
18. https://docs.treasure.ai/products/control-panel/security/tag-management/creating-editing-and-deleting-tags
19. https://docs.treasure.ai/products/control-panel/security/tag-management/attaching-tags-to-columns
20. https://docs.treasure.ai/products/control-panel/security/tag-management/understanding-access-control-for-tags
21. https://docs.treasure.ai/products/control-panel/security/tag-management/understanding-access-control-for-column-tags
22. https://docs.treasure.ai/products/control-panel/security/tag-management/tag-based-access-control-using-the-rest-api
23. https://docs.treasure.ai/products/control-panel/security/tag-management/annotated-schema-apis-for-data-classification
24. https://docs.treasure.ai/products/control-panel/security/tag-management/attaching-and-searching-for-tags-using-the-rest-api
25. https://docs.treasure.ai/products/customer-data-platform/ai-agent-foundry/security/configure-column-level-access-control-for-pii
26. https://docs.treasure.ai/requirements-and-limitations/list-of-upper-limits-max-on-treasure-data
27. https://docs.treasure.ai/products/control-panel/security/policies/policy-based-llm-permissions
28. https://docs.treasure.ai/products/control-panel/security/policies/setting-workflow-and-audience-studio-llm-permissions （Audience/LLM部分のみ）
29. https://docs.treasure.ai/products/control-panel/security/policies/exporting-policies-for-ai-studio
30. https://docs.treasure.ai/products/control-panel/security/policies/about-policy-based-permissions （基本的なPBP説明のみ）
31. https://docs.treasure.ai/products/ai-studio/connections/treasure-data （policy欄・制限・持ち出し境界のみ）
32. https://docs.treasure.ai/products/ai-studio/security/access-control （CDP policy・列PII・結果取得境界のみ）
33. https://docs.treasure.ai/products/glossary （PII/Cookie Consentのみ）
34. https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml （Audience/列/LLM resource schemaのみ）

### 13.2 正確なリンク／schemaの補完に使った公開URL

35. https://docs.treasure.ai/page-data/shared/sidebar-sidebars.yaml.json
36. https://docs.treasure.ai/page-data/products/control-panel/security/policies/policy-based-audience-studio-permissions/data.json
37. https://docs.treasure.ai/page-data/products/control-panel/security/policies/setting-policy-based-audience-studio-permissions-using-td-console/data.json
38. https://docs.treasure.ai/page-data/products/control-panel/security/policies/about-audience-column-visibility-control/data.json
39. https://docs.treasure.ai/page-data/products/control-panel/security/policies/setting-audience-column-visibility/data.json
40. https://docs.treasure.ai/page-data/products/control-panel/security/policies/how-is-audience-studio-visibility-affected-by-column-visibility-types/data.json
41. https://docs.treasure.ai/page-data/products/control-panel/security/policies/policy-based-column-level-access-control-permissions/data.json
42. https://docs.treasure.ai/page-data/products/control-panel/security/policies/database-scoped-column-level-access-control/data.json
43. https://docs.treasure.ai/page-data/products/control-panel/security/policies/policy-based-llm-permissions/data.json
44. https://docs.treasure.ai/page-data/products/control-panel/security/policies/policy-based-composable-audience-studio-permissions/data.json
45. https://docs.treasure.ai/page-data/products/control-panel/security/policies/policy-based-activation-template-permissions/data.json
46. https://docs.treasure.ai/page-data/products/control-panel/security/policies/pbp-traffic-control-permissions/data.json
47. https://docs.treasure.ai/page-data/products/control-panel/security/policies/policy-based-journey-permissions-for-batch-journeys/data.json
48. https://docs.treasure.ai/page-data/products/control-panel/security/policies/predictive-scoring-and-folder-based-permission-overview-1/data.json
49. https://docs.treasure.ai/page-data/products/control-panel/security/policies/exporting-policies-for-ai-studio/data.json

補助的に公式ドメイン内のAudience/PII/consentをweb searchし、上記URLに収束した。検索要約だけで新たなpermission値を採用していない。

### 13.3 取得不能inventory

- **公式ページの取得不能は0件。** 認証回避や非公開ページの推測取得は行っていない。
- WebFetchがOpenAPIを`.bin`として保存したためRead toolではテキストとして開けなかったが、UTF-8本文をPythonで読み、enumを確認できた。これは資料自体の取得不能ではない。
- UI screenshotの中にしか存在しないcheckbox表示名・画面差異は、現行OpenAPIで確認できるキーと分けて「実画面要確認」に残した。

### 13.4 リンクは確認したが対象外のため本文を調べていないもの

以下は「取得失敗」ではなく、依頼スコープによる意図的な除外。

- https://docs.treasure.ai/products/control-panel/security/policies/how-authentications-permissions-affect-activations-in-the-audience-studio — Authentication権限は別担当。
- https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-in-td-console — 同上。
- https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api — 汎用policy CRUDは別担当。resource schemaだけは公開OpenAPIで確認。
- https://docs.treasure.ai/products/control-panel/security/policies/creating-policies
- https://docs.treasure.ai/products/control-panel/security/policies/applying-policies
- https://docs.treasure.ai/apis/endpoints/endpoints — site/endpoint確定は別資料。
- https://docs.treasure.ai/products/control-panel/security/policies/about-database-access-control — 汎用Database権限は対象外。
- https://docs.treasure.ai/products/customer-data-platform/composable-cdp
- https://docs.treasure.ai/products/customer-data-platform/composable-cdp/audience-studio/snowflake
- https://docs.treasure.ai/products/customer-data-platform/composable-cdp/audience-studio/databricks
- https://docs.treasure.ai/products/customer-data-platform/composable-cdp/audience-studio/bigquery — Composable接続実装は対象外、権限専用記事は確認済み。
- https://docs.treasure.ai/products/customer-data-platform/data-workbench/databases/creating-or-viewing-tables
- https://docs.treasure.ai/apis/td_api_v3-public/tables — 一般table操作は対象外。
- https://docs.treasure.ai/products/control-panel/security/tag-management/searching-and-filtering-for-databases-and-tables-with-tags
- https://docs.treasure.ai/tools/cli-and-sdks/listing-and-reviewing-tags-using-the-rest-api
- https://docs.treasure.ai/products/control-panel/security/tag-management/creating-editing-and-deleting-tags-using-the-rest-api — 一般検索・tag CRUDは対象外。列制御に必要な分類・権限・annotation schemaは本書の訪問済みページで確認。
- https://docs.treasure.ai/products/ai-studio/query/query-execution#fetching-results-requires-the-cdp-download-permission — query実行全般は対象外。download境界は訪問済みaccess-control資料から記載。

Git操作・既存ファイルの編集・TD実環境API呼び出しは行っていない。本書の新規作成のみ。
