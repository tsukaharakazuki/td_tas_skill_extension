# マーケター向けの用語と関係

初出は日本語の説明を先にし、略語だけで質問しない。

| 用語 | 平易な意味 | 混同しないこと |
|---|---|---|
| MasterTable | PSの基準となる、1行の意味と一意で安定したIDを持つ表。推奨する業務列はそのID 1つとPSフィルター用の分類列だけ | 顧客の全属性やメールを集める台帳ではない。列を少なくするのは設計推奨であり、TD製品の列制限ではない |
| Parent Segment／PS | MasterTableに、別表の属性や行動を結び付け、施策で使う顧客集合を定義する仕組み | 単なるメール宛先一覧ではない |
| Attributes／アトリビュート | メール、同意、会員ランク、サービス会員ID、人物対応などの別属性テーブルを、安定キーでPSに登録したもの | MasterTableの分類列による対象フィルターや、行動履歴の全行とは区別。サービス会員IDをMasterTableの一意キーに選ぶ場合はそのIDが例外 |
| 行動／Behaviors | 閲覧・購入など、顧客がいつ何をしたかの履歴をPSへ結び付ける定義 | 履歴はAttributesへ移さない。MasterTableのフィルターだけで自動的にサービス限定になるとは限らない |
| Attribute Filter | MasterTableの分類列を条件に、PSへ含める対象を絞る設定 | 別表から登録するAttributesのメールデータ、閲覧権限、配信同意そのものではない |
| Engage Workspace | 施策と利用可能なリソースを整理する運用スペース | Treasure Work／AI Studioのworkspaceとは別 |
| Batch／バッチ | MasterTableや別属性テーブル等を一定間隔で更新し、その時点のデータを使う方式 | 更新直後以外も常に最新とは限らない |
| RT 2.0／リアルタイム | 到着するイベントや属性で素早く判定する仕組み | batch PSだけを作っても完成しない |
| Profile Key | RTでどの顧客かを識別する基準のキー | メールやCookieを必ず使うという意味ではない |
| ID Stitching | 許可された識別子の対応から顧客を結び付ける仕組み | 同じメール・端末なら常に同一人物としてよいわけではない |
| Reactor | PSと結び付くリアルタイム処理側の単位 | 複数PSを単一タグで自動振分けできる保証ではない |
| Personalizationサービス | RTの判定結果を返す設定。Public／Privateを用途で選ぶ | サービス型とAPIキーの権限は別 |
| Web SDK | Personalization StudioのWeb体験表示などを担当するライブラリ | 従来td-js-sdkを入れればStudio描画もできるわけではない |
| 同意・配信停止 | チャネルや目的ごとの利用許可・解除 | Workspace分割だけで自動的に制御されるとは限らない |

## 推奨するデータの分担

```text
MasterTable（一意で安定したID 1つ＋PSフィルター用分類列） ──────→ PS
別属性テーブル（メール・同意・会員ID・人物対応など） → Attributes登録 → PS
行動テーブル（閲覧・購入などの履歴） ──────────────→ Behaviors登録 → PS
PSのサービス別Attributes → 実Campaign／Activation／Triggerの宛先map → 最終受信者
```

MasterTableにはTDシステム時刻列が存在してよい。これは上記の業務属性には数えない。メール・同意・一意キーに選ばないサービス会員ID・人物対応・その他顧客属性は別属性テーブルに置き、取得元・結合キー・公開する列・PS表示名を決める。これは構成を簡潔にする**設計推奨**であり、MasterTableへ他の列を置けないという製品仕様ではない。

ブランド別メールは、サービス範囲を限定したAttributes定義から実際の宛先mapまで追う。メールが異なることだけを理由にMasterTable分割を勧めず、PS分割だけで宛先が自動解決したり、PSとWorkspaceの個数関係が決まったりするとも説明しない。

## 異なる4つの境界

```text
誰のデータを扱うか：MasterTableの粒度・ID・分類列のPS条件、別表の結合範囲
誰が見られるか　：PS／カラム／元DBの権限
どこへ送るか　　：サービス別Attributes → Campaign／Activation／Trigger payloadの宛先
送ってよいか　　：同意・解除・抑止・頻度・反映時間
```

この4点を別々に確認し、1つの設定で全部解決したと説明しない。

## Webとアプリの区別

- Webの表示変更・Pop-up／InlineはPersonalization StudioとWeb SDKの経路を確認する。
- Mobile In-Appはアプリ内表示。アプリSDKとdecisioning objectsの設定が必要。
- RT Triggered Email／Pushはトリガーから受信者へ配信する方式。Web表示やMobile In-Appと同じ実装ではない。

根拠は [sources.md](sources.md) の S1、S5〜S12、S16、S21。最小限のMasterTableと別属性テーブルへの分担は設計推奨として区別する。
