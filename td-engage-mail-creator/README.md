# td-engage-mail-creator

Engage StudioのHTMLメールテンプレートを作成・編集し、承認を経て登録する配布用Skillパッケージです。2つの経路があります。

- **経路A: 派生・登録。** 白紙、または既存のURL・テンプレートから別名の新規を作る。**Beefreeの構造を中身入りのブロック型へ近似変換し、別名テンプレートにする**流れを含む。
- **経路B: エディタ。** 作業フォルダの `editor.html` で、新規はブロックを並べて組み（ブロック型）、既存はHTMLを直す（HTML型）。取り込み後は plan → 承認 → push の順で反映し、元に戻せる。

通常は経路Bを使い、**型指定のない新規はブロック型、既存grapesjs転用は完成HTMLをブロック型に変換（Beefree構造ありは中身入りブロック型への近似変換）**して表示します。「HTMLメールを作って」だけではHTML型を選びません。転用は `reuse` が経路Aの抽出処理を内部で再利用し、件名・プレヘッダー・本文・TXT・変数を引き継ぎます。BeefreeはbeefreeJsonの行・列・モジュールを使います。既存grapesjsの完成HTMLは、AIが読んでブロック型に変換します（`reuse` → design.json → `blockize`。欠けがあれば何も書かずに止まる）。HTML型は「HTML型で」と明示されたときだけです。型や変換の事前確認を取らず、変換表・警告を表示後に報告します。経路Aだけのファイル作成は明示依頼時の手順です。

どちらの経路も、最後は `tdx engage template push` で、承認なしには登録しません。

## 対応範囲

| 入力 | 作成物／動作 | 経路 |
|---|---|---|
| メールの目的・内容・デザイン指示 | HTML + YAML + プレーンテキスト | A |
| EngageテンプレートのConsole URL／名前 | 元HTMLを取得し、新しいメールへ編集 | A |
| Beefree製テンプレート | `reuse` 内で構造をdesign.jsonへ近似変換し、中身入りのブロックエディタを開く。構造がなく完成HTMLだけなら、下の grapesjs と同じ変換待ちになる。元は不変 | A・B |
| grapesjsの既存テンプレート（完成HTML） | `reuse` で取り込み（変換待ち）→ AI が元HTMLを読んで design.json を書く → `blockize` が文言・リンク・画像・差し込みの欠けを検査して、ブロック型の editor.html を開く。元は不変。手順は `references/html-to-blocks.md` | B |
| Always-Onメール | `.data.attributes.emailContent.htmlTemplate`から完成HTMLを抽出。キャンペーン自体は変更しない | A |
| 白紙から新しく、ブロックを並べて組む | 作業フォルダの editor.html で組み、plan → 承認 → push | B |
| 既存のテンプレートを、HTMLを直して更新する | editor.html で直し、plan → 承認 → push。対象名の名指しと利用中キャンペーンの確認が条件 | B |
| 利用者の登録承認 | `editor_type: grapesjs`の新規テンプレートとして登録し、再取得して照合（A）、または plan の表への承認で push（B） | A・B |
| 既存の更新の取り消し | rollback で push 前の版に戻す（既存テンプレートの更新だけ） | B |
| チャットに添付した画像 | 形式を検査し、利用者の承認後に1枚ずつDAMへアップロード（`tdx engage media upload`） | A・B |

**しないこと**: Beefree JSONの完全な再現（ブロックへの近似変換はする）、元のBeefreeテンプレートの直接更新・上書き（別名への変換は可）、元Beefreeメールへの型変更上書き、キャンペーンの作成・更新、配信・テスト送信、Journey操作、DAMの削除・移動・上書き（`replace`）、profile・siteの切り替え。

## 構成

