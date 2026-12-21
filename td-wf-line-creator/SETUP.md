# AI Studioへの配置と更新

## 動作条件

- Node.js 20以降、Python 3.9以降（ローカルのスクリプト用）。追加のnpm／pipパッケージ・外部CDNは不要。
- WFの実行環境は`treasuredata/customscript-python:3.12.11-td4`（TDの[サポート対象イメージ](https://docs.treasure.ai/products/customer-data-platform/data-workbench/workflows/customscript/custom-scripts-docker-images#supported-docker-images)のcurrent stable）。`pytd`・`pandas`は同梱済みで、実行時のpip installは不要。
- エディタ・計画・WFファイルの生成はオフライン。push・実行・読み取りクエリに、現在の接続先のtdxを使う。
- TD: WFを登録・実行できる権限、メインDBへの書き込み権限のあるAPIキー（シークレットに登録）。
- LINE: 対象チャネルのチャネルアクセストークン（長期）。テスト用のLINE UID。

## 初回

ZIPを作業フォルダへ置き、次のように頼む。

> td-wf-line-creator.zipを検査して、この作業フォルダ内の`.claude/skills/td-wf-line-creator/`だけに元の構成で配置してください。ZIP内の絶対パス・../・シンボリックリンクを拒否し、新しい空のフォルダに展開してください。スクリプトは内容を確認するまで実行しないでください。

```bash
node "$SKILL_DIR/scripts/lw.mjs" check
python3 -I "$SKILL_DIR/scripts/setup_workspace.py" --workspace "$WORKSPACE_ROOT" --skill-dir "$SKILL_DIR"          # 変更予定の確認だけ
python3 -I "$SKILL_DIR/scripts/setup_workspace.py" --workspace "$WORKSPACE_ROOT" --skill-dir "$SKILL_DIR" --apply  # 承認後。CLAUDE.mdをバックアップして管理ブロックを追記
node --test "$SKILL_DIR/tests/core.test.mjs" "$SKILL_DIR/tests/editor.test.mjs"
python3 -I "$SKILL_DIR/tests/test_tools.py"; python3 -I "$SKILL_DIR/tests/test_wf.py"
```

その後、チャットで「LINE配信のWFを作りたい」と頼むと、初期設定のヒアリング（[references/setup-interview.md](references/setup-interview.md)）から始まる。

## 最初のテスト送信までの流れ

1. ヒアリング → `lw-settings.json` → `wf_project.py init`（`$WORKSPACE_ROOT/td-wf-line-creator/`）。
2. 送信対象（セグメント名からSQL、またはSQLを作成）とテスト用のLINE UID。
3. エディタで作成 → コピーをチャットへ → plan → export → `add-creative` → `check`。
4. `tdx wf push --dry-run` → 承認 → push。
5. 担当者がTDコンソールでシークレットを登録（名前はSkillが案内）。`tdx wf secrets list`でキー名を確認。
6. `tdx wf run td-wf-line-creator.msg_<id>__test --dry-run` → 説明 → 承認 → 実行 → 実機で確認。

## 保存の仕組み

エディタは`sandbox="allow-scripts"`のiframeを想定し、ダウンロードやAPI送信をしない。「下書き保存」「反映計画用にコピー」で出た全文をチャットへ貼ると、AIがimportする。古い画面からの保存は拒否される。コピーが制限されるときは、ダイアログの「すべて選択」→ ⌘C / Ctrl+C。

## 更新

1. 開いているエディタの内容をコピーしてimportまで済ませる。
2. 新しいZIPを別の空フォルダで検査し、差分を確認する。
3. このSkillだけをフォルダ単位で差し替える。案件フォルダ・WFプロジェクトは変更しない。
4. check・テストを再実行し、既存の下書きはeditorを再生成する。
5. WFの共通部分を新しくするときは`wf_project.py init --settings "$PROJ/lw-settings.json" --refresh-common`（`common/*.py`だけ更新）→ check → push（dry-run → 承認）。

## 合成データで画面確認

```bash
node "$SKILL_DIR/tests/make_demo.mjs" "<新しい空フォルダの絶対パス>"
```

`message.html`・`richmenu.html`は合成データ。画像URLは未設定なので、出力エラーが出るのが正しい。
