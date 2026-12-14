# 既存td-js-sdk-creatorへの引継ぎ

本Skillは**上流の設計と設定整理**を担当し、既存 `td-js-sdk-creator` は**タグの実装・調査・移行**を担当する。タグ生成ロジックやリージョン／SDK版の一覧は複製しない。

## 経路を業務用途で選ぶ

| 業務用途 | 引継ぎ経路 | 注意 |
|---|---|---|
| Personalization Studioの自動描画 | td-web-sdk | 従来td-js-sdkで代替しない |
| Studioなし、独自RTでブラウザ表示 | Publicサービスの直接API等 | 非PIIのみ、Origin／CORS、同意、fallback |
| 独自RTでサーバー処理が必要 | 自社サーバー中継 | Private tokenや読取／管理キーをブラウザへ出さない |
| 通常のWeb計測 | td-js-sdk | 最新版を既存Skillで確認 |
| Mobile In-App | アプリ担当向け引継ぎ | Web SDKタグを貼って完了とはしない |

Studioと独自APIの併用は、送信と描画の担当を分けて設計する。複数SDKをそのまま追加しない。

## 引継ぎに必要な情報

[templates/tag-handoff.md](../templates/tag-handoff.md)を案件フォルダへコピーして埋める。

- 対象サイト／ドメインとブランド、用途、新規／既存タグ移行、CMP／GTM担当。
- site→PS名・確認済みID→reactor→サービス種別→endpoint→token参照名の対応。
- MasterTableの1行の意味、列一覧（一意で安定したID 1つ＋PSフィルター用分類列を推奨）、PS条件、Profile Key。TDシステム時刻列は業務属性に数えない。最小化は設計推奨であり、TD製品の列制限ではない。
- メール・同意・一意キー以外のサービス会員ID・人物対応・その他顧客属性を持つ別属性テーブルとPS Attributes／アトリビュートの対応。取得元、DB／テーブル、MasterTable側キー、属性側キーと型、対象列、PS表示名（alias）、サービス範囲、refreshを引き継ぐ。分類列のAttribute Filterとは区別する。
- サービス別メール・同意Attributes→実Campaign／Activation／Triggerのrecipient／payloadと除外処理の対応。配信対象外なら対象外と明記する。別メールの格納だけを目的にMasterTableを分割せず、PS分割でメールやWorkspaceの個数関係が自動解決するとも扱わない。
- 結合QAの結果：双方のキーのNULL・重複・型／名前空間、期待する多重度（cardinality）、未結合、結合前後の件数、複数属性行・宛先候補の選択規則。未解決なら依存実装を保留する。
- サービス会員IDの対応表、Cookie等のstitching、ログイン／ログアウト／共有端末の処理。安定キーの対応を使い、メール一致だけで人物統合しない。
- 入力DB／event table、event名とschema、batch Attributes／RT属性、DB保存の別経路の要否。閲覧・購入等の履歴はBehaviorsとして分け、Attributesへ移さない。
- 同意属性の取得元と目的・サービス／チャネル範囲、状態、未確定／拒否／撤回時の動作、第三者送信の有無。
- ページ／SPAルートごとのPV、SDK／直接API／サーバー間の重複防止、描画の優先順位とfallback。
- 未確認仕様、停止条件、受入シナリオ、承認範囲、担当者。

**秘密本体は入れない**：APIキー／WP13n-Token／Audience Tokenは保管先の参照名のみ。Write-Onlyキーがブラウザ配置可能な仕様であることと、顧客実値をGitHubや共有設計書へ載せてよいことは別。

Public RTへraw／hashed PIIを送らない。メール等があるdataLayerや既存の共通属性を丸ごとRT payloadへ流用しない。Private応答のブラウザ転送は公開してよい項目に限定する。具体的実装は既存Skillの現行ガイドに従う。

## 起動時に渡す依頼文

```text
td-engage-personalization-setupで作成した設計記録・ブランド対応表・タグ引継ぎ票を読んで、td-js-sdk-creatorで実装を支援してください。
合意済み要件は引き継ぎ、SDK経路と安全上の必須事項を確認してください。
MasterTableの安定ID・分類列と、別属性テーブルからPSへ登録するAttributes、履歴のBehaviorsを区別してください。
サービス別Attributesから実宛先までのマッピングと結合QAは引き継ぎますが、メール等をWeb／Public RTへ送る許可ではありません。
未確定のPS共有・属性結合・宛先・RT routing・DB保存は確定扱いせず、依存する実装を保留してください。
コード提示は可能ですが、GTM公開、実APIへのPOST、TD設定変更、キャンペーン開始は承認されていません。
```

既存Skillが必須の確認を求める場合は、承認済み情報を確認用に提示し、必要な追加質問だけにする。タグ実装だけの依頼は上流設計をやり直さない。上流の設計矛盾が見つかったら該当箇所を修正し、互いを無限に呼び出さない。

## 複数PS／reactorが未解決の場合

「PSを2個作ったのでSDKも2個入れる」には進まない。対応可能な構成、イベント分配、識別、同意、永続化、課金／負荷を技術担当へ確認する。引継ぎ票を仮設計として保存し、どの点が決まれば実装を再開できるかを明記する。

## 既存Skillが使えない場合

同じリポジトリの [td-js-sdk-creator](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-js-sdk-creator) フォルダ全体の導入を案内する。勝手にダウンロードして実行したり、不完全なタグを新しく複製したりしない。導入できなければ引継ぎ票と実装担当への依頼文まで作成する。
