# td-engage-personalization-setup

**Treasure Dataをこれから構築し、Engage Studio／Personalization Studioを利用する企業向けの設計・設定支援Skillです。** エンジニアではないマーケターが、TDの用語を知らなくても業務要件から相談できます。

## 何を支援するか

- **MasterTableは一意のIDとPSフィルター用カラムだけ**にし、対象顧客の基準を決める設計。
- **メールアドレス・電話番号・同意・会員属性などは、別の属性テーブルをPSのアトリビュートとして登録**する構成と、[具体的な登録手順](references/contact-attributes.md)。
- PSを1つにするか複数にするか、共通MasterTableをフィルターで分けるか、サービス別MasterTableにするかの比較。
- Engage WorkspaceとPSの割当、配信方式ごとの最終宛先・配信停止の確認。
- Personalization Studioで必要なbatch PS、RT 2.0、Web SDKの関係。
- 担当者別の設定・検証チェックリストと、既存 `td-js-sdk-creator` への引継ぎ。

**設定を自動で公開・配信するSkillではありません。** 接続なしで設計でき、実変更は操作ごとの承認後だけ。本番送信・Launch・Journey再開・Workflow実行・GTM公開は導入だけでは行いません。

## 導入：この文章を対応AIへ渡す

```text
次のリポジトリから、Engage／Personalization初期設計のSkillセットを導入してください。
https://github.com/tsukaharakazuki/td_tas_skill_extension

対象は td-engage-personalization-setup と既存の td-js-sdk-creator です。
両フォルダのSKILL.mdだけでなく、references／templates／各サブフォルダ／scriptsも含めて配置してください。
既存Skillがあれば差分を確認し、勝手に上書きしないでください。
ダウンロードしたスクリプトを無条件に実行せず、内容を確認してください。
導入後は設定変更や配信を始めず、最初に実現したい施策とブランド・サービスを聞いてください。
```

PR確認中は `main` のURLを対象ブランチまたはcommit SHAへ置き換える。導入先・実行環境がリポジトリを読めない場合は、2フォルダ全体を管理者に取得してもらい、Skill対応環境の指定フォルダへ配置する。

### フォルダ単位の導入

- 本Skill：`.claude/skills/td-engage-personalization-setup/`
- タグ実装用：`.claude/skills/td-js-sdk-creator/`

Treasure WorkではSkill導入機能を利用する。相談と引継ぎ票作成だけなら本Skill単体でも使えるが、タグ生成には既存SDK Skillが必要。SDK Skillを複製・フォークしない。

### プラグインのSkillセット

ルートの `.claude-plugin/marketplace.json` に登録した **td-engage-personalization-setup** プラグインは、本Skillと既存 `td-js-sdk-creator` の2フォルダを同梱指定する。対応するmarketplace導入機能でこのエントリを選ぶ。

[marketplace-entry.json](marketplace-entry.json) は同じ登録内容の断片。既存marketplace全体を置換せず、`plugins` 配列へ追加する。SDKプラグインをすでに導入済みなら、重複登録・更新方針を管理者と確認する。

## 最初の依頼例

```text
Treasure Dataを新規構築します。2ブランドで会員IDとメールが別です。
Engageでメール、PersonalizationでWebの表示変更をしたいです。
何を共通化し、PSやWorkspaceをどう分けるか、図で説明しながら相談してください。
```

```text
共通MasterTableからブランド別PSを作りたいです。
他ブランドの行動やメールが混ざらないか、同意と権限も含めて確認項目をまとめてください。
```

```text
設計が決まったので、担当者別チェックリストとTDタグ設計の引継ぎ票を作ってください。
設定変更やGTM公開はまだしないでください。
```

## 出力するもの

[設計記録](templates/design-record.md)、[ブランド対応表](templates/brand-matrix.md)、[設定チェックリスト](templates/setup-checklist.md)、[タグ引継ぎ票](templates/tag-handoff.md)。実行時の出力は顧客の非公開作業フォルダへ保存し、公開Skillフォルダへ混ぜない。

## 推奨するデータの分担

```text
MasterTable：一意のID＋PSフィルター用カラム
別の属性テーブル：メール・同意・会員ID等 → PSのAttributesへ登録
行動テーブル：閲覧・購入の履歴 → PSのBehaviorsへ登録
PSのブランド別メールアトリビュート → 配信方式別の宛先map
```

MasterTableは略さずに表記します。最小列への分担は設計推奨で、製品上の列制約ではありません。TDのシステム時刻列は業務属性に数えません。結合キー・型・粒度・重複・未結合を確認し、アトリビュートを登録しただけで最終宛先やRTへの取込も完成したとは扱いません。

## 設計上の重要な注意

1. **共通MasterTableからフィルター別に複数PSを作る構成は公式に記載されています。** 物理MasterTableを必ず分割する必要はありません。
2. **同じPSの複数Engage Workspace共有、Workspace別メール列の固定は、今回の公開資料だけでは確定できません。** できないという意味ではなく、対象環境で確認する設計ゲートです。
3. PSやWorkspaceを分けるだけで、正しい宛先・権限・同意・配信停止が自動的に完成するわけではありません。
4. 解除・自動抑止は個別ガイドとリリースノートに説明差があり、現行環境の確認が必要です。
5. RTの制約にはLegacy表記を含む資料があります。現在のRT 2.0／SDK／APIへ無条件に一般化しません。

詳細は [出典と未確認事項](references/sources.md)、[検証範囲](VALIDATION.md)。

## 利用環境

説明・設計はファイル閲覧と対話ができれば利用できる。質問UIがなければ通常の対話で質問する。Mermaidを表示できなければテキスト図へ置き換える。

実設定の支援には、利用者が許可したTDアクセス、対応ツール、管理者／技術担当が必要。未導入ツールや見えない権限は推測せず、UI案内・依頼票へ切り替える。tdxを使う場合はtdx-basic、parent-segment、engage等の導入済みSkillを参照する。接続セットアップやCLI導入をこのSkillが勝手に行うことはない。

## オフライン検証

Node.js 18以降、追加パッケージ不要、ネットワーク／TDアクセスなし。

```bash
node <skill-folder>/scripts/validate-package.cjs
node --test <skill-folder>/scripts/validate-package.test.cjs
```

構造、ローカルリンク、manifest、危険な実値パターン、シナリオ定義と重要ガードの存在を検査する。**対話モデルの全挙動や製品仕様を自動検証するものではありません。** [tests/scenarios.json](tests/scenarios.json) は模擬対話・レビュー用の期待条件です。

作成支援: Treasure Work
