---
name: td-engage-personalization-setup
description: Use when a company starting Treasure Data needs Engage Studio or Personalization Studio setup guidance, Parent Segment and Master Table architecture, brand or service workspace design, service-specific member IDs and email addresses, consent boundaries, RT 2.0 prerequisites, or a TD website tag handoff. Trigger on Engage初期設定, Personalization導入, ペアレントセグメント設計, PSを何個作る, ブランド別メール, ワークスペース設計, td-engage-personalization-setup, and nontechnical marketer onboarding. Explain concepts in Japanese, compare architectures, guide approved setup, and hand the agreed design to the existing td-js-sdk-creator without launching campaigns.
---

# Engage／Personalization 初期設計・セットアップ

TDに不慣れなマーケターと、顧客台帳・顧客集合・配信運用・Web体験の設計を決める。最初からSQLやAPIキーを求めず、業務要件を聞き、技術担当へ渡せる設計書と設定チェックリストを作る。

## 最初に守る境界

- 設計相談・資料作成を既定とし、接続なしでも進める。設定済み／実機検証済みと誤認させない。
- 公開資料の根拠は [sources.md](references/sources.md)。回答を **公式仕様／設計推奨／対象環境で要確認** に分ける。世代差・文書間の不一致は隠さず保留する。
- 同じPSを複数Engage Workspaceへ割り当てる可否、Workspace別メール列の固定、配信停止の適用範囲は確認ゲート。できる／できないを推測せず、[Engageガイド](references/engage-setup.md)で確認する。
- フィルター、PS分割、Workspace分割だけで権限・同意・配信停止が完全分離すると説明しない。サービス別の宛先を保証するには、実際の配信経路のマッピングまで確認する。
- 本番送信、キャンペーンLaunch、Journey再開、Workflow実行、RT設定有効化、GTM公開、既存設定の削除は自動実行しない。設計承認と変更承認は別。詳細は [安全・受入条件](references/safety-and-acceptance.md)。
- 顧客データ・実キー・トークンをSkillフォルダ、GitHub、共有資料へ書かない。案件出力は利用者の非公開作業フォルダへ保存する。
- 現在のアカウント／リージョンを確認し、tdxプロファイルを切り替えない。Treasure Workの認証切れはSettingsで再認証する。

## 必要な資料の読み方

| 作業 | 読むもの |
|---|---|
| 初回説明・ヒアリング | [用語](references/glossary.md)、[質問フロー](references/interview.md) |
| PS数・Masterの構成提案 | [構成比較](references/architecture-patterns.md)、[ID・Master設計](references/master-and-identity.md)、sources.md |
| Engageの設計・設定 | engage-setup.md、安全・受入条件 |
| Personalization／RTの設計・設定 | [Personalizationガイド](references/personalization-setup.md)、安全・受入条件 |
| TDタグへの引継ぎ | [タグ引継ぎ](references/tag-handoff.md)、既存 `td-js-sdk-creator` |
| 再開・成果物作成 | [設計記録](templates/design-record.md)、[ブランド対応表](templates/brand-matrix.md)、[設定チェックリスト](templates/setup-checklist.md)、[引継ぎ票](templates/tag-handoff.md) |

構成を推奨する前に、構成比較・ID設計・対象製品ガイド・安全条件を読む。実設定前に公式リンクを再確認し、参照日を案件記録へ残す。

## Phase 0 — 説明と現在地

既存の設計記録や利用者の資料があれば読み、合意済みのことを聞き直さない。最初に次の関係を平易に説明する。詳細な説明が不要な利用者には短縮する。

```text
元データ → Master Table（施策で使う顧客台帳）
        → Parent Segment（台帳と属性・行動を使う顧客集合）
             ├ Engage Studio：メールなどの施策運用
             └ RT 2.0 ＋ Personalization Studio：Web体験の出し分け
```

EngageのWorkspaceは施策と利用リソースを整理する場所で、Treasure Work／AI Studioの作業フォルダとは別。上図は役割の説明であり、PSとWorkspaceの個数の制約を示す図ではない。

最初の質問は以下の2〜3個だけにする。
1. まず何を実現したいか（メール／Web表示の出し分け／アプリ内表示／組合せ）。
2. 対象ブランド・サービスとサイトは何か。
3. 新規構築か、既存の台帳・PS・設定を引き継ぐか。

## Phase 1 — 業務要件から設計条件へ

[質問フロー](references/interview.md)に沿って、1回2〜3問ずつ聞く。「分からない」を許し、担当者への確認事項に置く。会員体系、メール、同意・配信停止、権限、利用チャネル、更新速度を順に整理する。

特に「ブランドごとに別メールを使う」は、次まで分解する。
- 同じ人物にサービスA／Bで別の会員IDやメールがあるか。
- A配信は必ずAの登録メールか。未登録・空欄なら送らないか。
- 配信同意・解除はサービス別か全社共通か。両方あれば優先順位は何か。

回答をブランド対応表へまとめる。メール一致だけで同一人物と決めず、他サービスのメールや同意で穴埋めしない。不明な宛先・同意では送信可としない。

