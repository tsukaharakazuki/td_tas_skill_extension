# リポジトリからSkill一式をセットアップ

## 利用者が貼り付ける依頼

```text
https://github.com/tsukaharakazuki/td_tas_skill_extension
このリポジトリの td-id-unification-setup を、READMEに従ってSkill一式でセットアップしてください。
SKILL.mdだけでなくscripts/references/queries/examples/testsも含めてください。
顧客データは調査・実行せず、まずオフラインテストと架空サンプルのExcel/HTML生成まで確認してください。
既存の同名Skillがあれば上書きせず、内容と差分を見せてください。
```

AIはrepoを読んでからセットアップする。取得したコードを読む前に実行しない。
新しい空のダウンロード先へclone/展開し、不審なinstall script、外部送信、秘密情報参照がないか確認する。
Pythonは`python3 -I`で、ダウンロードしたデータと自作補助スクリプトを別ディレクトリへ置く。

## 配置

| 実行環境 | Skillフォルダ |
|---|---|
| Treasure Work | `~/.treasure-work/.claude/skills/td-id-unification-setup/` |
| Treasure AI Studio | 対象work folderの`$WORKSPACE_ROOT/.claude/skills/td-id-unification-setup/` |
| Claude Code等 | その環境のSkill仕様に合わせ、フォルダ全体を配置 |

Treasure Workで`write_skill`があれば、name/description/contentと、フォルダの全support filesを渡してインストールする。既存同名フォルダは先に調べ、差分と上書き対象を説明して承認を得る。
`SKILL.md`のみのコピーではスクリプト・仕様・テンプレートが欠ける。
Treasure Workへのローカル配置だけではAI Studioへ共有されない。Studio用は対象workspaceへ配置し、環境で必要なsync/アップロードを行う。
一方、AI StudioでローカルのTreasure Work固有MCPツールが使えるとは仮定しない。認証済みの読取SQL/WF用ツールがなければオフライン設計・納品までで停止する。

本Skill自体は追加Skillやnpm/Pythonパッケージ不要。標準ライブラリのPython3で動く。
TDを調べる段階では、現在の認証済みTD接続/tdxと必要な読取権限が必要。Skill配置はTD接続やID Unification契約/機能有効化を代行しない。

## オフラインセットアップ確認

```bash
python3 -I -B -m unittest discover -s "$SKILL_DIR/tests" -t "$SKILL_DIR/tests"
python3 -I "$SKILL_DIR/scripts/idu.py" validate --plan "$SKILL_DIR/examples/sample-plan.json"
python3 -I "$SKILL_DIR/scripts/idu.py" generate --plan "$SKILL_DIR/examples/sample-plan.json" --output-dir "$WORKING_DIR/idu-example-v1"
```

出力先は新規とする。実顧客の出力はSkill/repo内ではなく、作業フォルダの案件ディレクトリへ。
ExcelとHTMLの生成だけでTDへの接続確認やWF実行成功とは報告しない。

## プラグイン方式

本repoの`.claude-plugin/marketplace.json`にtd-id-unification-setupを登録している。
マーケットプレース対応クライアントでは、同repoを登録し当該pluginを選べる。クライアントに存在しないslash command/インストール操作は案内しない。
Skillのフォルダ全体をインストールする方式も併用可能だが、二重導入/旧版の同時起動を避ける。

## 動作確認の区別

- 確認済み: 標準ライブラリでの設計検証・SQL/WF/Excel/HTML生成、合成データのローカル自動テスト。
- 未実施: 実TDアカウントでのinformation_schema/SQL/API、TD hosted Workflow実行、AI Studio各バージョンの実機テスト。
- 利用時に確認: 認証/権限、ID Unification機能、サービス出力スキーマ、CLI差分、実行主体、収束/品質。
