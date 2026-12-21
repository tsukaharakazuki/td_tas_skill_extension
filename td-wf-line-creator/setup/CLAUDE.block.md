<!-- td-wf-line-creator:start -->
## LINE配信（Treasure Workflow）

LINEメッセージ・リッチメニューをWFで送る作業は、`.claude/skills/td-wf-line-creator/SKILL.md` を読み、担当者名・案件名を確認してから進める。
- 下書きは `<担当者>/<案件>/`、WFは共有の `td-wf-line-creator/` にだけ書く。Skill本体には書かない。他担当者のパッチ・下書きを読まない。
- editor.htmlはsandboxで動く。「下書き保存」「反映計画用にコピー」をチャットへ貼って取り込む。貼り付けは承認ではない。`intent: save` はimportだけ。
- 送信はWF内のPython（LINE Messaging API）。メッセージにTDのコネクタは使わない。テストと本番は別のランチャー。`-p`で切り替えない。
- シークレットは名前だけ案内し、値は担当者がTDコンソールで登録する。値を受け取らない・書かない。`tdx wf secrets set` を使わない。
- `tdx wf push` と `tdx wf run` は dry-run → 範囲の説明 → 明示の承認 → 実行。`-y`/`--yes` を付けない。テスト送信はテストUID（20件まで）だけ。
- 本番は承認後に `enable-prod --max-recipients` を記録してから。送信後は `disable-prod`。スケジュールは承認なしに付けない。
- 親セグメントはURLやIDから推測せず名前を確認する。実在のLINE UIDをチャットに出さない（件数とマスク）。クリックKEYはLINE UIDのハッシュで、UIDそのものをURLに載せない。
- tdxのprofile/siteを変更しない。
<!-- td-wf-line-creator:end -->
