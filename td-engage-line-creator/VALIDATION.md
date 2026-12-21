# 検証記録

確認日: 2026-12-19。作成支援: Treasure Work。

## 実際に行った確認

### tdx（インストール済み 2026.10.5）の`campaign validate`（ローカル。送信なし）

| 対象 | 結果 |
|---|---|
| テキスト（textV2）＋イメージマップ（imagemap）のキャンペーンYAML（本Skillが出力したもの） | **検証成功** |
| テキスト＋Flex（buttons）を含むYAML | **失敗**: `Invalid discriminator value. Expected 'textV2' | 'imagemap'`。このtdxはFlexを受け付けない |

検証用のYAMLは合成値（送信元IDと画像URL）。外部には送っていない。

### オフラインのテスト

- `CHROME_BIN="<Chrome実行ファイル>" node --test tests/core.test.mjs tests/activation.test.mjs tests/editor.test.mjs`: **88件成功、0件失敗**（core 66件、activation 12件、editor 10件）。CHROME_BIN未指定時は実ブラウザのテストをスキップする。
- `python3 -I tests/test_tools.py`: **8件成功、0件失敗**
- `node --check`（editor.js / model.mjs / le.mjs）: 成功
- `node scripts/le.mjs check`: `ok: true`（必須13ファイル、参照7資料）

### エディタの画面確認（合成データ、ローカルサーバー）

- 読み込みで例外なし。メッセージの経路表示は、テキストが「テキスト（ネイティブ）」、カルーセルが「Flex代替」。
- イメージマップのプリセットを追加すると、「イメージマップ（ネイティブ）」と表示。領域の編集欄と、baseUrlの未設定表示が出る。
- 領域を持つイメージマップの重なり表示は、画面では未確認（デモに領域がないため）。

### iframe内のマス数減少・確認操作の修正

- 原因: 行・列を減らす際にwindow.confirmを使っており、allow-modalsのないiframeでは常にキャンセルになっていた。
- ブラウザ標準のダイアログを廃止し、エディタ内の確認UIに統一。キャンセルは設定・未保存状態を変更しない。
- 実際のChromeでsandbox="allow-scripts"のiframeを起動し、標準confirmが禁止されること、行・列のstepDown、キャンセル、繰り返し縮小、全タブの領域数更新、タブ削除、Flex override解除を確認。合成データのみで、外部通信はローカルホストへの接続だけ。
- これはAI Studioと同じ制約のiframeでの検証であり、AI Studio実機の確認ではない。既存のeditor.htmlはSkill更新後に再生成する。

### リッチメニューの線で大きさを調整（今回の修正）

- リッチメニューのプレビューから「線を動かして大きさを調整（モーダル）」で開く。白い線（列・行・タブの境界、タブ領域の下端）をドラッグすると、両隣の領域だけが連動して大きさが変わり、全体の大きさは変わらない。矢印キーでも動かせる（1px、Shiftで10px）。
- 交差する線は、縦の線を優先して選ぶ（横の線は縦の線の間をつかむ）。
- 隙間（0〜60px）は領域どうしの境界に入れる。外枠には入れない。ドラッグの下限は、隙間を引いた後の領域が40px以上になるように計算する。
- 線の位置はモデルの関数（richLayout・richCellBounds・moveBoundary・moveStrip・rescaleSizes）で計算し、出力の領域とプレビューが同じ値になる。
- テスト: Node 102件（core 79、activation 12、editor 11）、Python 8件。すべて成功。
- 実マウス（Playwright）で、列の線をドラッグすると隣の列だけが変わり（833/833/834 → 1356/310/834、合計2500）、タブ領域の下端をドラッグすると上の行が縮むことを確認。
- 合成データでの確認。AI Studio実機、Engageの受付、LINEでの表示は未確認。

### メッセージのプレビュー・モーダル（今回の修正）