```text
td-engage-mail-creator/
  SKILL.md                    # 入口。起動時の確認・境界・経路の選び方・手順・出力
  SETUP.md                    # 共有の作業フォルダへの初回セットアップ（AI向けの手順）
  README.md
  NOTICE.md                   # 出典と配布上の注意
  VALIDATION.md               # 検証記録（オフライン・1件の実行・残課題）
  .gitignore
  setup/
    manifest.txt              # 配置対象の一覧（テストで完全一致を確認）
    CLAUDE.block.md           # 作業フォルダの CLAUDE.md に入れる管理ブロック
  references/
    source-and-migration.md   # URL・取得・draft・改行・Beefree移行の観察事項（経路A）
    template-and-qa.md        # YAML・変数・HTML・TXT・QA
    registration.md           # 同名確認・承認文面・push・照合（経路A と B の承認規則）
    dam-images.md             # 添付画像のDAMアップロード（承認・禁止事項・記録）
    editor.md                 # 経路B の手順（型の選び方・必ず守ること・plan/push/rollback）
    editor-spec.md            # 経路B の仕組み・安全装置・tdx の挙動
    editor-blocks.md          # ブロック型の設計データ（design.json）の項目
    editor-ai-studio.md       # AI Studio への入れ方と使い方（経路B）
    personal-patch.md         # 担当者の変更要望の扱い（個人パッチ・全体への通知）
  scripts/
    beefree_to_design.py      # inspectとbeefreeJson→design.jsonの近似変換（標準ライブラリのみ）
    extract_email.py          # parse-url / extract / draft / compare（オフライン）
    check_email.py            # 静的QA（オフライン）
    restore_beefree_css.py    # Beefree 由来の HTML に、消えたスマホ用 CSS を戻す（オフライン）
    beefree_css.py            # スマホ用 CSS が残っているかの判定（上の 3 つが使う）
    check_image.py            # 画像の形式・名前の検査とコピー（オフライン。アップロードはしない）
    new_case.py               # 担当者・案件フォルダの作成（既存は残す。my は予約語）
    setup_workspace.py        # 配置の検証と CLAUDE.md の管理ブロック更新（バックアップ付き）
    me.mjs                    # 経路B のコマンド（open / new / reuse / blockize / import / editor / mode / list / plan / push / rollback）
    lib/*.mjs                 # 経路B の内部処理（依存パッケージなし）
  assets/
    editor.html               # HTML型のエディタ
    block-editor.html         # ブロック型のエディタ（block-editor.js と lib/blocks.mjs を埋め込む）
    block-editor.js
    starter.html              # 新規HTML型の雛形
  templates/
    email.yaml  email.html  email.txt   # 構造の雛形（REPLACE_*を確定値に置換して使う）
  tests/
    test_tools.py             # 経路A の合成データテスト（Python）。ネットワーク接続なし
    editor/*.test.mjs         # 経路B のテスト（Node.js、偽の tdx を使う）
    editor/fake-tdx.mjs       # 上のテスト用の偽 tdx
    scenarios.md              # 対話・実環境の受入シナリオ（経路A・B）
```

## 使い始める

### 共有の作業フォルダにセットアップする（推奨）

このリポジトリのフォルダを読み込み、[SETUP.md](SETUP.md)の手順に従ってください。

1. [setup/manifest.txt](setup/manifest.txt)のファイルを`WORKSPACE/.claude/skills/td-engage-mail-creator/`に配置する。
2. `scripts/setup_workspace.py --workspace WORKSPACE`で配置を検証し、`CLAUDE.md`の管理ブロックを設定する。既存の内容は変えず、変更前にバックアップを残す。
3. Python のテスト（`tests/test_tools.py`）と Node.js のテスト（`node --test tests/editor/*.test.mjs`）が全件成功することを確かめる。
4. 担当者・案件フォルダは作らない。担当者がチャットを始めたときに、名前を聞いてから`scripts/new_case.py`で作る。

保存先は`WORKSPACE/<担当者名>/<案件名>/`。`my/`は使わない。エディタの下書きは、その案件フォルダの中の `mail-edit/` に置かれる。

### AI Studio

作業フォルダの「アップロード」からzipを置き、チャットで展開を頼む。手順と注意は [AI Studio](references/editor-ai-studio.md) を参照。エディタの表示・コピー・ダウンロードの扱いは AI Studio の画面の制約を受ける（ダウンロードは使えず、「push 用にコピー」を使う）。

### Treasure Work

配布ZIPをSkillとして取り込むか、Skillフォルダ全体をローカルSkillディレクトリに配置してください。`references/`、`scripts/`、`assets/`、`templates/`、`setup/`、`tests/` も保持します。

### 他のSkill対応環境

Skill格納先に`td-engage-mail-creator/`を配置します。例えばworkspaceローカルなら`.claude/skills/td-engage-mail-creator/SKILL.md`が入口です。補助Pythonは3.9以降の標準ライブラリのみを使います。エディタ（経路B）は Node.js（検証は v24）が必要です。APIへのアクセスを伴う工程には、認証済みのtdx、または権限を持つEngage対応ツールが別途必要です。

利用可能なツールがない環境では、HTML/YAML/TXTの作成と手動インポートの案内までです。

### 依頼例

経路A:

