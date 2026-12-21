# 画像の指定（DAMあり／なし）

`lw-settings.json`の`dam_enabled`で決める。どちらの場合も、LINEが取得できる**公開HTTPSのURL**をクリエイティブに入れる。LINEは送信後に画像を取りに来るので、URLは配信期間中ずっと有効である必要がある。

## DAMを使わない（既定）

- 画像URLはエディタの欄に入力するか、チャットで伝えてもらう（自社CDN・Webサーバーなど）。
- チャットに画像が添付されたときは、`check_image.py`で形式・寸法・サイズを検査して結果を伝える。アップロード先は担当者に用意してもらい、URLを受け取る。このSkillは外部へアップロードしない。
- 認証付き・期限付きの署名URL、社内ネットワークのURL、`localhost`は使えない。
- イメージマップは配信元の条件が特別（[イメージマップ](imagemap.md)）。

## DAMを使う（Engage StudioのDAM）

1. 画像を検査する。
   ```bash
   python3 -I "$SKILL_DIR/scripts/check_image.py" "<画像の絶対パス>" --purpose message --copy-to "$CASE_DIR/assets"
   # リッチメニューは --purpose richmenu
   ```
2. 配置先を読み取りで確認する: `tdx engage media ls "<folder>" --name "<stem>" --node-type media_file --json`。
3. 画像・用途・配置先・名前・衝突時の動作（`keep`、上書きの`replace`は使わない）・公開範囲を表で示し、承認を待つ。
4. 承認された1枚だけアップロードし、結果のURLを読み取りで照合する。
   ```bash
   tdx engage media upload "$CASE_DIR/assets/<名前>" --path "<folder>" --conflict keep
   tdx engage media ls "<folder>" --name "<stem>" --node-type media_file --sort=-updatedAt --json
   ```
   `publicUrl`を使い、URLを組み立てない。0件・複数件なら停止して確認する。
5. design.jsonの画像欄に入れ、エディタを同期する。

エディタの「画像のDAM登録をチャットへ依頼」は依頼文のコピーで、承認でもアップロードでもない。

## 共通の注意

- 画像の利用権、人物、未公開情報を確認する。URLを知っていれば誰でも見られる。
- 検査はヘッダーの確認で、画像の中身の正しさは保証しない。表示で確認する。
- 変換が必要な画像は、拡張子だけ変えずに別名で作って再検査する。
- 動画・音声も同じく公開HTTPS（MP4 / M4A・MP3、200MB以下）。
