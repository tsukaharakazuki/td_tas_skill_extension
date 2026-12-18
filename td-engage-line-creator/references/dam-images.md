# 添付・画像URL → DAM → LINEで使うURL

チャットに添付された画像、または利用者が指定した画像URLを案件のassetsへ準備し、**対象・配置先・名前・公開範囲を提示して承認後、1枚ずつ**Engage DAMへアップロードする。作業を依頼されたことと、未知の公開URLへ画像を公開する許可は同一ではない。

**対象外**: イメージマップ画像は DAM ではなく `tdx engage line-imagemap-image upload` を使い、返された`baseUrl`を使う。手順は [イメージマップ](imagemap.md)。

## 1. 入力を準備する

- 添付は`[Attached: <path>]`のパスを使う。inline画像は見えているのでReadで再取得しない。元画像は変更しない。
- 画像URLは、利用者が指定した公開HTTPSに限る。認証情報・署名トークンを配布物に残さない。内部IP、localhost、プライベートネットワーク、クラウドメタデータを取得しない。
- URL画像の取得が必要なら、案件source下に**新しい空の取得フォルダ**を作り、ダウンロードだけを行う。HTTPS限定・時間／サイズ制限を付け、自動リダイレクトしない。3xxはLocationと取得先を確認してから扱う。取得物のスクリプトを実行せず、そのフォルダをcwdやPythonのimport先にしない。
- 認証が必要な画像は、公開URLに作り変えようとせず、利用者にファイル添付を依頼する。WebページのURLから勝手に画像を収集しない。
- すでに正しいDAM URLが指定された場合、同じものを再アップロードせず、取得結果と利用権を確認して再利用してよい。外部画像URLはDAMへ取り込んで取得URLに差し替える。

## 2. オフライン検査

```bash
python3 -I "$SKILL_DIR/scripts/check_image.py" "<画像の絶対パス>" --purpose message --copy-to "$CASE_DIR/assets"
# リッチメニューなら --purpose richmenu
```

- ヘッダー・寸法・形式・サイズ・SHA-256・安全なファイル名を返す。**画像デコードの完全性の検証ではない**。壊れた画像や意図しない内容でないか表示でも確認する。
- DAM向けはJPEG/PNG/GIFを候補にする。LINEリッチメニューはJPEG/PNG・1MB以下・寸法制約に絞る。Flexや動画サムネイルは個別のLINE要件も確認する。DAMが受け付けたことだけでLINE対応と判断しない。
- 同名コピーは失敗する。新しい名前・フォルダで準備し、既存ファイルを上書きしない。
- 非対応形式を拡張子だけ変えて通さない。変換が必要なら利用者に提案し、別名で作った後に再検査する。

## 3. 配置先を読み取り、承認を得る

```bash
tdx engage media ls "<folder>" --name "<stem>" --node-type media_file --json
```

次を提示して止める。

| 項目 | 内容 |
|---|---|
| 画像 | 元の指定URL／添付名、画像の内容、形式・寸法・サイズ |
| 用途 | Flex画像／動画プレビュー／リッチメニュー |
| 配置先／名前 | DAMのfolderと保存名 |
| 衝突時 | keep（既存を残して改名）またはask（失敗）。replaceは禁止 |
| 公開範囲 | DAM URLで閲覧され得る。未公開情報・人物・利用権を確認 |
| 影響 | この画像の新規登録のみ。メニュー適用・配信なし |

配置先フォルダがなければ、作成も別に承認を得る。エディタの「DAM登録をチャットへ依頼」は依頼文のコピーで、承認でもアップロードでもない。

## 4. 承認された1枚だけアップロード

```bash
tdx engage media upload "$CASE_DIR/assets/<確認した名前>" --path "<folder>" --conflict keep
tdx engage media ls "<folder>" --name "<stem>" --node-type media_file --sort=-updatedAt --json
```

`ls`の`items[].publicUrl`かupload結果の実際のURLを取得する。今回の画像をID・名前・更新日時で一意に照合する。URLを組み立てない。0件・複数件・URLなしなら停止して確認する。失敗時に勝手に再アップロードしない。

ID・URL・実名・寸法・ハッシュ・公開範囲の確認・承認の発言を案件review.mdに残し、designの`imageUrl`や`previewUrl`へ反映する。editorを再生成する。リッチメニューの場合、DAM登録はLINEへのメニュー画像適用とは別工程。

認証エラーは停止し、現在の接続の再認証を案内する。profileやsiteを切り替えて迂回しない。
