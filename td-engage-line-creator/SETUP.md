# AI Studioへの配置と更新

## 動作条件

- Node.js 20以降、Python 3.9以降。追加npm／pipパッケージ・外部CDNは不要。
- オフラインの編集・JSON出力はtdx不要。DAM利用時は現在の接続先のtdxとDAM権限が必要。
- AI Studioでは作業フォルダ内`.claude/skills/`にSkill一式を置く。Treasure Work専用コネクタやローカルの固定パスに依存しない。

## 初回

個人用作業フォルダを推奨する。チームの作業フォルダに置くと、下書きもその参加者へ見える。配布ZIPを作業フォルダへ置き、次のように頼む。

> td-engage-line-creator.zipを検査して、このZIPを置いた作業フォルダ内の`.claude/skills/td-engage-line-creator/`だけに元の構成で配置してください。ホームのSkillフォルダや、他の作業フォルダへは配置しないでください。既存版があれば差分を先に見せてください。ZIP内の絶対パス・../・シンボリックリンクを拒否し、新しい空のフォルダに展開してください。ZIP内のスクリプトは内容を確認するまで実行しないでください。

配置後、`WORKSPACE_ROOT`をこの作業フォルダの絶対パスに、`SKILL_DIR`を配置したSkillの絶対パスにする。

```bash
node "$SKILL_DIR/scripts/le.mjs" check
python3 -I "$SKILL_DIR/scripts/setup_workspace.py" --workspace "$WORKSPACE_ROOT" --skill-dir "$SKILL_DIR"
```

2つ目は配置manifestの検証とCLAUDE.md管理ブロックの**変更予定確認のみ**。`ok:true`と結果を見てから、CLAUDE.mdへの追記を承認し、同じコマンドに`--apply`を付けて実行する。既存内容は保持し、変更前にバックアップを作る。メール版の管理ブロックは変更しない。

```bash
python3 -I "$SKILL_DIR/scripts/setup_workspace.py" --workspace "$WORKSPACE_ROOT" --skill-dir "$SKILL_DIR" --apply
node --test "$SKILL_DIR/tests/core.test.mjs" "$SKILL_DIR/tests/activation.test.mjs" "$SKILL_DIR/tests/editor.test.mjs"
python3 -I "$SKILL_DIR/tests/test_tools.py"
```

AI Studioの「アクションとスキル」に表示されたら、チャットで「LINEコンテンツを作りたい」と依頼する。担当者名・案件名を確認し、案件の中にeditor.htmlが作られる。作業フォルダからそのHTMLを開く。

## 保存の仕組み

iframeは`sandbox="allow-scripts"`相当を想定する。ダウンロードや直接API送信、チャットへのpostMessageには依存しない。

1. エディタの「下書き保存」または「反映計画用にコピー」を押す。
2. コピーした依頼文＋JSONをチャットに貼り付けて送る。
3. AIがimportして保存する。「下書き保存」の場合、planやexportはしない。
4. AIが再生成して開いた新しいeditorを使う。古い画面からの保存は古いハッシュとして拒否する。
5. コピーが制限されるときは、ダイアログの「すべて選択」→ Ctrl+C / ⌘Cでコピーする。

エディタ上の未保存バッジは、ブラウザ内で変更したことを表す。コピーしただけではファイル保存済みにはならない。チャットの取り込み完了を確認する。

## 更新

1. 開いているエディタの編集内容をコピーし、チャットでimportまで済ませる。
2. 新しいZIPを別の新しい空のフォルダで検査する。Skillの差分を確認する。
3. **この作業フォルダのこのSkillだけ**をフォルダ単位で差し替える。案件フォルダ・個人パッチ・メール版は変更しない。
4. check、setup検証、テストを再実行する。SKILL.mdだけ／スクリプトだけを更新しない。
5. 既存の下書きを新しい版のeditorコマンドで再生成する。

## 合成データで画面確認

```bash
node "$SKILL_DIR/tests/make_demo.mjs" "<新しい空フォルダの絶対パス>"
```

`message.html`と`richmenu.html`は合成データ。`index.html`と`richmenu-sandbox.html`はallow-scriptsだけのiframeでのローカル検証用。外部URL・画像は未設定なので出力エラーが出るのが正しい。実キャンペーン・顧客情報は含まない。

このパッケージのAI Studio実機・Engage実機・LINE配信の確認状況は[VALIDATION.md](VALIDATION.md)を参照する。ローカルの画面検証をAI Studio実機検証と呼ばない。