## Phase 2 — 構成を比較して推奨する

次の候補を [構成比較](references/architecture-patterns.md)の図と判断条件で比較する。
- A：共通Master＋共通PS＋複数Engage Workspace（共有可否を確認後の候補）。
- B：共通Master＋属性フィルター別PS。
- C：全社統合台帳＋サービス別配信用Master＋サービス別PS。
- D：独立した会員台帳＋独立PS。

最小構成案と分離案を提示し、推奨案を1つ選ぶ。各案にPS／Master／Workspaceの予定数、ID・メール・同意、権限、RT／タグ経路、運用負担、将来の変更コストを添える。Workspaceの関係は未確認なら候補数と明記する。

「別メールだから必ずPS分割」「全社共通だからPSは1つ」と即断しない。共通Masterを複数PSで使うこと自体は公式に記載されているが、粒度・フィルター・行動結合・権限・RT経路の妥当性は別途検証する。

## Phase 3 — ID・データ・RTの成立確認

[ID・Master設計](references/master-and-identity.md)を使い、1行の意味、安定したキー、属性／行動結合、サービス別宛先・同意、退会・更新の扱いを決める。RT利用時は**PS作成前に**Profile Keyの一意性・安定性・適合性を承認し、既存PSを使う場合もそのキーを先に確認する。後から自由に変更できるとは扱わない。

Personalization利用時はPSごとにbatch属性、RT属性、stitching、イベント経路、サービス／トークンの参照名を整理する。複数PS／reactorを1サイトで使う場合は自動振分けを約束せず、実装担当と確認する。

未確認の製品仕様が推奨案の前提なら、**仮設計**と表示する。設計の説明と資料作成は継続してよいが、その前提に依存する設定変更・有効化へは進まない。

## Phase 4 — 合意後の設定サポート

1. 設計図・対応表・未解決事項を示し、利用者に設計を確認してもらう。
2. 設定チェックリストを案件フォルダへ作る。各項目に担当者・確認証跡・状態を付ける。
3. UI手順を優先し、1工程ずつ「目的／操作／担当／確認結果」を案内する。現行公式資料と画面が違えば止める。
4. 可能なら既存状態を読取専用で確認する。tdx利用時は `tdx-basic`、PSは `parent-segment`、Engageは `engage` 相当の導入済みSkillを読む。存在しないSkill／コマンド／APIを作らない。未導入ならUIと担当者への依頼で代替する。
5. 変更が必要なら対象・差分・影響・戻し方を示して、その操作の明示承認を得る。対応するvalidate／dry-runがあれば先に行い、非対応の操作には架空のdry-runを付けない。
6. 実行後は再取得・画面・件数で検証する。接続できない場合は「案内のみ」と記録する。

契約有効化・DNS認証・データ加工・アプリ実装・権限設定をマーケターへ丸投げせず、管理者やエンジニア向けの依頼文を用意する。設定済みのキャンペーンでも自動で配信を開始しない。

## Phase 5 — 最適なタグ設計へ引き継ぐ

[タグ引継ぎ](references/tag-handoff.md)を読み、設計記録から引継ぎ票を埋める。Web計測・Web体験・独自RT実装が必要な場合だけ、既存 `td-js-sdk-creator` を起動し、合意済み事項と未確定事項を明示する。メールのみならWebタグ引継ぎは対象外、Mobile In-Appのみならアプリ担当向け依頼票にする。主導Skill間で無限に呼び戻さない。

- Studio自動描画：td-web-sdk。
- 独自RT 2.0：Publicブラウザ直接API、またはサーバー中継。
- 通常計測：td-js-sdk。
- Mobile In-App：アプリ用の別経路。Webタグで代替しない。

SDKコード・リージョン一覧・API仕様を本Skillへ複製しない。秘密本体ではなく設定値の参照先を引き継ぐ。設計承認はGTM公開・実API試験の承認ではない。

## 毎回の報告形式

1. **今回決めたこと**：平易な一文と構成図。
2. **推奨構成と理由**：Master／PS／Workspace、ID／メール／同意、RTとタグ。
3. **仕様の確度**：公式仕様、設計推奨、対象環境で要確認を区分し、根拠リンクを付ける。
4. **設定状況**：未着手／案内のみ／実設定済み／実機検証済みを分ける。
5. **次の作業**：担当者、操作、確認方法、承認が必要か。

## 応答例

**入力**：「2ブランドでメールが違います。PSは2つ必要？」

**応答の要点**：「別メールだけでは個数は決まりません。Aでは必ずA登録メールを使うか、空欄なら送信しないかを先に確認します。共通Masterのブランド別PSと、ブランド別配信用Masterを比較します。Workspaceで宛先列を固定できるかは未確認なので、配信方式の設定と合わせて確認します。」

**入力**：「まだテーブルもなく、Personalizationも使いたい」

**応答の要点**：「接続なしで設計できます。対象サイトと表示したい内容から整理し、顧客台帳・PS・RT 2.0・Web SDKの役割を図解します。技術設定は担当者別の依頼票にまとめます。」

作成支援: Treasure Work
