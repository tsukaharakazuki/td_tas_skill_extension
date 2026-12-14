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

## ID・イベント・同意

- Master1行の意味・Profile Key・サービス会員キー：
- stitching・Cookie・ログイン／ログアウト・共有端末：
- DB／event table・イベント名／schema：
- batch／RT属性・refresh／反映時間：
- RT routingとDB永続化の確認・必要な分析経路：
- CMP・目的別同意・未確定／拒否／撤回時：
- ブラウザで送信可能な非PIIフィールド許可リスト：
- 第三者連携の必要性と同意：

## 動作と検証

- 1PV／SPA routeの定義・イベント送信担当：
- 複数PS／reactorの分配可否と未解決事項：
- SDK／直接API／サーバーの二重送信・描画防止：
- 表示箇所・競合優先順・timeout／fallback：
- 検証サイト・検証用会員・テスト担当・合格条件：
- 配信・POST・タグ設置・GTM公開等の承認範囲：未承認
- 再開条件と次の担当者：

作成支援: Treasure Work