```text
このEngage StudioのメールURLを元に、次回セミナー用の新しいメールテンプレートを作って。
元のロゴと配色は維持し、日時・本文・申込先を変更したい。
保存先workspaceは「マーケティング」。まずプレビューを見せて。
```

```text
Beefreeで作られたメールをHTMLエディタで編集できる別テンプレートに移行して。
元テンプレートは変更しないで。
```

経路B:

```text
マーケティングに『冬のセール』のメールを新しく作りたい。件名は『〇〇』。
```

```text
マーケティングの『秋のお知らせ』を直接直したい。
```

## スクリプトの使い方

`SKILL_DIR`はSkillのフォルダ、`CASE_DIR`は`new_case.py`が作る案件フォルダです。Skillフォルダ内に、顧客のメール本文やAPIレスポンスを保存しないでください。

```bash
python3 -I "$SKILL_DIR/scripts/new_case.py" --workspace "$WORKSPACE" --operator "担当者名" --project "案件名"
python3 -I "$SKILL_DIR/scripts/setup_workspace.py" --workspace "$WORKSPACE"
```

経路A:

```bash
# 1. 完全なAPIレスポンス（1件の配列でも可）から、新しい下書きを作る（同名は拒否）
python3 -I "$SKILL_DIR/scripts/extract_email.py" draft "$CASE_DIR/source/response.json" \
  --output-dir "$CASE_DIR/draft" --name "新しい名前" --workspace "WS"

# 2. 登録後のテンプレートを元と比較する（終了コード2は必須項目の不一致）
python3 -I "$SKILL_DIR/scripts/extract_email.py" compare "$CASE_DIR/source/response.json" \
  "$CASE_DIR/verification/registered.json" --expect-name "新しい名前" \
  --original-current "$CASE_DIR/verification/original-current.json" \
  --html-diff "$CASE_DIR/verification/html-diff.txt"

# 3. 静的QA
python3 -I "$SKILL_DIR/scripts/check_email.py" --help
```

経路B（`--base` に案件フォルダを渡す。詳細は [エディタ](references/editor.md)）:

```bash
ME="$SKILL_DIR/scripts/me.mjs"
node "$ME" check   # 配置の版と部品の確認（書き込みなし。古い版はこのコマンドを知らない）
node "$ME" new  --base "$CASE_DIR" --workspace "WS" --name "新しい名前" --subject "件名"   # 型の指定なし＝ブロック型
node "$ME" reuse --base "$CASE_DIR" --source "$CASE_DIR/source/response.json" --workspace "WS" --name "新しい名前"   # 既存転用（Beefree行ありは中身入りblocks、完成HTMLだけは変換待ち）
node "$ME" blockize --base "$CASE_DIR" --draft "新しい名前"   # 変換待ちのHTMLを、AIが書いた design.json でブロック型にする（欠けがあれば何も書かない）
node "$ME" plan --base "$CASE_DIR" --draft "新しい名前"
node "$ME" push --base "$CASE_DIR" --run "<plan が表示した実行フォルダ>" --yes
```

テスト（合成データのみ。ネットワーク接続なし）:

```bash
python3 -I "$SKILL_DIR/tests/test_tools.py"
python3 -I "$SKILL_DIR/tests/test_beefree_to_design.py"
cd "$SKILL_DIR" && node --test tests/editor/*.test.mjs
```

`extract_email.py draft`は登録しない。`compare`は読み取りのみで、既存ファイルは上書きしない。

## 安全設計と制約

- 保存は承認済みの単一テンプレートだけ。元メールとキャンペーンは変更しない。
- **同名のpushは既存を更新する。** 経路Aの`draft`は元と同名を拒否し、登録前に`show`で同名がないことを確認する手順にしている。経路Bの`new`も既存名を拒否する。
- **既存テンプレートの直接更新（経路Bの`open`）は既定ではない。** 対象名の名指しの依頼、利用中キャンペーンの読み取り確認、バックアップ（`history/`・`before/`）、UPDATE の表、名指しの承認の5つを満たすときだけ行う。
- 経路Bの承認は、plan の表への「OK」（未解決のエラーがないとき）。保存ファイル（JSON）や「push 用にコピー」の貼り付けは承認ではない。表の後に下書きが変わったら、表は無効になる。
- `push`には`--workspace`が必要。
- Beefree由来の`templateVariables`は、`reuse` が呼ぶ `draft` で `{{profile.*}}` のpreviewに揃え、列確認と既定値の警告を出す。元Beefreeテンプレートの直接更新は禁止するが、別名のgrapesjs下書きへのブロック近似変換・編集・承認後の登録は可能。構造も完成HTMLもない場合だけ、HTMLのエクスポートを依頼する。
- 未解決のQAエラーが残るとき、承認は未解決事項を名指しした文に限る。
- 保存時のHTML変化は、必須項目と情報項目に分けて報告する。モバイルメニューの`input`は残ることを確認済み。
- 静的QA（`check_email.py`・エディタの検査）はレンダラー、セキュリティ監査、法令確認の代替ではない。
- 配布ZIPには、実アカウントのID、本文、API応答、資格情報、利用者のローカル絶対パスを含めない。

