# TDタグ設計 引継ぎ票

既存td-js-sdk-creatorへ渡す。案件の非公開作業フォルダに保存し、秘密本体は記入しない。

- 設計記録・ブランド対応表の参照先：
- 状態：仮設計／設計合意（実装変更・公開の承認ではない）
- 用途：Studio自動描画／独自RTブラウザ／サーバー中継／通常計測／Mobile In-App別途
- 新規／移行・既存SDK／GTM／CMPの棚卸し：

## サイト・PS・RT対応

| サイト／ブランド | PS名・照合済みID | reactor | service種別 | endpoint | token参照名 | SDK／API経路 | 確度 |
|---|---|---|---|---|---|---|---|
| | | | Public／Private／対象外 | | 秘密本体なし | | 要確認 |

## MasterTable・別属性テーブル・結合

- MasterTableのDB／テーブル・1行の意味：
- MasterTableの列一覧（一意で安定したID 1つ＋PSフィルター用分類列）・型・分類値：
- MasterTable分類列のPS Attribute Filter：
- RT Profile Key・PS作成／再利用前の適合性／一意性／安定性の承認証跡：

上記の業務列への最小化は設計推奨であり、TD製品の列制限ではない。TDシステム時刻列は業務属性に数えない。メール・同意・一意キーに選ばないサービス会員ID・人物対応・その他顧客属性は別属性テーブルから、安定キーでPS Attributes／アトリビュートへ登録する。MasterTable分類列のフィルターとAttributesのメールデータは別に記録する。

| 用途・サービス範囲／対象条件 | 取得元 | DB／属性テーブル | MasterTable側キー | 属性側キー・型 | 対象列・型 | PS名・PS表示名（alias） | 更新・複数行の選択規則 |
|---|---|---|---|---|---|---|---|
| メール | | | | | | | |
| 同意（目的・チャネル） | | | | | | | |
| サービス会員ID／人物対応 | | | | | | | |
| その他属性 | | | | | | | |

- 結合QA参照先・結果（双方のキーNULL／重複／型・名前空間、未結合、期待cardinality、結合前後件数）：
- 最新値・複数契約・人物対応・複数メール候補の選択規則と承認：
- 未解決の結合と、それに依存する実装の保留／再開条件：

### ブランド別メール・同意と実配信（配信なしなら対象外）

| サービス・PS・方式 | 限定メールAttributes定義／PS表示名 | 同意Attributes定義／PS表示名・目的・範囲・解除優先順 | 実Campaign／Activation／Triggerのrecipient・payload／除外map | 欠損時・QA証跡 |
|---|---|---|---|---|
| A | | | | 他サービスメールで代用しない |
| B | | | | 他サービスメールで代用しない |

データ経路はMasterTable→PS、別属性テーブル→サービス別Attributes→PS→実宛先map→最終受信者として確認する。別メールの格納だけを目的にMasterTableを分割せず、PS分割だけでメール選択やPS／Workspaceの個数関係が自動解決するとも扱わない。

## ID・イベント・同意

- サービス会員ID・人物対応の安定キー／stitching・Cookie・ログイン／ログアウト・共有端末：
- 行動テーブル→PS Behaviorsの結合キー・時刻列・サービス条件・1対多QA（閲覧・購入等の履歴はAttributesへ移さない）：
- RT入力DB／event table・イベント名／schema：
- batch Attributes／RT属性・refresh／反映時間：
- RT routingとDB永続化の確認・必要な分析経路：
- CMP・目的別同意・未確定／拒否／撤回時：
- ブラウザで送信可能な非PIIフィールド許可リスト：
- 第三者連携の必要性と同意：

属性の列一覧はブラウザ送信の許可リストではない。Public RTへraw／hashed PIIを送らず、メール等を含む共通属性を丸ごとpayloadへ流用しない。Private tokenや読取／管理キーはブラウザへ出さず、Private応答も公開可能な項目に限る。

## 動作と検証

- 1PV／SPA routeの定義・イベント送信担当：
- 複数PS／reactorの分配可否と未解決事項：
- SDK／直接API／サーバーの二重送信・描画防止：
- 表示箇所・競合優先順・timeout／fallback：
- 検証サイト・検証用会員・テスト担当・合格条件：
- 配信・POST・タグ設置・GTM公開等の承認範囲：未承認
- 再開条件と次の担当者：

作成支援: Treasure Work
