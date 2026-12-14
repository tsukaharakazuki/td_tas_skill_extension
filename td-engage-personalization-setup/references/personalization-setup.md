# Personalization Studio・RTの設計と設定支援

## 1. 必要な部品を説明する

```mermaid
flowchart LR
  M[MasterTable: 安定IDとPSフィルター用分類列] --> P[Parent Segment]
  T[別属性テーブル: メール・同意・会員ID・人物対応など] --> D[サービス範囲を限定したAttributes定義]
  D --> P
  H[行動履歴テーブル] --> B[Behaviors定義]
  B --> P
  P --> R[PSに接続するRT 2.0構成]
  E[Webイベント] --> R
  R --> C[オーディエンス・判定]
  C --> A[Personalizationのコンテンツ]
  A --> W[Web SDKが表示]
  P --> F[配信利用時: Attributesから実宛先map・同意除外]
  F --> U[最終受信者]
```

推奨するMasterTableの業務列は、一意で安定したID 1つとPSフィルター用分類列だけ。TDシステム時刻列は業務属性に数えない。メール・同意・一意キー以外のサービス会員ID・人物対応・その他顧客属性は別属性テーブルを安定キーで結び、PS Attributes／アトリビュートへ登録する。これは設計を簡潔にする推奨であって、TD製品の列制限ではない。閲覧・購入等の履歴はBehaviorsに残し、Attributesへ移さない。上図のデータ配置はブラウザやPublic RTへメール等を送る許可を意味しない。

公式Getting Startedはbatch PSとRT 2.0構成の**両方**を必要とし、reactorをPSへ接続する（S20）。PS分割はWeb体験の対象・属性・ID・RT経路にも影響するため、EngageだけでPS数を決めない。ブランド別メールはサービス別Attributes定義と実配信の宛先mapで確認し、その格納のためだけにMasterTableを分割しない。PS分割がメール解決やWorkspaceの個数関係を自動的に決めるとも扱わない。

## 2. PSごとに決める設計項目

| 項目 | マーケターが決めること | 管理者・エンジニアへ確認すること |
|---|---|---|
| MasterTableとフィルター | 顧客集合の1行の意味と分類 | 一意で安定したID、分類列一覧・型・値、PSのAttribute Filter |
| batch Attributes | メール・同意・会員ランクや購買傾向など、必要な属性 | 別属性テーブルの取得元／DB・テーブル／安定結合キーと型／対象列／PS表示名（alias）／サービス範囲、refresh、RTへの取込・反映と許可項目 |
| Behaviors | 閲覧・購入等の履歴 | 行動テーブル・結合キー・サービス条件・時刻列。履歴をAttributesへ移さない |
| RT属性・イベント | 閲覧／カート等、今起きたこと | イベント名・型・table・定義・集計・保持。batch Attributesとは経路を分けて確認 |
| 顧客識別 | ログイン前後で必要な体験 | 一意で安定したProfile Key、stitching、共有端末とログアウト |
| サイト | 対象ドメイン・ページ・表示箇所 | SDK・CSP／CORS・既存タグ・描画担当 |
| 接続 | 対象PS名と施策 | reactor、サービス、Public／Private、endpoint、トークン参照名 |
| 失敗時 | 元の表示を残す等 | タイムアウト・fallback・重複描画防止 |
| ログ | 必要な分析・効果測定 | RT入力とDB保存の経路、重複・保持・削除 |

SDKの成功応答をDBへの格納確認とみなさない。S22はpersonalization設定でRT APIへroutingすると説明するが、その記述だけで全経路の永続化有無は確定しない。

## 3. 分割設計の確認ゲート

- **Profile Key**：S18／S19は一意・安定性と作成後変更不可を説明。仮のキーで先に作って後で自由に変えられると案内しない。
- **フィルターと結合**：Attribute FilterはMasterTableの分類列によるPS対象条件で、別表のメール等を公開するAttributes定義とは別。フィルターがRTでイベントごとに再評価され、全データを同じように分離するかは未確認。batch側の分離だけでRT分離を保証しない。サービス別Attributes・Behaviorsの対象範囲も確認する。
- **結合QA**：MasterTableと別属性テーブルの双方でキーのNULL・重複・型／名前空間、未結合、期待する多重度（cardinality）、結合前後の件数を確認する。人物対応や複数契約で行が増えた場合は選択規則を承認し、誤ったprofileや宛先へ結び付けない。Behaviorsの1対多は履歴として別に検証する。
- **イベントtable**：S17は1つのevent tableを1つのPSのRTへroutingし、複数PSなら別tableへ複製と説明。ただしLegacy表記を含むガイドであり、S21からリンクされていても、現在のRT 2.0／Public API／Web SDKすべての普遍的制約とは断定しない。
- **変更困難性**：S17にはLaunch後のtable削除不可、import属性・stitching key削除不可、event definition編集／削除不可がある。適用世代を確認し、管理者に事前レビューを依頼する。
- **複数PS／reactorと単一サイト**：1つのWeb SDK設定で自動振分けできるとは約束しない。サイト別・イベント別の分配、SDK／APIサポート、識別子、同意、費用を実装担当と確認する。
- **競合**：同じページ／表示箇所に複数の施策がある場合の優先順、batch／RTの更新差、同意撤回の反映と遅延応答を検証する。

## 4. セットアップ支援の順序

1. 契約／RT 2.0有効化の状態と申請担当を確認する（S20、S21）。アカウント識別情報とPS IDは名称とUIで照合する。IDだけからPS名を推測せず、APIキー本体を申請資料へ転記しない。
2. MasterTableの列一覧と分類条件、別属性テーブル→PS Attributesの取得元・結合・サービス範囲・PS表示名、Behaviors、各refreshとRT Profile Keyを分けて設計し、結合QAを行う。**PSを作成する前に**キーの適合性・一意性・安定性を技術担当が承認する。既存PSを再利用する場合も、そのProfile Keyが要件に合うか先に確認し、合わなければ依存設定へ進まない。
3. 合意したキーを前提にMasterTable→PSと別属性テーブル→Attributes→PS、行動テーブル→Behaviors→PSを確認し、RT属性・event・stitching・serviceの計画を確認する。配信併用ならサービス別メール・同意Attributes→実recipient／payloadの対応も確認する。設定の変更困難性を説明し、必要な実変更承認を取る。
4. Web SDKの設計は既存 `td-js-sdk-creator` へ引き継ぐ。ブラウザ用とサーバー用の秘密境界を維持する。
5. ページ、content spot、audience、creative、優先順位、scheduleを設計する。現行のUI操作はS23を確認する。
6. Previewの対象と影響を確認する。Previewが全経路で完全に隔離されているとは断定せず、検証サイト／検証用会員を優先する。
7. 表示・fallback・ID・同意・重複・ログを検証し、Launch判断は別の承認に残す。

S23には初回Campaign launchにDB作成権限が必要との記述がある。すべてのマーケターへ広い権限を付けず、管理者が必要な範囲と実行者を確認する。

## 5. ブラウザ編集の安全

S20／S24のiframe編集・Cookie・CSP／X-Frame関連の要件を確認する。編集のために本番サイトのセキュリティヘッダーを一律緩和したり、広い対象の拡張ルールを自動適用したりしない。必要ならセキュリティ担当の承認、対象URL限定、検証環境、作業後解除の手順を準備する。

Web SDKのversion・Beta等の提供状態は作業時点の公式資料で確認する。既存Skillに古い記載があっても現在の状態と断定しない。
