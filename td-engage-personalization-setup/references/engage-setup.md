# Engage Workspace・宛先・設定支援

## 確認できることと、断定しないこと

| 区分 | 内容 | 根拠 |
|---|---|---|
| 公式仕様 | Workspaceへターゲティングに利用可能なPS等のリソースを割り当てる | S5、S6 |
| 対象環境で要確認 | 同一PSの複数Workspace割当可否、PS／Workspaceの個数制約 | 公開資料に明示的な対応関係を確認できず |
| 対象環境で要確認 | Workspaceごとに別のメール列・会員ID・lookupを固定できるか | activationのemail mapをWorkspace設定へ一般化しない |
| 設計推奨 | 施策運用の単位と、顧客ID・宛先・同意の単位を別々に整理 | 要件からの設計判断 |

PS attach／detach等のCLIがあることは、同じPSを複数Workspaceで共有できる保証ではない。送信ドメインの共有仕様もPSへ転用しない。

## 1. 利用する方式を分ける

| 方式 | 必要な設定・関係 | 設定前の確認 |
|---|---|---|
| Batch／Always-on | Treasure Engage V1 Authentication、Campaign、Journey／Batch Activation。CampaignとJourney／Activationは同じPS | Live後に送信要求。Campaign起動後のPS変更不可（S7） |
| Real-time Triggered | RT 2.0のPS、RT Journey、triggered activation、Treasure Engage Streaming Authentication、Workspace／Campaign、recipientとpayload | 1 trigger＝1 recipient。Campaign Live前の要求は拒否・再送なし（S8、S9） |
| Mobile In-App | PS、Realtime Personalization entry、Personalization Section、アプリSDK | Publishがlinked Sectionのpayloadを公開し、アプリが取得・表示。メールtriggered activationと別（S10、S11） |

上表は準備と依存関係の説明。Live／Publish／trigger有効化はこのSkillが自動実行する手順ではない。

RT Triggeredの本文 `profile.<key>` はpayload由来で、配信時にプロフィールを再取得しないと説明される（S8、S9）。batch属性を更新しただけで送信時に最新値へ差し替わると期待しない。必要値・同意・宛先をどの時点で確定するかを決める。

## 2. ブランド別のメールを固定する

宛先の確定まで次の線を追い、担当者と確認する。

```text
Aの登録元 → Aのメール列 → PS属性
          → AのCampaign／Activationのマッピング
            または AのTrigger payload → 最終宛先
```

- S12のbulk deliveryにはactivation出力 `email` を宛先へmapする記述があるが、V0を含む方式別資料。現行V1・RTなど全経路の共通設定としない。
- S13の `member_id → td_log_member_id` はログ／分析突合用。送信先解決・会員lookupの説明へ置換しない。
- 同じPSに `email_a` と `email_b` があれば、Workspaceごとに必ず選べるとは言わない。
- PSを2個にすれば自動的に正しいメールが選ばれるとも言わない。サービス別PS／Masterでも最終mapを確認する。
- 検証用A会員・B会員・両方登録・メール欠損を用意し、実送信前に解決された宛先をマスク表示で比較する。テストメールを送る場合も別途、受信者・件数・影響の承認が必要。

## 3. 配信停止・suppressionを分けて確認

**公式資料に差があるため現行環境の確認ゲートとする。**

- S14の個別ガイドは単一Global subscription group、解除者を除外するWorkflowの手動構築、配信層の自動suppressionは将来追加と記述。
- S15はsubscription eventの識別子が `email_address`、ドメイン別の配信DBに記録され、PS属性等で除外する手順を説明。
- S16の2025年12月リリースノートはドメイン／Workspace横断のtopicとautomatic subscription updatesを説明。
- **subscription更新＝配信層がすべての経路で自動除外する、ではない。** 新しい記述だけで安全を保証せず、対象アカウントの有効機能・UI・担当者説明を確認する。
- メールログの `Suppressed`（重複送信要求の抑止）、配信停止の除外、SES suppression listは別の話。

確認票：解除の単位、識別子、topic／brand／domain／workspaceの範囲、既存同意との優先順位、反映時間、batch／RT別の除外処理、メール変更・再登録時の扱い、検証責任者。

## 4. UI優先チェックリスト

各項目を「目的→担当→現行画面の操作→確認証跡」の形で1つずつ案内する。ボタン名はS5〜S9と現行UIで確認し、資料にない画面を作らない。

1. 契約・対象リージョン・管理者権限を確認する。
2. ブランド対応表とPS名を照合し、Workspaceへの割当候補を確認する。
3. 担当者別のリソース閲覧／操作権限を確認する。元DBとPS属性・行動も別確認。
4. 送信ドメイン／送信者／DNS認証／必要Authenticationの状態を確認する。DNS変更は管理者へ依頼する。
5. チャネルと方式に合うCampaign・接続・payload／マッピングの設計を行う。
6. 配信停止・同意・バウンス等の抑止と反映時間を確認する。
7. 下書き・対象人数・宛先mapを確認し、テスト計画へ進む。Live化は行わない。

CLI使用時は利用可能な `tdx engage --help` 等と導入済みengage Skillで現在の構文を確認し、読み取りから始める。接続できない場合は案内のみと記録する。
