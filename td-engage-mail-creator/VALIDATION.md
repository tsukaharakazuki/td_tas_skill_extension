# 検証記録

作成支援: Treasure Work
更新日: 2026-12-07（第3版: 経路B＝エディタを統合）

## 1. オフライン検証

| 項目 | 結果 |
|---|---|
| 自動テスト `python3 -I tests/test_tools.py` | 69件すべて成功（画像検査7件、案件フォルダ作成7件、配置・CLAUDE.md設定8件を含む） |
| 配置リハーサル | 一時的な共有フォルダに manifest どおりに配置 → `setup_workspace.py` 検証 OK → テスト OK → `new_case.py` で担当者・案件フォルダ作成 → `setup_workspace.py` 再実行で CLAUDE.md が unchanged。確認後、一時フォルダは削除 |
| テストの内容 | URL解析、HTML抽出（template/campaign、曖昧な候補、空・不正・NUL）、改行・エンティティ・JSON二重エスケープ、一覧形式（1件は受理、複数件は拒否）、draft（grapesjs化、同名拒否、campaign拒否、既存出力の保護、YAMLの引用、preview値の警告）、compare（必須項目と情報項目の分離、リンク変更、元の不変性、差分ファイルの新規作成と再実行拒否） |
| YAMLのローカル検証 | `tdx engage template validate templates/email.yaml` 成功（構造検証用のテンプレート） |
| 保存済み実データでの再実行 | 実際の取得結果（1件の配列）から`draft`と`compare`を実行。登録後の再取得データとの比較が全必須項目で一致。同名の拒否も確認 |

## 2. 実アカウントでの1回の実行（デモテンプレート1件）

Beefreeの保存済みHTMLを元に、HTMLエディタ版を別名で作成した。

- 元テンプレートのfull取得、workspaceとリージョンの照合: 実施
- 保存済みHTMLの抽出、draftの生成: 実施
- 同名確認（`show`がNOT_FOUND）、`validate`、`push --dry-run`（`+ 1 new templates`のみ）: 実施
- 利用者の明示承認（未解決事項を名指しで了承）の後、単一YAMLを`push --yes`で登録: 実施
- 登録後の再取得と照合: 実施。元テンプレートは変更されていないことを確認
- 登録後のプレビュー: ID指定のプレビューがUNAUTHENTICATEDで失敗。未確認
- メール送信・テスト送信・キャンペーン変更: **行っていない**

観察事項は[移行資料](references/source-and-migration.md)に記載した。

## 3. 第1版で見つかった不具合と対応

| # | 不具合 | 対応 |
|---|---|---|
| 1 | `show --full --json`の1件配列を抽出スクリプトが拒否し、文書どおりでは処理できなかった | 1件の配列を受理する。複数件は拒否 |
| 2 | `push`を`--workspace`なしで実行すると失敗（YAMLの`workspace:`では不足） | 文書のすべての`push`例に`--workspace`を追加 |
| 3 | テンプレート一覧が50件で切れ、同名確認として不十分 | `show "<名前>"`のNOT_FOUNDで判断する手順に変更 |
| 4 | 元の`templateVariables`の表示ラベルを、そのままYAMLに写していた | `draft`が`{{profile.<name>}}`へ揃え、列の確認を警告 |
| 5 | 同名pushが元のBeefreeテンプレートを更新しうる | `draft`が同名を拒否。文書で警告を強化 |
| 6 | 「モバイルメニューの`input`は保存時に除去される」と推測して書いていた | 実際には残ったため訂正。観察事項を明記 |
| 7 | 承認が「おk」「1」の短い返答では登録に進めなかった | 未解決事項を名指しした承認文を手順に追加 |
| 8 | 差分確認とドラフト生成を手書きのコードで行っていた | `draft`と`compare`のサブコマンドを追加し、テストを付与 |
| 9 | ID指定のプレビューが認証エラーになった | 未確認と報告する手順を明記。認証回避はしない |

## 3a. 画像のDAMアップロード（追加・未実施）

- 公式ドキュメント（tdx engage media）から、構文・対応形式・`--conflict`の挙動を確認。
- `check_image.py`の形式判定（内容ベース）、非対応形式の拒否、名前の置換、コピーの非上書きをテストで確認。
- 実際の`upload`は**未実施**。サイズ上限、アップロード後に表示される値、DAM URLの形式は公式に記載がなく、実アカウントでの確認が必要。
- 実アカウントでのアップロードは、利用者の1枚ずつの承認を経て行う。

## 4. 未実施・未保証

- Console上でHTMLエディタとして開き、本文を編集できること。
- PC・モバイル・Outlookなど、実際のメールクライアントでの描画。
- 配信停止の実機能（トークン、リンク先、解除処理）。
- テスト送信、キャンペーンへの組み込み、送信。意図的に行っていない。
- AI Studioでの動作。
- 別の顧客・別のworkspaceでの再現性。
- DAMへの実アップロード、サイズ上限、アップロード後のURL形式（上記3a）。

