# マーケター向けの用語と関係

初出は日本語の説明を先にし、略語だけで質問しない。

| 用語 | 平易な意味 | 混同しないこと |
|---|---|---|
| Master Table | 施策で扱う顧客台帳。1行の意味と顧客を識別する列を決める | 全社の全データを無理に1表へ集める意味ではない |
| Parent Segment／PS | 台帳と属性・行動を結び付け、施策で使う顧客集合を定義する仕組み | 単なるメール宛先一覧ではない |
| 属性 | 会員ランク・登録サービスなど、顧客の特徴 | 行動履歴の全行とは区別 |
| 行動／Behavior | 閲覧・購入など、顧客がいつ何をしたかの履歴 | Masterのフィルターだけで自動的にサービス限定になるとは限らない |
| Attribute Filter | 共通台帳からPSへ含める対象の条件 | 閲覧権限・配信同意そのものではない |
| Engage Workspace | 施策と利用可能なリソースを整理する運用スペース | Treasure Work／AI Studioのworkspaceとは別 |
| Batch／バッチ | 台帳を一定間隔で更新し、その時点のデータを使う方式 | 更新直後以外も常に最新とは限らない |
| RT 2.0／リアルタイム | 到着するイベントや属性で素早く判定する仕組み | batch PSだけを作っても完成しない |
| Profile Key | RTでどの顧客かを識別する基準のキー | メールやCookieを必ず使うという意味ではない |
| ID Stitching | 許可された識別子の対応から顧客を結び付ける仕組み | 同じメール・端末なら常に同一人物としてよいわけではない |
| Reactor | PSと結び付くリアルタイム処理側の単位 | 複数PSを単一タグで自動振分けできる保証ではない |
| Personalizationサービス | RTの判定結果を返す設定。Public／Privateを用途で選ぶ | サービス型とAPIキーの権限は別 |
| Web SDK | Personalization StudioのWeb体験表示などを担当するライブラリ | 従来td-js-sdkを入れればStudio描画もできるわけではない |
| 同意・配信停止 | チャネルや目的ごとの利用許可・解除 | Workspace分割だけで自動的に制御されるとは限らない |

## 異なる4つの境界

```text
誰のデータを扱うか：Masterの粒度・ID・PSの条件
誰が見られるか　：PS／カラム／元DBの権限
どこへ送るか　　：Campaign／Activation／Trigger payloadの宛先
送ってよいか　　：同意・解除・抑止・頻度・反映時間
```

この4点を別々に確認し、1つの設定で全部解決したと説明しない。

## Webとアプリの区別

- Webの表示変更・Pop-up／InlineはPersonalization StudioとWeb SDKの経路を確認する。
- Mobile In-Appはアプリ内表示。アプリSDKとdecisioning objectsの設定が必要。
- RT Triggered Email／Pushはトリガーから受信者へ配信する方式。Web表示やMobile In-Appと同じ実装ではない。

根拠は [sources.md](sources.md) の S1、S5〜S12、S16、S21。
