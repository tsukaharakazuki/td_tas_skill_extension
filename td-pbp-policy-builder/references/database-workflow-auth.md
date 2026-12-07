# Database・Workflow・Authentications / Sources / Destinations のPBPリファレンス

調査日: 2026-12-07。公式公開ドキュメントのみを確認。TDアカウントのAPI呼び出し、顧客データの取得、権限変更は実施していない。

この文書は、日本語の対話型ポリシー設計スキルの参照資料。対象は **Database、Workflow、接続認証情報（Authentications）、取込設定（Sources）、出力先利用（Destinations）** に限定する。Audience全般、列レベル、LLM、一般的なポリシー作成・割当操作は別資料の担当。AuthenticationがActivationにどう効くかは、認証権限の境界を誤説明しないために限り確認した。

## 1. まず利用者に伝えること

> 「データを見る」「処理を動かす」「外へ渡す」「接続設定を変える」は別の権限です。普段のお仕事に合わせて、一つずつ決めましょう。たとえば『クエリを実行できる』だけでは、全件ダウンロードや外部への出力までできるとは限りません。

### 前提と既定値の扱い

- **確認済み:** Policiesは契約に含まれるアカウント向けの機能。Account Owner / Administratorが定義・管理する。必要な場合は担当者に有効化を確認する。[S01]
- **確認済み:** Database PBPを有効化すると従来のユーザー単位のDatabaseアクセス管理は使えなくなり、旧モデルに戻せない。Database管理者にも、必要な`Full Access`ポリシーを自身へ割り当てるよう明記されている。「管理者だからDBは自動で全権」と説明しない。[S02][S03]
- **確認済み:** Authenticationのgranular permissionsが未有効だと、説明と挙動・payloadが異なる可能性がある。Customer Successへ確認する。[S09]
- **確認済み:** Databaseの`Not Configured`は閲覧・アクセス不可。Workflowは何も選択しないと権限なし。[S05][S12]
- **未記載:** 新規ポリシー作成時に各チェックが何に初期設定されるか、Database / Authenticationの有効化時に全既存権限がどう自動移行されるか、全カテゴリ共通の競合解決ルール。スクリーンショットの選択状態を製品の既定値とみなさない。
- 本スキルで「最小権限を初期提案にする」のは**設計上の推奨**であり、TDの製品既定値ではない。

### 複数ポリシー・権限の足し合わせ

- 一人に複数ポリシーを割り当てられる。[S01]
- Workflow資料は明確に **“Permissions are additive”** とする。例: 全プロジェクトの`View` + 本番プロジェクトだけの`Edit` / `Run` → 対象者は本番で`View` / `Edit` / `Run`、それ以外は`View`のみ。[S06]
- **この調査範囲で明文確認できた加算規則は上記Workflowの例。** Database / Authenticationを含む全カテゴリ共通のdeny優先順位・競合規則は、今回の対象ページとスキーマには説明がない。一般ルールの断定は共通リファレンス側の根拠に従う。
- 安全上、あるポリシーだけを狭めて「このユーザーは制限できた」と判断しない。他の割当ポリシー、ユーザーへの直接権限、Workflowの実行用キーを合わせて確認する。`Authentications: []`等はその設定の権限を空にする例であり、他のポリシーのgrantを打ち消す明示denyとしては説明されていない。[S09][S10]

## 2. Database — 対象DBとできる仕事を分ける

