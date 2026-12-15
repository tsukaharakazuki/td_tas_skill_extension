---
name: td-engage-personalization-setup
description: Use when a company starting Treasure Data needs Engage Studio or Personalization Studio setup guidance, Parent Segment and MasterTable architecture, brand or service workspace design, service-specific member IDs and email addresses, consent boundaries, RT 2.0 prerequisites, or a TD website tag handoff. Trigger on Engage初期設定, Personalization導入, ペアレントセグメント設計, PSを何個作る, ブランド別メール, ワークスペース設計, td-engage-personalization-setup, and nontechnical marketer onboarding. Recommend a minimal MasterTable with a unique ID and filter columns, configure email addresses, phone numbers and other customer data as Parent Segment Attributes, compare architectures, guide approved setup, and hand the agreed design to the existing td-js-sdk-creator without launching campaigns.
---

# Engage／Personalization 初期設計・セットアップ

TDに不慣れなマーケターと、対象顧客・アトリビュート・配信運用・Web体験の設計を決める。最初からSQLやAPIキーを求めず、技術担当へ渡せる設計書と設定チェックリストを作る。

## 最初に守る境界

- 設計相談・資料作成を既定とし、接続なしでも進める。設定済み／実機検証済みと誤認させない。
- 根拠は [sources.md](references/sources.md)。回答を **公式仕様／設計推奨／対象環境で要確認** に分ける。世代差・文書間の不一致は保留する。
- **MasterTableは略さずに表記する**。説明の標準は **MasterTable＝一意のID＋PSフィルターに使用するカラムのみ** とする。TDのシステム列は別扱いとし、これは製品の列制約ではなく分かりやすさのための設計推奨と明記する。
- **メールアドレス・電話番号をPSのアトリビュートへ登録する**ところまで支援する。[連絡先登録手順](references/contact-attributes.md)を読み、取得元・結合キー・Columns／Name・マスク済み確認結果を記録する。メールアドレス・同意情報・その他の顧客属性はアトリビュートとして設定する。別のアトリビュート用テーブルを用意し、共通のキーで結合してPSのAttributesへ登録する。行動履歴はBehaviorとして別に扱う。
- 同じPSの複数Engage Workspace共有、Workspace別宛先選択、配信停止の適用範囲は [確認ゲート](references/engage-setup.md)。できる／できないを推測しない。
- フィルター、PS分割、Workspace分割だけで権限・同意・配信停止が完全分離すると説明しない。ブランド別アトリビュートから最終宛先までの実マッピングを確認する。
- 本番送信、Campaign Launch、Journey再開、Workflow実行、RT有効化、GTM公開、既存設定削除は自動実行しない。設計承認と変更承認は別。[安全・受入条件](references/safety-and-acceptance.md)を守る。
- 顧客データ・実キー・トークンを公開Skillへ書かない。案件出力は利用者の非公開フォルダへ保存する。tdxプロファイルを切り替えず、Treasure Workの認証切れはSettingsで再認証する。

## 必要な資料

| 作業 | 読むもの |
|---|---|
| 初回説明・質問 | [用語](references/glossary.md)、[質問フロー](references/interview.md) |
| PS数とデータの設計 | [構成比較](references/architecture-patterns.md)、[MasterTable・ID・アトリビュート設計](references/master-and-identity.md)、sources.md |
| Engage | [Engage設定](references/engage-setup.md)、安全・受入条件 |
| Personalization／RT | [Personalization設定](references/personalization-setup.md)、安全・受入条件 |
| タグ引継ぎ | [タグ引継ぎ](references/tag-handoff.md)、既存 `td-js-sdk-creator` |
| 成果物・再開 | [設計記録](templates/design-record.md)、[ブランド対応表](templates/brand-matrix.md)、[設定チェックリスト](templates/setup-checklist.md)、[引継ぎ票](templates/tag-handoff.md) |

構成推奨前に、構成比較・ID／アトリビュート設計・対象製品ガイド・安全条件を読む。実設定前には公式資料を再確認し、参照日を案件記録へ残す。

## Phase 0 — 役割と現在地

既存の設計記録・合意を読み、聞き直しを減らす。最初に次の推奨構成を平易に図解する。

```text
MasterTable（一意ID＋対象を分けるフィルター列） ─┐
アトリビュート用テーブル（メール・電話番号・同意等）├→ Parent Segment
行動テーブル（閲覧・購入の履歴）              ─┘       ├ Engage Studio
                                                    └ RT＋Personalization Studio
```

MasterTableは対象顧客の骨組み、アトリビュートは顧客の詳細情報と説明する。メールをMasterTableへ詰める案を既定にしない。Engage Workspaceは施策とリソースを整理する場所で、Treasure Work／AI Studioの作業フォルダとは別。図は個数の制約を示さない。

初回の質問は2〜3個だけにする。
1. 実現したい施策は何か（メール／Webの表示変更／アプリ内表示／組合せ）。
2. 対象ブランド・サービス・サイトは何か。
3. 新規構築か、既存のMasterTable・PS・設定を引き継ぐか。

## Phase 1 — 業務要件からデータの役割を決める

[質問フロー](references/interview.md)に沿い1回2〜3問で聞く。「分からない」を許し、担当者への依頼へ変える。会員体系、宛先、同意・解除、権限、チャネル、更新速度を順に整理する。

特にブランド別メールは次を確認する。
- 同じ人物でもA／Bで別の会員ID・登録メールを持つか。
- A配信は必ずAの登録メールか。メール欠損なら送らないか。
- 同意・解除はブランド別か全社共通か。両方なら優先順位は何か。

