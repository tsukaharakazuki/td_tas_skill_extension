<!-- BEGIN td-engage-mail-creator -->
## メールテンプレート作成（td-engage-mail-creator）

- この作業フォルダでは、Engageメール作成に共通Skill `.claude/skills/td-engage-mail-creator/` を使う。Skillの中身を個別に書き換えない。
- 担当者の個人パッチ `<担当者名>/skill-patch.md` があれば、その担当者の依頼に適用する。他の担当者のパッチは読まない・書かない。全員に効く変更は適用せず、変更案と影響を通知する（詳細は `.claude/skills/td-engage-mail-creator/references/personal-patch.md`）。
- メール作成を始めるときは、まず**担当者名**と**案件名**を聞く。名前が分からないままフォルダを作らない。
- 保存先は `<担当者名>/<案件名>/`。`my/` は使わない。他の担当者のフォルダは変更しない。
- 担当者・案件フォルダは `scripts/new_case.py` で作る。既存の案件フォルダは再利用し、既存ファイルは上書きしない。
- エディタで組む・直す下書きは `<担当者名>/<案件名>/mail-edit/` に置く（スクリプトの `--base` に案件フォルダを渡す）。
- 型指定のない新規はブロック型。既存転用は `--inspect` で判定し、`reuse` で本文・件名・preheader・TXT・変数を取り込む。元がBeefreeで構造があれば確認なしで中身入りブロック型へ近似変換。完成HTML（grapesjs・構造のないBeefree）は変換待ちになるので、AIが `work/` のHTMLを読んで `design.json` を書き、`blockize` でブロック型にしてから生成済みの `editor.html` を開く（文言・リンク・画像の欠けは blockize が止める）。HTML型は型の明示があったときだけ。名前省略は元-copy-日付の仮名。元Beefreeへの直接更新は行わない。
- テンプレートの登録と、DAMへの画像アップロードは、利用者の明示的な承認を得てから1件ずつ行う。既存テンプレートの直接更新は、利用者が対象名を挙げて依頼したときだけ、承認文で対象名を確かめてから行う。送信・キャンペーン変更はこのSkillでは行わない。
<!-- END td-engage-mail-creator -->