出典: [概要 S02](https://docs.treasure.ai/products/control-panel/security/policies/about-policy-based-database-permissions)、[Console設定 S03](https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-database-permissions-in-td-console)、[API設定 S04](https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-database-permissions-using-the-api)、[詳細マトリクス S05](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-database-permissions-matrix)。

### 2.1 利用者向けの対応表

| UI表示 | APIキー / operation | お仕事に置き換えた意味・範囲 |
|---|---|---|
| Not Configured | 設定なし。専用の`none` operationはない | DBを一覧・閲覧・利用できない |
| Full Access | `Databases` / `manage` | **アカウント内すべてのDB**。DB作成、管理、削除、ダウンロードを含む全権限 |
| Limited Access | 単一のoperationではなく、以下の権限の組合せ | 指定したDBに対し必要な仕事だけを許可 |
| Manage Own / Manage Own Database | `Databases` / `owner_manage` | 自分でDBを作成でき、そのDBの所有者として管理・削除できる |
| Download / Download Database | `Databases` / `download` | すでにアクセス可能なDBのクエリ結果をダウンロード・閲覧するための追加権限 |
| General Access | `Databases` / `edit` + `ids` | 指定DBのクエリ、テーブル作成、データ取込、メタデータ更新等 |
| Query-only / Query Only | `Databases` / `query` + `ids` | 指定DBを一覧し、テーブル・メタデータを見てクエリを実行 |
| Import-only / Import Only | `Databases` / `import` + `ids` | 指定DBでテーブル作成・データ取込。クエリ権限は同じ行に含まれない |

**Full Accessの取り違えに注意:** 旧Database AccessのFull Accessは「特定DBに対する全権限（Downloadを含む）」。PBPのFull Accessは「全DBに対する全権限」。旧設定名をそのまま置き換えない。[S05][S18]

### 2.2 マトリクスに明記された操作

下表は公式が列挙した内容。列挙にないDDLや削除操作を、名前から推測して追加しない。

| 権限 | 明記された操作 |
|---|---|
| Full Access | DB一覧・読取・クエリ・更新・取込・作成・削除・ダウンロード、テーブル一覧、テーブルへの取込、メタデータ読取・更新 |
| Manage Own | 自分のDBの一覧・読取・クエリ・更新・取込・作成・削除、テーブル一覧、テーブルへの取込、メタデータ読取・更新 |
| General Access | 対象DBの一覧・クエリ、テーブルへの取込、テーブル一覧・作成、メタデータ読取・更新 |
| Query-only | 対象DBの一覧・クエリ、テーブル一覧、メタデータ読取 |
| Import-only | 対象DBの一覧、テーブルへの取込、テーブル作成、メタデータ読取 |

原文はFull Access / Manage OwnのリストでDB一覧を重複記載しているため、ここでは重複を除いた。Manage Own行にDownloadは列挙されていないので、自分のDBならダウンロードも当然できると約束しない。[S05]

### 2.3 Downloadなしの制限は、画面だけではない

**確認済み** [S05]:

1. Downloadがなければ、データをダウンロードできない。
2. Consoleで表示できるクエリ結果は **50件**。
3. Treasure Workflowでもジョブ結果が利用できない。具体例として`td>`の`store_last_results: true`と`td_for_each>`が挙げられている。
4. `manage`には`owner_manage`、`download`、`edit`、`query`、`import`が含まれる。[S04]

**対話での確認例:**

> 「結果は画面の少量プレビューだけで十分ですか。それともCSV等の取得や、Workflowで結果を受け取る処理にも使いますか。Downloadを外すと、後者にも影響する場合があります。」

**未記載:** Downloadがない場合の個別REST結果取得エンドポイントの詳細、複数DBクエリでの判定単位、外部exportとの相互作用、SQLで少量ずつ繰り返し取り出す場合の防止保証。この資料から「50件表示だから漏えいを完全防止」「Downloadなしならあらゆる外部送信が禁止」とは言えない。

### 2.4 DatabaseのAPI定義

現行の[OpenAPI S15](https://docs.treasure.ai/apis/td_api_v3-public/access-control-permissions/updatepermissionbypolicyid) / [YAML S16](https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml)で確認:

- リソース名は大文字小文字を含めて **`Databases`**。
- 各配列要素に`operation`（string）が必須。
- operation enum: `query`, `edit`, `import`, `manage`, `owner_manage`, `download`。
- `ids`はDB IDの**カンマ区切りstring**。`query` / `edit` / `import`で必要。DB名や数値配列ではない。
- `download` / `owner_manage`は対象DBの`ids`を必要とするものとして定義されていない。これらに任意のDB絞込み機能があると推測しない。

説明用の構造例。`1,2`は架空のIDであり、本番へそのまま送信しない。

```json
{
  "Databases": [
    {"operation": "query", "ids": "1,2"},
    {"operation": "download"}
  ]
}
```

上記は対象DBのクエリとDownloadの例であり、DB全権・外部出力・Workflow実行を自動で付けるものではない。

**文書上の揺れ:** API設定記事の冒頭表はImport / Queryを「any database」と記す一方、具体例には`ids`があり、OpenAPIも対象IDを要求する。スキルは**指定DBが必要なoperationとして扱う**。`Owner_Manage`の説明に`owner_manager`という表記があるが、payloadの正しい値は`owner_manage`。一部curl例のスマートクォートや`<db_id>`プレースホルダーはそのままでは有効なJSONではない。[S04][S15][S16]

### 2.5 Consoleの設定場所

`Control Panel > Policies > 対象ポリシー > Permissions > Database Workbenchの編集`。Full AccessまたはLimited Accessを選ぶ。Limitedでは対象DB別の設定に加え、`Manage Own Database` / `Download Database`のYesを必要時だけ選び、保存する。記事内で画面選択順の記述に揺れがあるため、見えているUIを確認して進める。[S03]

## 3. Workflow — 見る・実行する・編集するを別々に決める

出典: [Workflow権限 S06](https://docs.treasure.ai/products/control-panel/security/policies/workflow-permissions)、[UI / CLIマトリクス S07](https://docs.treasure.ai/products/control-panel/security/policies/workflow-permissions/workflow-permissions-matrix)、[Data Workbench S12](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-data-workbench-permissions)。

### 3.1 範囲とAPIキー

| 範囲 | リソース名 | 必須フィールド | operation |
|---|---|---|---|
| 全プロジェクト | `WorkflowProject` | `operation` | `view`, `run`, `edit` |
| 指定プロジェクト | `WorkflowProjectLevel` | `operation`, `name`（string。プロジェクト名） | `view`, `run`, `edit` |

- Globalとプロジェクト単位を組み合わせられる。グローバルView + 特定プロジェクトだけRun / Editが公式例。[S06]
- `View`, `Run`, `Edit`は独立した操作として設計する。RunやEditを付ければViewが自動で付く、という階層構造を想定しない。マトリクスには`Run`単独、`Edit`単独などの組合せも記載される。[S07]
- Consoleに見えるのはグローバル権限または対象プロジェクト権限があるWorkflow。アクセスできないものは除外される。[S06]
- **反映に最大5分かかる場合がある。** 保存直後の見え方だけで成功・失敗を断定しない。[S06]
- 正確なAPIフィールドは現行OpenAPIでも確認済み。`WorkflowProjectLevel`はプロジェクトIDではなく`name`を使う。[S15][S16]

説明用の構造例。`example_project`は架空の名前。

```json
{
  "WorkflowProject": [
    {"operation": "view"}
  ],
  "WorkflowProjectLevel": [
    {"operation": "run", "name": "example_project"}
  ]
}
```

### 3.2 UIとCLIで必要権限が異なる操作もある

以下は公式TD Toolbeltの`td wf`コマンド表。`tdx`の同名コマンドが全く同じだと読み替えていない。[S07]

| 行為 | Console UIで必要 | TD Toolbelt CLI | CLIで必要 |
|---|---|---|---|
| Workflow作成 | GlobalまたはProject-LevelのEdit | 記載なし（n/a） | Edit |
| Workflowプロジェクト作成 | **Global Edit** | 記載なし（n/a） | Edit（表の記載どおり。Globalとの限定はこのセルにはない） |
| ローカル実行・ローカルclientモード | n/a | `td wf run`, `init`, `check`, `scheduler`, `selfupdate` | n/a |
| Consoleから実行 | View + Run | n/a | n/a |
| WorkflowをTDへpush | n/a | `td wf push` | Edit |
| Workflow一覧 | View | `td wf workflows` | View |
| 今後のスケジュール確認 | View | `td wf schedules` | View |
| Workflowダウンロード | n/a | `td wf download` | View |
| secrets設定・一覧・削除 | View + Edit | `td wf secrets` | View + Edit |
| 開始 | View + Run | `td wf start` | View + Run |
| 失敗状況確認 | View | `td wf sessions` | View |
| ログ確認 | View | `td wf logs` | View |
| タスク一覧・確認 | View | `td wf tasks` | View |
| 再試行 | View + Run | `td wf retry` | View + Run |
| Workflow停止 | **View + Run** | `td wf kill` | **Run** |
| 過去時刻分の実行開始 | View + Run | `td wf backfill` | View + Run |
| 将来時刻へスケジュールをスキップ | View + Run | `td wf reschedule` | View + Run |
| スケジュール無効化 | View + Run | `td wf disable` | View + Run |
| スケジュール有効化 | View + Run | `td wf enable` | View + Run |
| sessionのattempts確認 | View | `td wf attempts` | View |
| 実行中session attemptの削除・停止 | **View + Edit** | `td wf delete` | **View + Edit** |
| プロジェクト一覧 | View | `td wf projects` | View |

**対話での重要点:** 「Runだけ」は実行開始だけを意味しない。スケジュール有効・無効、再試行、backfill等も含む。「Viewだけ」でもログやWorkflow定義のダウンロードができる。定義・ログに業務情報が含まれていないかを確認する。後者は権限表を踏まえた設計上の注意であり、秘密値がログから必ず読めるという意味ではない。

### 3.3 Workflowを起動する人と、データを読む実行主体を混同しない

[Workflow secrets S13](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/setting-workflow-secrets-from-the-command-line)に明記:

- **既定の実行権限はWorkflowをpushしたユーザーの権限。** Runボタンを押した人と同じとは限らない。
- project secretの **`td.apikey`** で、別ユーザーのAPIキーを使う構成にできる。そのプロジェクトの全Workflowで指定キーを利用する。
- `td.apikey`を削除すると既定キーに戻る。
- タスクごとの`_secrets`で異なるキーを割り当て、異なるTDアカウントへアクセスする例もある。
- アップロード済みsecretのダウンロードはできない。指定APIキーはターミナル入力時・Workflowログに表示されないと記載されている。ただしこれを「Editなら何を変更しても秘密が漏れない」という保証には拡張しない。

**設計上の含意:** 起動者本人のDBやAuthentication権限を狭めるだけで、既存Workflow経由のデータアクセスも同じように狭まるとは約束できない。対象Workflowのpushユーザー・project secret・タスク別キーを確認する。これは公式に用意された実行主体の切替であり、APIの認可機構を破る不具合という意味の「バイパス」ではない。

**未記載:** キーを使う各operatorとAuthentication / Sources / Destinationsの詳細な相互作用、別キー実行時の全監査主体、secretを使う任意コードの振る舞い。この資料では「AuthenticationをNoneにすれば任意のWorkflow / 外部資格情報による通信も遮断」とは断定しない。

### 3.4 システム生成Workflowとの境界

Globalの`Run` / `Edit`は**ユーザー定義Workflow**向け。Audience Studioが生成するWorkflowはプロジェクト権限側で別に管理される。自動アクセス対象はParent Segment作成者と該当`MasterSegmentConfig`権限を持つユーザーで、他ユーザーには該当プロジェクトへの明示アクセスが必要、とWorkflow記事に記載される。[S06]

これはWorkflow適用範囲の説明に限る。Parent Segment / Activation等の権限設計自体は本資料の対象外。同じ画面内の自動選択されたParent Segment基底Viewを外さないという注意もあるため、Workflowだけの変更で無関係な設定を解除しない。[S06]

## 4. Authentications — 「View」は接続を使える権限

出典: [認証権限の入口 S08](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-authentications-permissions)、[Console設定 S11](https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-in-td-console)、[API設定 S09](https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-through-the-api)。

### 4.1 UIとAPIの対応

| Console表示 | `Authentications`のoperation | できること |
|---|---|---|
| Full Control of All Authentications | `full` | すべての認証情報のview / use / create / edit / delete（Console記事の列挙） |
| View All Authentications | `use` | すべての認証情報の**viewとuse**。作成・変更・削除ではない |
| Manage Own Authentications | `owner_manage` | 自分の認証情報を新規作成でき、作成したもののview / use / edit / delete |
| Allow View for Specific Authentications | `use_limited` + `ids` | 指定した認証情報だけview / use |
| NoneにするAPI例 | `"Authentications": []` | 対象設定のAuthentication権限を空にする |

**最も重要な用語:** UIでの **ViewはAPIでは`use`**。表示だけを許す無害な閲覧権限ではなく、既存接続の利用も許可する。「パスワードそのものを表示できる」との記載ではないため、秘密値の可視性は別途確認する。[S09][S11]

**新しい接続先を勝手に作らせたくない場合:** `owner_manage`を付けず、`use_limited`で承認済みのAuthenticationだけ選ぶのがConsoleの具体例。Globalの`use`でも新規作成は許可されないが、すべてのAuthenticationを利用可能になるため、少数だけなら`use_limited`を検討する。[S09][S11]

### 4.2 正確なAPI構造

- リソース名 **`Authentications`**。複数形。
- `operation`はstringで必須。enumは`use_limited`, `use`, `full`, `owner_manage`。
- `use_limited`では**カンマ区切りstringの`ids`**が必要。AuthenticationのIDであり、Source IDやDestination IDではない。[S15][S16]

説明用の架空ID:

```json
{
  "Authentications": [
    {"operation": "use_limited", "ids": "1,2"}
  ]
}
```

Consoleの設定先は`Control Panel > Policies > 対象ポリシー > Permissions > Integrations Hubの編集`。Global Authentication / Limited Authenticationから選ぶ。[S11]

### 4.3 Console / APIに関する資料の不一致

API記事は「authentications permissionsはAPIで設定しなければならない」と書く。一方、Console専用記事はAuthenticationのグローバル・所有・指定接続の設定操作を明示する。**現在もAuthenticationは一律API専用と断定しない。** 対象アカウントのgranular permissions有効化と実UIを確認し、生成JSONは現行OpenAPIに合わせる。[S09][S11][S15]

API記事の一例だけに単数形`Authentication`が出るが、他の例・現行スキーマは`Authentications`。現行スキーマはオブジェクトの`additionalProperties: false`のため、単数形を生成しない。また見出しの`owner_managed`等と異なり、operationは`owner_manage`。[S09][S16]

## 5. Sources / Destinations — 認証情報との組合せで使う

出典: [Authentication API解説 S09](https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-through-the-api)、[Permission Policy API S10](https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api)、[Data Workbench S12](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-data-workbench-permissions)、[現行OpenAPI S15](https://docs.treasure.ai/apis/td_api_v3-public/access-control-permissions/updatepermissionbypolicyid)。

### 5.1 Sources

- Authenticationを作った後、取込対象の種類等を指定してSourceを作成する。
- `Sources`のアクセスは**アクセス可能なAuthenticationに依存**する。
- `Authentications: use` + `Sources: restricted`の例では、新Authenticationは作成できないが、認証情報一覧を見て新Sourceを作成できる。
- `Authentications: use_limited` + `Sources: restricted`では、指定Authenticationから作ったSourceだけにアクセスでき、そのSourceに対してfull permissionsを持つと説明される。
- `Authentications: []`, `Sources: []`で両方の権限を空にする例がある。[S09]

### 5.2 Destinations / Export Results to Destination

- `Destinations`は、認証情報を使ってクエリ結果やActivationのデータを外部へ出すための利用権限。利用可能な出力先はAuthentication権限に依存する。[S09]
- Data Workbenchの **Export Results to Destination** は`Full`ならAuthentication権限と合わせて結果出力が可能、`None`なら出力不可。WorkflowページにもこのUIオプションがある。[S06][S12]
- 認証情報を利用できることと、結果出力を許可することは別。DatabaseのDownloadとも別に質問する。
- **未記載:** UIのFull / Noneと、現行APIのDestinations `full` / `restricted`の厳密な1対1変換。UIでFullと書くからAPIも必ず`full`と推測しない。

### 5.3 現行スキーマと説明文の差

| リソース | 現行OpenAPIのoperation enum | 解説記事の説明 |
|---|---|---|
| `Sources` | `restricted`, `full` | 最新のPBPでは`full`が`restricted`になると記載 |
| `Destinations` | `restricted`, `full` | 最新のPBPでは`full`が`restricted`になると記載 |

両方とも配列要素の`operation`（string）が必須。**現行スキーマは`full`も許容している。** 古い解説表に`restricted`しかないことを根拠に「`full`はAPI非対応」と拒否しない。一方、`full`と`restricted`の実効差やアカウント世代別の挙動をスキーマだけで断定しない。[S09][S10][S15][S16]

この範囲の現行スキーマには、Source / Destinationごとの`ids`や個別object allowlist、`scope`フィールドはない。**個別接続の選択は`Authentications/use_limited`の`ids`で表す**というのが解説のモデル。

説明用の架空ID。許可する機能を質問してから必要なカテゴリだけ選ぶ。これは一律の推奨完成形ではない。

```json
{
  "Authentications": [
    {"operation": "use_limited", "ids": "1,2"}
  ],
  "Sources": [
    {"operation": "restricted"}
  ],
  "Destinations": [
    {"operation": "restricted"}
  ]
}
```

### 5.4 AuthenticationをNoneにしても全操作が止まるとは限らない

認証権限がActivationに及ぼす影響の専用記事は、**Parent Segment所有者の認証アクセスと操作ユーザー自身の認証アクセスの両方**が関係するとする。[S14]

認証境界として確認できた例だけを記す（Audienceの一般権限マトリクスではない）:

- 所有者に認証権限がないと、操作ユーザー側に認証権限があっても作成等が阻まれる。
- 所有者がView / Full、操作ユーザーがAuthentication Noneでも、認証フィールドを表示せずに名称・説明を変更できる例がある。
- 同じ条件で、操作ユーザーがAuthentication NoneでもActivationを削除できる例がある。
- **実行成功の例:** 所有者がAuthentication View / Full、Export Results to DestinationがFullなら、操作ユーザーのAuthenticationがFull / View / Noneのいずれでも実行成功と記載される。
- **失敗の例:** 所有者がAuthentication View、Export Results to DestinationがNoneの場合は、ユーザーが実行を開始できても403で失敗する。
- 所有者と操作ユーザーの両方がAuthentication Noneの場合、作成エラー後に右側パネルへActivationが見えるという既知UI問題が記載される。

したがって「操作ユーザーのAuthenticationをNoneにしたので、既存Activationの実行まで確実に禁止」と説明しない。必要ならAudience担当資料で所有者・対象資産・出力権限を合わせて設計する。これはその専用記事の条件付き例であり、あらゆるexport方式に一般化しない。

## 6. API / UI / Workflowの見落とし防止

### 6.1 REST APIの認可は画面だけの制限ではない

[Accessing REST APIs S17](https://docs.treasure.ai/products/control-panel/security/accessing-rest-apis)は、APIの権限がConsoleのオブジェクト・機能への権限に対応すると明記する。Master API keyは**そのユーザーのアクセス範囲内**の全操作に使える。Write-only keyは、ユーザーが書込み可能なDBへの取込用である。

- UIでボタンが隠れるだけだからAPIなら必ず通る、とは言わない。
- UIとCLIで必要権限が違う個別例（`td wf kill`）もあるので、画面の可否だけでAPI / CLI全体を判定しない。[S07]
- Workflowのローカルclientモードでn/aとされるのはWorkflowサービスへの操作権限。その中のTD接続まで無認可になるという意味ではない。後者を「制限を迂回できる方法」として案内しない。[S07][S17]
- 新規ユーザーにはMaster / Write-onlyキーが各1つ生成されると記載される。キー種別だけでなく、そのユーザーの権限設計が必要。[S17]

### 6.2 ポリシー権限APIで扱う範囲

現行の正規パス:

```text
GET   /v3/access_control/policies/:policy_id/permissions
PATCH /v3/access_control/policies/:policy_id/permissions
```

OpenAPI上のpathは`/access_control/policies/{policy_id}/permissions`。URLの`/v3`はAPIベースパス側の表記との違い。旧Permission Policy API記事内のメソッド表にある単数`/permission`は、記事見出し・具体例・現行OpenAPIの複数`/permissions`と一致しないため生成に使わない。[S04][S10][S15][S16]

- requestはカテゴリ名 → permission objectの配列。
- 各permission objectの`operation`が必須。
- 各カテゴリ自体はスキーマ上トップレベル必須指定なし。
- `Authentications/use_limited`の`ids`、`Databases/query|edit|import`の`ids`は条件付き必須として説明されている。単に`ids`プロパティ全体がrequired配列にないから省略してよい、と判定しない。
- `PATCH`の**未指定カテゴリの扱い、配列のmerge / replace、明示空配列の全カテゴリ共通仕様**は、現行スキーマだけでは分からない。HTTPメソッド名から推測しない。
- Database記事は先にGETで現在権限を取り、変更後配列をPATCHする例を示す。ただし、これだけからすべてのresourceの置換規則を断定しない。[S04]
- `PATCH /v3/access_control/users/:user_id/permissions`による直接ユーザー権限の例もあり、旧API資料ではWorkflowProject / WorkflowProjectLevelが対象。ポリシー割当だけを見て実効Workflow権限を確定しない。[S10]

**スキル設計上の安全策（推奨）:** 現状JSONの確認 → 変更案と差分 → 利用者の承認 → 別途明示許可された適用、の順にする。本資料は設定案を作るためのもの。資料を読んだだけでAPIを実行しない。秘密キーをチャット・サンプル・保存JSONへ記載しない。

## 7. 対話型スキルに渡す質問順

一度にAPI用語の一覧を聞かず、仕事に関する問いを一つずつ行う。回答が曖昧なときは権限を増やして埋めず、「未決」として承認前に戻す。

### A. 前提

1. 「対象はどの役割の人ですか。日常の担当業務を教えてください。」
2. 「このアカウントでPolicies / Database PBP / granular Authenticationは有効ですか。分からなければ管理者へ確認しましょう。」
3. 「現在すでに付いているポリシーやWorkflowへの直接権限はありますか。今回は追加ですか、整理ですか。」

### B. Database

1. 「使うDBはどれですか。全DBが本当に必要ですか。」→ 説明名・DB名・IDを区別。ID不明なら推測しない。
2. 「集計・分析するだけ、データ取込だけ、テーブル作成や更新もする、のどれですか。」→ `query` / `import` / `edit`の候補。
3. 「結果をダウンロードしますか。Workflowが結果を受け取る処理にも使いますか。」→ `download`と50件制限の説明。
4. 「自分で新DBを作りますか。」→ 必要時に`owner_manage`。全DBを管理したいと確認された場合だけ`manage`。

### C. Workflow

1. 「見るだけ、定期処理の実行・再試行・停止、処理内容の編集のどれが必要ですか。」→ Viewerは`view`、運用は`view` + `run`、編集は`view` + `edit`を候補にする。編集者のRunは別に質問する。
2. 「全プロジェクトですか。開発・本番など、対象プロジェクトだけにしますか。」
3. 「スケジュール変更も任せてよいですか。新しいプロジェクトを作りますか。」→ Runに含まれる運用操作、Global Editの広さを説明。
4. 「その処理は誰がpushしましたか。別のサービス用APIキーで動いていませんか。」→ 実行主体を確認。秘密値自体は聞かない。

### D. Authentication / Source / Destination

1. 「承認済みの接続を使うだけですか。新しい接続を作ったり接続設定を変えますか。」
2. 「既存接続は全部ですか。指定したものだけですか。」→ `use` / `use_limited`。
3. 「自分が作った接続だけ管理すればよいですか。全接続の管理が必要ですか。」→ `owner_manage` / `full`。
4. 「その接続を使って取り込み設定（Source）を作りますか。」→ `Sources`を別に検討。
5. 「結果を外へ送りますか。どの接続・出力先ですか。」→ `Destinations`とExport Results to Destinationを別に検討。
6. 「既存の自動処理やActivation経由で送る予定はありますか。」→ 実行キーや所有者権限の境界確認。Audience全般の設定は担当資料へ。

### E. 承認用の見せ方

日本語の「できること / できないこと / 対象 / 要確認」→ 対応する厳密なAPI JSON → 既存設定との差分、の順に示す。

例:

> 対象DBの集計は可能。新規DB作成と全DB管理は不可。Downloadを付けないため、画面の結果は50件までで、Workflowが結果を受け取る処理にも影響します。外部出力は別の設定です。対象ユーザーに既存の広いポリシーや別キーで動くWorkflowがないかは、まだ確認が必要です。

最後の「要確認」を隠して、設定変更だけで達成できたと報告しない。

## 8. 確認済みと未記載のまとめ

| 論点 | 判定 |
|---|---|
| PBPの全DB Fullと旧モデルの単一DB Fullの違い | 確認済み [S05] |
| Database PBPの旧モデルへのロールバック不可 | 確認済み [S02][S03] |
| DownloadなしでConsole 50件・Workflow結果利用不可 | 確認済み [S05] |
| `manage`にDownload等の全権限を含む | 確認済み [S04] |
| Workflow権限の加算、Global + Project併用 | 確認済み [S06] |
| Workflow変更反映に最大5分 | 確認済み [S06] |
| Workflow実行の既定主体がpushしたユーザー | 確認済み [S13] |
| project / taskごとのAPIキー変更 | 確認済み [S13] |
| AuthenticationのView = API `use`で接続利用を含む | 確認済み [S09][S11] |
| Sources / DestinationsがAuthenticationアクセスに依存 | 確認済み [S09] |
| Sources / Destinationsの`full`が現行API enumに存在 | 確認済み [S15][S16] |
| `restricted`と`full`の現在の厳密な実効差 | 解説とスキーマに差。アカウント上で未検証 |
| UIのExport FullとAPI値の厳密な変換 | 今回の資料には未記載 |
| Download無効で全ての外部export・任意コードを遮断できるか | 保証は未記載。そう断定しない |
| APIにすれば通常のConsole権限を無視できるか | 一般説明は権限が対応すると記載 [S17]。迂回可とは言わない |
| 全カテゴリ共通のdeny / union / 優先順位 | この調査範囲では未記載。Workflow加算例のみ明文確認 |
| 新規ポリシーの全UI初期値、移行時の自動変換詳細 | 未記載 |
| PATCHの未指定resource・配列のmerge / replace | 今回の現行スキーマには未記載 |

## 9. ソース一覧・訪問記録

以下はすべて公式サイトで**実際に取得したURL**。WebFetchを基本とし、正確なキー・表・本文リンクは公開HTMLのraw取得で補った。検索で見つけた重要な補足ページも実ページを確認した。公開ドキュメント以外のTD APIは呼んでいない。

| ID | URL | 確認内容 / 状態 |
|---|---|---|
| S01 | https://docs.treasure.ai/products/control-panel/security/policies | 機能契約、管理主体、複数ポリシー可、対象カテゴリ。取得成功 |
| S02 | https://docs.treasure.ai/products/control-panel/security/policies/about-policy-based-database-permissions | Databaseの旧新比較、管理者自身のFull付与、不可逆切替。取得成功 |
| S03 | https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-database-permissions-in-td-console | Database UI、Manage Own / Download。取得成功 |
| S04 | https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-database-permissions-using-the-api | Database API、ID・operation・更新例。取得成功 |
| S05 | https://docs.treasure.ai/products/control-panel/security/policies/policy-based-database-permissions-matrix | 操作詳細、50件・Workflow結果制限、旧新Full。取得成功 |
| S06 | https://docs.treasure.ai/products/control-panel/security/policies/workflow-permissions | Global / Project、加算、システム生成処理、5分遅延。取得成功 |
| S07 | https://docs.treasure.ai/products/control-panel/security/policies/workflow-permissions/workflow-permissions-matrix | UI / CLIの全操作行。取得成功 |
| S08 | https://docs.treasure.ai/products/control-panel/security/policies/policy-based-authentications-permissions | 見出しとConsole / API子ページへの入口。本文解説は子ページに存在。取得成功 |
| S09 | https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-through-the-api | Auth / Source / Destinationの意味、API例、世代差。取得成功 |
| S10 | https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api | 対象resource、直接ユーザーWorkflow権限、旧API表。Database / Workflow / Auth / Source / Destinationに限り確認。取得成功 |
| S11 | https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-in-td-console | Global / Limited AuthenticationのUIと利用例。取得成功 |
| S12 | https://docs.treasure.ai/products/control-panel/security/policies/policy-based-data-workbench-permissions | Export条件、Workflow None。対象カテゴリのみ確認。取得成功 |
| S13 | https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/setting-workflow-secrets-from-the-command-line | 既定実行主体、td.apikey・タスク別キー、secret制限。取得成功 |
| S14 | https://docs.treasure.ai/products/control-panel/security/policies/how-authentications-permissions-affect-activations-in-the-audience-studio | Authentication依存・Export条件・既知UI問題のみ確認。Audience一般権限は未調査。取得成功 |
| S15 | https://docs.treasure.ai/apis/td_api_v3-public/access-control-permissions/updatepermissionbypolicyid | 現行PATCH schemaの対象6resource。取得成功 |
| S16 | https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml | 現行OpenAPI原本。対象6resourceのenum / 型 / requiredを確認。取得成功 |
| S17 | https://docs.treasure.ai/products/control-panel/security/accessing-rest-apis | APIとConsoleの権限対応、キー種別・初期発行。取得成功 |
| S18 | https://docs.treasure.ai/products/control-panel/security/policies/setting-database-authentications-permissions | リンクされたLegacy DB管理の比較範囲のみ。取得成功 |
| S19 | https://docs.treasure.ai/assets/image2021-9-7_8-40-18.aaf6ef1491e794ba03d038b213993b0f80a2d806f45aac3ffe57c53af33335d5.9f549006.png | S02の旧新管理フロー図。WebFetchでは画像読解不可だったが、保存画像をReadで目視確認。取得・確認成功 |

### 本文リンクの追跡範囲

- S01から対象4系統へ。S04 → S02 → S18 / S03、S06 → S07 / S10、S08 → S11 / S09、S09 → S10 / S14を確認。
- S05とS12は対象機能の重要補足として公式検索で追加発見。S05 → S03、S12 → S07を確認。
- S13 / S17はWorkflow実行主体とAPI認可の誤解を避けるための公式補足。S15 / S16は現行APIとの照合用。
- S11の`creating-policies`、S01の一般作成・割当・削除・構造計画・Studio向けexport、S14のAudience設定、S10の列権限へのリンクは、分担境界のため**意図的に未訪問**。取得不能ではない。
- S13の外部`http://docs.digdag.io/`はPostgreSQL設定の一般参照であり、今回のPBP機能調査の対象外として未訪問。S17の`/apis/endpoints/endpoints`も一般base URL対応資料のため未訪問。
- UIスクリーンショットを除くスコープ内の実質的な本文リンクは上記で追跡。スクリーンショットの選択状態を既定値の証拠にはしていない。

**アクセス不能リンク:** なし。Authenticationの入口S08は短い目次ページであり、本文がないことをアクセス失敗と扱っていない。S19もWebFetchの画像解釈限界をReadで補完済み。

[S01]: https://docs.treasure.ai/products/control-panel/security/policies
[S02]: https://docs.treasure.ai/products/control-panel/security/policies/about-policy-based-database-permissions
[S03]: https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-database-permissions-in-td-console
[S04]: https://docs.treasure.ai/products/control-panel/security/policies/setting-policy-based-database-permissions-using-the-api
[S05]: https://docs.treasure.ai/products/control-panel/security/policies/policy-based-database-permissions-matrix
[S06]: https://docs.treasure.ai/products/control-panel/security/policies/workflow-permissions
[S07]: https://docs.treasure.ai/products/control-panel/security/policies/workflow-permissions/workflow-permissions-matrix
[S08]: https://docs.treasure.ai/products/control-panel/security/policies/policy-based-authentications-permissions
[S09]: https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-through-the-api
[S10]: https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api
[S11]: https://docs.treasure.ai/products/control-panel/security/policies/setting-authentications-permissions-in-td-console
[S12]: https://docs.treasure.ai/products/control-panel/security/policies/policy-based-data-workbench-permissions
[S13]: https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/setting-workflow-secrets-from-the-command-line
[S14]: https://docs.treasure.ai/products/control-panel/security/policies/how-authentications-permissions-affect-activations-in-the-audience-studio
[S15]: https://docs.treasure.ai/apis/td_api_v3-public/access-control-permissions/updatepermissionbypolicyid
[S16]: https://docs.treasure.ai/_bundle/apis/td_api_v3-public.yaml
[S17]: https://docs.treasure.ai/products/control-panel/security/accessing-rest-apis
[S18]: https://docs.treasure.ai/products/control-panel/security/policies/setting-database-authentications-permissions
[S19]: https://docs.treasure.ai/assets/image2021-9-7_8-40-18.aaf6ef1491e794ba03d038b213993b0f80a2d806f45aac3ffe57c53af33335d5.9f549006.png