- メッセージのプレビューをクリックすると、モーダルで開く。テキスト・イメージマップの代替テキスト・カードの見出し等はモーダル内で直接編集できる。削除はモーダル内の「このメッセージを削除」（確認あり）。Escで閉じる。
- イメージマップの領域は、実際のマウスで操作できる（Playwrightの実マウス操作で確認）: 空き領域のドラッグで新規作成、領域のドラッグで移動、角のドラッグで大きさ変更、矢印キーで1px移動（Shiftで10px）、Deleteで削除。座標は1040基準で保存される。
- 登録済みのイメージマップ素材を、新しい順に候補として表示し、選ぶと`baseUrl`と基準の高さを設定する。候補は`imagemap-register`で記録されたもの（tdxにはLINEの素材一覧を取得するコマンドがない）。
- 画像カルーセルは基本カルーセルの形（画像だけのカード、タップでリンク）。モーダルとサイドパネルには、画像URL・縦横比・表示方法・タップ時のリンク先だけを出す。
- コピーボタンの表示を「push用にコピー」に変更。
- 商品カルーセルとコーディネートカルーセルの出力を分けた（承認済みの仕様）。商品：ブランド・商品名・説明＋ボタン（CTA）、画像にはタップ動作なし。コーディネート：画像（タップでリンク）＋紹介文、ボタンなし。エディタの欄も、それぞれの仕様に合わせて出し分ける（実ブラウザのテストで確認）。
- テスト: `node --test tests/core.test.mjs tests/activation.test.mjs tests/editor.test.mjs`（Chromeの実ブラウザのテストを含む）で**80件成功、0件失敗**。`tests/test_tools.py`で8件成功。
- 画面確認は合成データ（イメージマップのbaseUrlは到達できないURL）。LINEの画像の表示や、AI Studio実機での確認は未実施。

### ヘッダーのLINE公式ロゴ

- 公式配布の`LINE_Brand_icon.png`（1001×1000、22,239 bytes、SHA-256 `5e93437e…1d8a39`）を無加工で同梱し、生成するeditor.htmlにbase64で埋め込む。外部取得・別ファイル参照なし。
- テスト: 原本のSHA-256一致、埋め込みのバイト列が原本と一致、CSPの`img-src`に`data:`を許可、テキストの「LINE」を残さない、Chromeのallow-scriptsのiframe内で画像が読み込まれ、縦横比と高さ40px以上を保つ。
- 公式ガイドラインに基づく。出典・権利・条件は`assets/line-brand-icon.NOTICE.md`に記載。

### リッチメニューの紐付け（A：コピーの準備まで）

- `scripts/richmenu_activation.mjs prepare`のテスト12件成功。確認内容: 元のプロジェクトが変わらない、コピーにだけ`activations:`を追記、既存の`activations:`を拒否、プレースホルダーや不正なID・列名・名前を拒否、プロジェクトの外に出力、symlinkを拒否、dry-runのコマンドに`-y`が含まれない、スクリプトが`tdx`やネットワークを呼ばない。
- `tdx connection list`（読み取り）で、LINE Messaging接続の存在を確認。実際に使用する接続は利用者が選択する。実環境の接続名・利用者情報は配布物に含めない。
- `tdx connection schema line_messaging --json`（読み取り）と`tdx sg push --help`（`--dry-run`あり）を確認。
- アクティベーションの書き方（`activations:`の下の`name` / `connection` / `columns` / `connector_config`）は、公式コマンドのドキュメントで確認。

### 途中で見つかって修正した不具合

- メッセージのデザインに`richMenu`が無いと、planが`INVALID_SCHEMA`で止まった。キャンペーン用のデザインでは不要なため、リッチメニューの検査はリッチメニューの場合だけに限定した（回帰テストを追加）。

## 確認していないこと（成功と報告しない）

- リッチメニューの`tdx sg push --dry-run`（実際のセグメントと接続で）。利用者から、親セグメント名・子セグメント名・LINE接続名・本物のリッチメニューID・LINEユーザーIDの列名を受け取ってから行う。
- `columns`による`line_uid`の対応づけ、`schedule`の要否、`rich_menu`ターゲットの受け付け（dry-runで確かめる）。
- pushした後、アクティベーションがいつ実行されるか（ドキュメントに記載なし）。

- Engageへの`campaign push --dry-run`、同名確認、`push --yes`、`show`の実行。いずれも実環境に対して行っていない。
- `line-imagemap-image upload`による実画像のアップロード（baseUrlは合成値）。
- LINE APIでのFlex・imagemapの受付、表示、各クライアントでの描画。
- Engageのプレビュー、Liquidの展開、差し込み列の出力マッピング。
- Treasure AI Studioでの配置とiframeの保存・再開（実機）。
- リッチメニューの作成・画像適用・alias・紐付け（未実施。本番の紐付けは別工程・別承認）。
- キャンペーンの起動、配信、テスト送信（このSkillでは行わない）。

## 次に必要な確認

1. Flexを含むキャンペーンは、tdxのバージョン更新後に`campaign validate`を再実行する。通らなければ、Engage画面での手動貼付を続ける。
2. テストのキャンペーン（本番ではないもの）で、`--dry-run`の表示を確認してから`push`する。
3. イメージマップの実画像は、承認を得た1枚だけで試す。

## リリース判断

**ローカルで作成・検査・出力までを行う版。** キャンペーンの下書き登録は、承認後に手順どおり行う。起動・配信・リッチメニューの本番紐付けは自動化していない。