## 2026-12-17 汎用修正

- 配信停止リンクを HTML から自動検出し、転用元の実 URL を毎回確認し直さない。サンプル・未入力・欠落は引き続き止める。
- HTML エディタのサニタイズ停止に追従。欠落した Beefree のスマホ CSS を検出・復元し、ブロック型にもスマホ余白・iOS 対策・背景色を追加。
- **ブロック型のプレビューで文字を直接編集**できる。見出し・本文・ボタン・商品情報・クーポン・ロゴなしヘッダーに対応し、IME 変換中の Enter は確定操作にしない。開いて閉じただけでは設計データを変えず、記法に戻すと中身が変わる文字（使えない URL のリンク、差し込みの中の HTML など）は記法のまま直す。
- **下書き保存とエディタ ID**を追加。途中の状態をコピーしてチャットに貼ると下書きだけ保存し、`find --id` で再開できる。保存は承認ではなく、plan・push は行わない。
- 旧レンダラーは凍結した `blocks-v1.mjs` と厳密に照合する。変更済みの設計データや本文を旧版と取り違えて上書きしない。履歴を残して移行する。
- 今回のオフラインテストは **277件成功**（Python 114件＝ツール81件＋Beefree33件、Node 163件）。合成データによる Chromium と WebKit（Playwright）の直接編集・コピー失敗時の下書き保存・sandbox 表示も確認。詳細は [検証記録](VALIDATION.md)。
- 顧客固有の担当者・案件名・調査件数や、実データの検証結果は今回の変更に含めていない。実メールクライアント・ネイティブ IME・AI Studio 本番での確認と送信は未実施。

## 出典と検証

2026-12-02に以下を確認して経路Aを設計している。

- [元Skill td-tas-cjo-engage](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-tas-cjo-engage)
- [HTMLメールインポート公式ドキュメント](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/email/import-html-templates-into-engage-studio#getting-started)
- [コンテンツ作成公式ドキュメント](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/email/engage-content-creation#getting-started)
- [tdx Engageコマンド](https://docs.treasure.ai/treasure-code/commands/engage#email-templates)

経路Bは、利用者から提供された `engage-mail-editor`（2026-12-06 版）を統合した。統合後のオフラインの自動テストは、Python 100件（ツール72件＋Beefree変換28件）・Node.js 73件が成功している。Beefree変換は利用者提供の修正リファレンスを基に固定処理へ組み込み、合成データで表示・編集まで確認した。実データでのこの自動処理の再実行は未実施。共有フォルダへの配置リハーサル（manifestどおりの配置、検証、案件フォルダ作成、CLAUDE.mdの再実行）は経路A側で確認済み。実アカウントでのデモ1件の登録と照合も1回実施した。経路Bの実 Engage 反映と AI Studio 上の統合後の動作は、統合版では未確認。詳細は [VALIDATION.md](VALIDATION.md) を参照。

作成支援: Treasure Work

## Beefree転用の近似と制約

取得後の `python3 -I scripts/beefree_to_design.py <response.json> --inspect` を判定の正本にします。件名はsubjectTemplate、本文はhtmlTemplate。beefreeJsonのキー数を文字数として読み違えないようにします。`reuse` は同じinspectと変換を内部実行し、`--name` 省略時は元-copy-YYYYMMDD（競合時連番）を使います。HTML型を明示依頼された場合のみ `--mode html` を指定できます。

変換結果は `design.json`、変換表・装飾の欠落・警告は `conversion.json`。行の横並び、部分色やサイズ、余白、Webフォント、幅は完全には再現できません。SNSはHTMLブロックになり、未対応モジュールは警告します。元の不正リンクや仮画像は勝手に直しません。元TXTはsettings.plaintextに保持され、ブロックを直しても自動更新されないので改稿時に照合してください。

この変換自体に登録の承認は不要ですが、plan→承認→pushの境界は従来どおりです。元テンプレートへの直接更新・配信は行いません。