自動テストの成功と、1件の実行の成功は、実運用での移行品質を保証しない。実運用では、各案件で[承認と登録](references/registration.md)の手順を通す。

## 5. 経路B（エディタ）の統合（2026-12-07）

提供された `engage-mail-editor`（2026-12-06 版）を、この Skill に統合した。統合の方針は「GitHub版を基礎にし、既存の規約を崩さない」。

### 5.1 検証結果（オフライン）

| 項目 | 結果 |
|---|---|
| 統合前の engage-mail-editor の自動テスト（Node v24.22.1、ローカル） | 45件すべて成功（統合前の複製で実行） |
| 統合後の経路Bのテスト `node --test tests/editor/*.test.mjs` | 45件すべて成功（統合後の配置のパスで実行） |
| 統合後の経路Aのテスト `python3 -I tests/test_tools.py` | 69件すべて成功（manifest の完全一致テストを含む） |
| manifest の検査 `setup_workspace.check_files` | 欠け・空なし、SKILL.md の name 一致 |
| 経路Bの下書きの置き場所 | `--base` に案件フォルダを渡すと、`mail-edit/` が案件フォルダの下に作られることを確認（サンプル 1 件の `new`） |
| 経路Aの静的QA（`check_email.py`）をエディタの下書きに適用 | サンプル（配信停止 URL 未入力）で「独立に確認された配信停止 URL が必要」のエラーを確認。期待どおり |

### 5.2 統合で変えたこと

- **コード**: `scripts/me.mjs` のコメント 1 行（下書きの置き場所の説明）のみ。ロジックは変えていない。
- **テスト**: `tests/editor/` の import パスだけ変えた（`scripts/lib/` と `scripts/me.mjs` を指すように）。
- **配置**: エディタのコードは `scripts/`・`assets/`、テストは `tests/editor/`、資料は `references/editor-*.md`。相対パスは元のまま動く配置にした。
- **規約の調整**:
  - 既存テンプレートの直接更新（エディタの `open`）は、経路Aの S16 に沿う条件（対象の名指し、利用中キャンペーンの読み取り確認、バックアップ、UPDATE の表、名指しの承認）を満たすときだけに限定した（[エディタの必ず守ること 3](references/editor.md)）。
  - 下書きは `--base "$CASE_DIR"` で案件フォルダ配下に置く（作業フォルダ直下に `mail-edit/` を作らない）。
  - 承認は、plan の表への「OK」を、未解決のエラーがないときに限る。既存の更新は名指しにする。
  - 品質チェックは、エディタの検査（plan）と経路Aの `check_email.py` の両方を通す。
  - 差し込みは `variables:` の宣言を求める（エディタの新規下書きは `variables: []` で作られるため）。
  - 画像ブロックの URL は承認済みか DAM 経由のものに限る。
- **表記**: Engage の workspace 名は `WS`、作業フォルダは `WORKSPACE` と区別した。経路Aの取得・draft の例で、Engage の workspace を `WORKSPACE` と書いていた箇所を `WS` に直した。

### 5.3 未確認・未実施

- 統合後の経路Bを、実 Engage に対して反映すること（既存の更新を含む）。統合前の版では、新規作成・更新・rollback を確認している（[エディタの仕組み](references/editor-spec.md)）。
- 統合後の版を AI Studio で動かすこと。AI Studio の確認は統合前の版（2026-12-06）のもの。
- `preview_engage_template` に `work/<名前>.yaml`（経路Bの下書き）を `file_path` で渡すこと。
- 既存テンプレートの直接更新で、名指しの承認と利用中キャンペーンの読み取り確認を、実際の画面で通すこと。
- 経路Aの未確認事項（3a・4 の DAM アップロード、ID 指定のプレビュー、Console での編集、メールクライアントでの表示）は、従来どおり未実施。

## 6. 転用（reuse）と既定の型（2026-12-07 追補）

- 既定: 型の指定がない新規はブロック型。`--mode blocks` と `--html-file` の同時指定は断る。
- `reuse`: 保存済みの full JSON から、Python の `extract_email.py draft` を呼んで一時フォルダで下書きを完成させ、検証後に新規フォルダへ移す。既存の下書き・保存先は上書きしない。
- 検証: Node 62件（既存45件＋reuse 17件）、Python 69件（manifest に `tests/editor/reuse.test.mjs` を登録）。いずれも成功。
- 手元の確認（偽の tdx）: Beefree 相当の保存済み HTML と、Liquid・変数・TXT を含む取得データから `reuse` を実行。生成された editor.html に件名・preheader・本文・TXT が入り、`beefreeJson` は混入しないことを確認。元テンプレートは変更していない。
- 未確認: 実際の Engage API での変数保存（fake-tdx は変数 API を模倣しない）、AI Studio での `python3` の有無と `reuse` の動作。