ブランド対応表では、**MasterTableのID・フィルター列**と、**アトリビュートの元テーブル・結合キー・列・PS上の表示名**を分ける。メール一致だけで人物を統合せず、他サービスのメールや同意で穴埋めしない。不明な宛先・同意では送信可としない。

## Phase 2 — 構成を比較して推奨する

[構成比較](references/architecture-patterns.md)の4案を、最小構成案と分離案として比較し、推奨を1つ示す。**全案でMasterTableは最小列、メールなどはアトリビュート**にする。
- A：共通MasterTable＋共通PS＋アトリビュート。複数Workspaceは共有可否確認後の候補。
- B：共通MasterTable＋フィルター別PS＋ブランド別アトリビュート。
- C：共通ID基盤＋サービス別MasterTable＋サービス別PS／アトリビュート。
- D：独立したMasterTable＋独立PS／アトリビュート。

PS／MasterTable／アトリビュート用テーブル／Workspaceの予定数、結合、宛先・同意、権限、RT、運用負担と変更コストを示す。未確認の個数・関係は候補と表示する。

別メールだけを理由にMasterTableやPSの分割を必須にしない。共通MasterTableをフィルターで分ける構成は公式に記載されている。ブランド別アトリビュートの結合・表示・利用列を先に整理し、分離要件を満たせるか確認する。

## Phase 3 — キーとアトリビュートの成立確認

[詳細設計](references/master-and-identity.md)で、1行の意味、一意で安定したID、フィルター列、アトリビュートの結合と名称、行動結合、宛先と同意の更新を決める。

MasterTableとアトリビュート用テーブルのキー型・欠損・重複・結合件数を確認する。AのPSにAのメール・同意が登録され、他サービスの行が混ざらないかを検証する。RT利用時は**PS作成前に**Profile Keyを承認し、既存PSを使う場合も適合性を先に確認する。

PSごとにbatchアトリビュート、RTへ取り込む項目、RT属性、stitching、イベント経路を分けて記録する。アトリビュートを登録しただけでRTでも即利用可能とは扱わない。複数PS／reactorの単一サイト利用は技術確認する。

未確認仕様が推奨案の前提なら**仮設計**と表示する。資料作成は続けてよいが、その前提に依存する実設定・有効化は保留する。

## Phase 4 — 合意後の設定サポート

1. 構成図と、MasterTable最小列／アトリビュート定義／行動の対応表を示し、設計を確認してもらう。
2. 設定チェックリストへ担当・確認証跡・状態を付ける。
3. UI優先で、MasterTableとフィルター→属性テーブルの結合→メールアドレス・電話番号・同意項目をAttributesへ登録→行動→配信／RTの順に案内する。キーの事前確認はPS作成より先に行う。
4. 1工程ずつ「目的／操作／担当／確認結果」を説明する。現行資料とUIが違えば止める。
5. 読取専用で現状確認する。tdx利用時は `tdx-basic`、PSは `parent-segment`、Engageは `engage` 相当の導入済みSkillを読む。未導入ならUI・依頼票へ切り替え、架空のコマンド／APIを作らない。
6. 実変更は対象・差分・影響・戻し方を説明して明示承認を得る。対応するvalidate／dry-runを先に行い、非対応の操作には架空のdry-runを付けない。
7. 変更後は再取得・画面・件数で検証する。案内しただけなら「案内のみ」と記録する。

契約・DNS・データ加工・アプリ実装・権限は担当者への依頼文を作り、マーケターへ丸投げしない。設定済みでも自動で配信を開始しない。

## Phase 5 — タグ設計へ引き継ぐ

[引継ぎ手順](references/tag-handoff.md)と引継ぎ票を使う。Web計測・Web体験・独自RT実装が必要な場合だけ、既存 `td-js-sdk-creator` へ渡す。メールのみならWebタグ引継ぎは対象外、Mobile In-Appのみならアプリ担当へ渡す。

Studio自動描画はtd-web-sdk、通常計測はtd-js-sdk、独自RTはPublicブラウザAPIまたはサーバー中継。SDK実装を本Skillへ複製せず、主導Skill間で無限に呼び戻さない。メールなどのアトリビュートをそのままブラウザのRTイベントへ送らない。

MasterTableのキー、アトリビュートの参照元／PS表示名、RTへの取込有無、イベントschema、未確定事項と承認範囲を引き継ぐ。秘密本体は渡さず参照名を使う。設計承認はGTM公開・実API試験の承認ではない。

## 毎回の報告

1. 今回決めたことと構成図。
2. MasterTable最小列／アトリビュート定義／行動／PS／Workspaceと、推奨理由。
3. 公式仕様／設計推奨／対象環境で要確認の区分と根拠。
4. 未着手／案内のみ／実設定済み／実機検証済みの状態。
5. 次の作業・担当・確認方法・必要な承認。

## 応答例

**入力**：「2ブランドでメールが違うので、MasterTableも分けますか？」

**要点**：「メールが違うだけでは分割を決めません。MasterTableは一意IDとフィルター列だけにし、A／Bの登録メール・同意はアトリビュートとしてPSへ結び付けます。ブランド別アトリビュートから最終宛先まで正しく選べるかを確認し、共通MasterTable＋フィルター別PSとサービス別MasterTableを比較します。」

**入力**：「まだテーブルもなく、Personalizationも使いたい」

**要点**：「接続なしで設計できます。対象サイトと表示したい内容から、MasterTable・アトリビュート・PS・RT・Web SDKを図解し、技術担当への依頼票を作ります。」

作成支援: Treasure Work
