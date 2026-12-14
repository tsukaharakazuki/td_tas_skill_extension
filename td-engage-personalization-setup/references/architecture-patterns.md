# PS・MasterTable・アトリビュート・Workspaceの構成比較

## 全案に共通する推奨

- **MasterTableの業務カラムは、一意で安定したIDとPSフィルター用カラムだけにする。** TDシステム列は別扱い。
- **メールアドレス・同意・その他の顧客情報は、別のアトリビュート用テーブルからPSのAttributesへ登録する。** 行動履歴はBehaviorとして別登録する。
- この役割分担は説明と保守を簡潔にする設計推奨で、製品の列制約ではない。ブランド別メールの違いだけでMasterTable分割を勧めない。
- 図の実線は設計関係、点線は可否確認が必要な候補。PSとWorkspaceの個数制約を保証する図ではない。

## A. 共通MasterTable・共通PS

```mermaid
flowchart LR
  M[共通MasterTable／一意ID・分類列] --> P[共通PS]
  AT[別属性テーブル／メール・同意・会員属性] -->|Attributes登録| P
  P -.共有可否確認.-> WA[Engage Workspace A]
  P -.共有可否確認.-> WB[Engage Workspace B]
  P --> R[RT・Personalization]
```

- **向く条件**：同じ顧客粒度・IDを共有し、共通PSに登録するアトリビュートの範囲が要件に合う。
- **良い点**：MasterTableとPSの重複を抑え、詳細情報はアトリビュートで管理できる。
- **確認ゲート**：同じPSの複数Workspace共有、ブランド別アトリビュートの利用列・最終宛先map、権限・同意・解除。
- メール列を共通PSに複数登録すればWorkspaceごとに必ず選べるとは断定しない。

## B. 共通MasterTable・フィルター別PS

```mermaid
flowchart LR
  M[共通MasterTable／一意ID・brand] -->|Aの条件| PA[PS A]
  M -->|Bの条件| PB[PS B]
  AA[A属性テーブル／メール・同意など] -->|Attributes登録| PA
  AB[B属性テーブル／メール・同意など] -->|Attributes登録| PB
```

- **公式仕様**：共通MasterTableをmarket／brand条件で複数PSへ分ける構成が記載される（S2、S3）。Attribute Filtersはtext形式の値に対応。
- **設計推奨**：共通の粒度・一意IDを維持しながら、顧客集合と登録アトリビュートをブランド別に整理したい場合の第一候補。
- MasterTableには一意IDとbrand等だけを持たせる。Aの登録メール・同意はAのアトリビュート用テーブルからPS Aへ、BはPS Bへ結び付ける。
- 別の物理属性テーブルが必須とは限らない。共通の属性元データを使う場合も、キー・サービス範囲・列・表示名を明示し、PSへ別サービスの行が混ざらないように準備する。
- **確認ゲート**：分類条件の重複・NULL、アトリビュート結合の1対多・欠損、行動の混入、権限、RTへの適用。MasterTableのfilterが別表も自動的に絞るとは言わない。

## C. 共通ID基盤・サービス別MasterTable

```mermaid
flowchart LR
  I[共通ID基盤／許可済みのID対応] --> MA[MasterTable A／一意ID・必要な分類列]
  I --> MB[MasterTable B／一意ID・必要な分類列]
  MA --> PA[PS A]
  MB --> PB[PS B]
  AA[A属性テーブル／Aメール・A同意] --> PA
  AB[B属性テーブル／Bメール・B同意] --> PB
```

- **向く条件**：サービスごとにMasterTableの1行の粒度・一意ID・更新責任を分ける必要がある。
- **分割理由**は顧客母集団・キー・管理責任とする。違うメールを置くためだけに、メール入りのMasterTableを別々に作る案を推奨しない。
- MasterTable A／Bも最小列とし、サービス別メール・同意・会員情報はアトリビュートとして登録する。
- 共通人物IDとの対応情報も、選択した一意IDやfilter列でない限り、別のID対応／属性用テーブルへ置く。
- **負担**：MasterTable・アトリビュート・PSの更新と整合性管理が増える。統合利用の根拠・許可も必要。

## D. 独立したMasterTable・独立PS

```mermaid
flowchart LR
  MA[MasterTable A／一意ID・分類列] --> PA[PS A]
  AA[A属性テーブル] --> PA
  MB[MasterTable B／一意ID・分類列] --> PB[PS B]
  AB[B属性テーブル] --> PB
```

- **向く条件**：会員体系・管理責任が独立し、全社で統合利用する根拠や必要性がない。
- この案もMasterTableは一意ID＋filter列、メールなどはアトリビュートとする。
- 独立した表でも権限・同意・解除・頻度管理は必要。独立PSというだけで完全隔離を保証しない。

## 判断表

| 判断軸 | A 共通PS | B フィルター別PS | C サービス別MasterTable | D 会員体系独立 |
|---|---|---|---|---|
| MasterTable | 共通の一意ID・分類列 | 共通の一意ID・分類列 | サービス単位の一意ID・分類列 | 独立した一意ID・分類列 |
| メール・同意 | 共通PSのアトリビュート | 各PSのブランド別アトリビュート | 各PSのサービス別アトリビュート | 独立PSのアトリビュート |
| 向く理由 | 共通の顧客粒度・運用 | 母集団と利用属性を分けたい | 粒度・キー・更新責任が異なる | 統合利用しない |
| 宛先の確認 | 利用列と方式別map | ブランド属性から実mapへ | サービス属性から実mapへ | 独立属性から実mapへ |
| 権限・解除 | 個別設計 | 個別設計 | 個別設計 | 個別設計 |
| RT | 共通RTを検討 | PSごとRTを検討 | PSごとRTを検討 | 独立RTを検討 |

## 例：共通の一意IDで管理でき、A／Bの登録メールが異なる

**最初に比較する案**：B。MasterTableは共通の一意IDとbrand等だけ、A／Bのメール・同意・会員情報はそれぞれのアトリビュートとしてPSに登録する。**比較案**：A。共通PSの登録属性と実宛先の選択が要件を満たし、Workspace共有などの可否も確認できる場合に検討する。

一方、AとBで対象会員の粒度やID基準自体を分ける必要があるならC、統合しないならDを比較する。メールの置き場所だけを理由にMasterTableの分割を決めない。

## RT・タグへつなぐ際の注意

- batchアトリビュートのPS登録と、RTへの取込・RT属性設定は別。必要なものだけをRTへ渡す。
- PSが増えるとrefresh・RT・stitching・イベント経路・受入試験も増え得るが、「PS数＝SDK数」ではない。
- S17のevent table→単一PS routingは当該ガイドの経路の説明。現行RT 2.0へ無条件適用しない。
- 1サイトの複数PS／reactorは、二重SDKロードで解決せず、識別・分配・同意・重複・DB保存・コストを技術確認する。

[出典と留保](sources.md) ／ [MasterTableとアトリビュートの詳細](master-and-identity.md)
