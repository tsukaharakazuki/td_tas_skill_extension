# Treasure AI Studioへの導入

このSkillはローカル専用MCPを必要としない。PythonでPPTXを生成する。**Studio実機の実行権限・依存関係・描画プログラムの有無は導入先で確認する**。製品UIのボタン名やインストールAPIは推測しない。

## 1. 公開用ビルダー

GitHubから `customer-slide-skill-builder/` **だけ**を取得し、対象のStudio作業フォルダの次の位置へ置く。リポジトリ全体や元添付ZIPをSkillに含めない。

```text
$WORKSPACE_ROOT/
└── .claude/skills/customer-slide-skill-builder/
    ├── SKILL.md
    ├── scripts/
    ├── references/
    ├── templates/
    ├── requirements.txt
    └── NOTICE.md
```

利用中のStudioが提供するSkillの取り込み／フォルダ配置方法を使う。ZIP取り込みの入口があれば、このフォルダをトップレベルにしたZIPを指定する。取り込み機能がなければ、作業フォルダへ展開し `.claude/skills/` に置く。権限がなければ管理者へ依頼する。ZIPを添付しただけでは配置済みと判断しない。

Treasure WorkのStudio同期を利用する場合も、対象Studioワークスペースの `.claude/skills/` を使う。グローバルローカルSkillへのインストールだけではStudioへ渡らない。同期の個別ファイル制限も確認する。

## 2. 環境確認

- Python 3.10以上を推奨。`python-pptx`、`Pillow`、`lxml`。
- 実行済み環境に依存があれば再導入しない。不足する場合のみ許可された仮想環境へrequirements.txtから導入する。OS領域へグローバルインストールしない。
- 描画はLibreOffice（`soffice`または`libreoffice`）と `pdftoppm`。なければ構造QAとPPTX生成までは可能だが、描画QAを完了扱いにしない。
- 指定フォントが実在するか調べる。標準ではフォントファイルを同梱せず、埋め込まない。代替による表示差を説明する。
- Google Drive/Slidesの参照はそのStudio利用者が承認したコネクターが必要。ローカルのTreasure Workコネクターは利用できない。接続なしでも添付PNG/PPTXを使って進められる。
- 外部LLMへのデッキ本文転送は行わない。通常のStudio会話内で文言を見直す。

ネットワーク禁止環境では、組織の許可済みパッケージ配布手段を利用する。依存ライブラリや仮想環境をSkill内へ丸ごとコピーして容量制限を回避しない。

## 3. ビルダーの呼び出し例

```text
/customer-slide-skill-builder
当社専用のスライド作成Skillを作りたいです。
公式サイト・ロゴ・ブランド色・参考資料を順に渡します。
表紙／本文／2カラム／構成図／最終ページの最小構成で作ってください。
```

呼び出し構文が環境で異なる場合はSkill名を会話で明示し、SKILL.mdが実際に参照されているか確認する。

## 4. 企業別Skill

下書き → 全5枚の描画・人の承認 → ZIP化の後、配置先と閲覧者を確認して新規配置する。顧客素材を含むため、公開リポジトリや一般共有へ自動で送らない。

```text
$WORKSPACE_ROOT/.claude/skills/<company>-slides/
├── SKILL.md
├── brand.json
├── approval.json
├── assets/template.pptx
├── assets/logo.png           # 承認した画像がある場合だけ
├── scripts/{slide_engine.py,package_utils.py,qa.py}
├── references/{quality-rules.md,extension-rules.md}
├── requirements.txt
└── NOTICE.md
```

元のlogo_fileパス、Web参照先、確認者情報は子Skillへコピーしない。ブランド設定・素材は対象フォルダの全閲覧者に見えることを説明する。

## 5. スモークテストと更新

新規チャットで `/<company>-slides` を指定し、架空の内容で本文1枚と構成図1枚を生成する。子Skillだけで動くか、brand.jsonが反映されるか、描画が利用可能か、ファイルリンクが開けるかを確認する。利用者の依頼なしに生成物を外部共有しない。

更新は新しい版で設計レビューをやり直し、旧版へ戻せるよう保持する。既存配置を上書きする場合は、対象と差分を示して承認を得る。古いapproval.jsonを新しいコードへ流用しない。
