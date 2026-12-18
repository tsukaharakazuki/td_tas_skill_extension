<!-- td-engage-line-creator:start -->
## LINEクリエイティブ作成

LINEメッセージ・Flex・リッチメニューの作成や編集は、`.claude/skills/td-engage-line-creator/SKILL.md` を読み、担当者名・案件名を確認してから進める。
- 出力はこの作業フォルダの `<担当者>/<案件>/` のみ。Skill本体には書かない。他担当者のパッチ・下書きを読まない。
- Flex・リッチメニュー画像はDAM、イメージマップ画像はline-imagemap-image uploadを使う。配置先・名前・公開範囲を確認し、承認後に1枚ずつ。上書きしない。
- editor.htmlはsandboxで動く。「下書き保存」や「反映計画用にコピー」をチャットへ貼り付けて取り込む。貼り付けは承認ではない。
- `intent: save` はimportだけ。plan・export・登録・配信を行わない。
- Flex出力はネイティブの全メッセージ機能を再現しない。制約・代替動作を隠さない。
- ローカルQAと計画表の確認後、承認された現在の計画だけをローカルexportする。EngageテンプレートpushをLINEへ流用しない。
- LINE Campaignはvalidate・同名確認・dry-run・明示承認後に、新規下書きだけ登録する。Flex非対応CLIは手動貼付に引き渡す。配信・テスト送信・既存Campaignの変更/起動・Journey操作・リッチメニュー本番紐付けは行わない。
- リッチメニューのアクティベーションはコピーでのYAML準備とsg push --dry-runまで。本番push・実行・unlinkは行わない。
- tdxのprofile/siteを変更しない。認証情報をファイルやチャットへ出さない。
<!-- td-engage-line-creator:end -->
