# リッチメニュー・タブ切り替え

メッセージのFlexとリッチメニューは別物。Engage Studioにリッチメニューデザインを登録する機能があると説明しない。LINE側でメニューと画像・aliasを準備し、LINE Messagingコネクタのアクティベーションで対象者への紐付けを行う。エディタのタブ切り替えはローカルプレビューのみ。

## 編集モード

- **グリッド**: 画像全体を行×列に等分し、各マスに動作を設定する。
- **グリッド＋タブ**: 上部にタブ帯、その下を行×列に分割する。タブ帯は同数の横マス。各画像に全タブの見た目を描き込む。タブごとにメニュー定義・画像を持つ。
- メニュー画像は背景。エディタ上の番号・点線・選択色・タブラベルのオーバーレイを、配信用画像に焼き込んだと説明しない。
- 幅／高さを画像の実寸と揃え、端数は最終マスまで整数で埋める。座標はLINE画像のpx基準。CSS表示の幅ではない。
- **大きさは線で決める**。プレビュー（クリック、またはモーダル）で白い線をドラッグすると、線の両側の領域だけが連動して大きさが変わる。全体の大きさは変わらない。対象は、列の境界、行の境界、タブの境界、タブ領域の下端（タブ高さ）。矢印キーでも動かせる（1px、Shiftで10px）。
- 線の位置は`colWidths`・`rowHeights`・`tabWidths`（整数の配列、合計がそれぞれ画像の幅・本体の高さ）で保存する。未設定なら等分。行・列の数を変えると等分に戻る。
- **隙間（`gap`、0〜60px）**: 領域どうしの境界に、両側それぞれ`gap/2`の余白を入れる。画像の外枠には入れない。タップ領域は重ならないため、隙間はタップ範囲を狭めるだけ。
- 各領域は最小40px（幅・高さとも）。これより小さくなると出力前にエラーになる。
- 領域は画像内に収める。**タブ数＋行×列数で最大20領域**。タブを増やせば使えるマス数は減る。
- `grid-tabs`は複数のLINEリッチメニューを切り替える方式。Flexメッセージの中に永続タブを作る機能ではない。

## 画像・定義の条件

- サイズ: 幅800〜2500px、高さ250px以上、横÷縦が1.45以上。2500×1686／2500×843はよく使う例で、唯一の有効サイズではない。
- 形式: JPEG / PNG、1MB以下。DAM受付とLINE受付の条件は別。画像実寸とJSON sizeの一致を確認する。
- 名前は300文字まで、chatBarTextは14文字まで。ローカルエディタで上限内でも実際のLINE検証を通す。
- create定義は`size, selected, name, chatBarText, areas`。`richMenuId`はLINEで作成した後の戻り値で、create JSONに入れない。
- 画像URLはcreate定義に入れず、画像マニフェストに保持する。LINEの画像適用はURLをcreate APIへ渡すだけの処理ではなく、画像バイナリのアップロードが必要。
- 既存メニューの画像は差し替え不可。新しいメニューと画像で準備する。既存メニューの削除や自動移行をしない。

## 動作

グリッドのフォームはuri / message / postback / richmenuswitchをサポートする。uriはHTTPS URL、messageは送信文、postbackはdataと必要な受信側を確認する。postbackがあるだけでバックエンド処理が動くとは限らない。

タブ帯には次のactionを生成する。labelは任意だが、アクセシビリティのため短いラベルを推奨する。

```json
{"type":"richmenuswitch","richMenuAliasId":"menu-b","data":"tab=menu-b"}
```

alias IDは32文字以内の小文字英数・`_`・`-`、同じチャネル内で一意。dataは必須で300文字以内。richmenuswitchは**リッチメニュー専用**で、FlexやQuick Replyでは使わない。

## LINE側の準備（管理者が行う。このSkillでは実行しない）

1. A/Bなど全タブのメニュー定義を作る。切替先はalias参照にしておく。
2. 各メニューを作成し、戻り値の本物の`richMenuId`を記録する。
3. 各メニューに対応する画像を適用する。
4. `richMenuAliasId` → `richMenuId`を解決してaliasを作成し、読み取りで照合する。

APIの定義操作は`api.line.me`、画像アップロードは`api-data.line.me`。チャネルアクセストークンをJSON／HTML／作業フォルダ／チャットに埋め込まない。aliasの付け替えが即時に既存ユーザーを再リンクすると保証しない。キャッシュや反映遅延を考慮する。

tdxには、リッチメニューを作成する公式コマンドがドキュメント上ない（`tdx connection`は`list` / `show` / `types` / `schema` / `settings`のみ）。したがって、本物の`richMenuId`はLINE側で用意する必要がある。

## TDへの紐付け（A：準備とdry-runまで。送信はしない）

根拠: `tdx connection schema line_messaging --json`（読み取り確認済み）と、公式のアクティベーション例（`activations:`の下に`name` / `connection` / `columns` / `connector_config`）。

**未確認（dry-runで確かめる）**: `columns`で`line_uid`へどう対応づけるか、`schedule`が必須かどうか、`rich_menu`ターゲットの書き方が`activations`の中で受け付けられるか、pushした後いつ実行されるか。

### 手順

1. **接続を確認（読み取り）**: `tdx connection list`で`line_messaging`の接続名を見つける。複数あるときは、利用者が使う接続を指定する。接続名は推測しない。
2. **対象セグメントを確認（読み取り）**: 親セグメント名と子セグメント名を利用者に指定してもらう。`tdx sg use "<親>"`、`tdx sg pull "<親>"`で、作業フォルダに読み取り用のプロジェクトを作る。
3. **コピーを作る（ローカル・外部通信なし）**:
   ```bash
   node "$SKILL_DIR/scripts/richmenu_activation.mjs" prepare \
     --project "<pullしたプロジェクトの絶対パス>" \
     --segment-file "segments/<親>/<子>.yml" \
     --out "<新しい空のフォルダ（プロジェクトの外）>" \
     --connection "<LINE接続名>" \
     --rich-menu-id "<LINEで作成済みの初期メニューID>" \
     --line-uid-column "<LINEユーザーIDを持つセグメント列>" \
     --activation-name "<アクティベーション名>"
   ```
   - 元のプロジェクトは変更しない。コピーにだけ`activations:`を追記する。
   - 既に`activations:`があるセグメント、プレースホルダーのID、記号を含むIDは拒否される。
   - 出力の`dry_run_command`の`tdx sg push --dry-run`だけを実行する。
4. **dry-run（コピーで実行）**:
   ```bash
   cd "<out>" && tdx sg push --dry-run "segments/<親>/<子>.yml"
   ```
   **`-y`や`--yes`は付けない。** 本番の`push`は、このSkillでは行わない。
5. **結果を報告**: 通ったか、エラーの内容、`columns`・`schedule`・`target`がどう解釈されたか。未確認の項目は未確認と書く。
6. **ここで止める**: 本番のpushは、対象人数・紐付けの影響（全ユーザー対象・解除の即時性）・いつ実行されるかを示したうえで、利用者が別途承認した場合だけ行う。

### 注意

- 紐付けは、そのセグメントの**全員**に影響する。解除（`rich_menu_action: unlink`）も別の承認が必要。
- `rich_menu_id`が存在しない・同じチャネルでない・画像が未適用の場合、紐付けは成功しない可能性がある。
- スキーマには`use_rich_menu_id: false`での`rich_menu_name / rich_menu_config / rich_menu_image`（新規作成モード）もあるが、このSkillでは採用しない。
- Engage配信で使うLINE OA Streaming Exportと、ここで使うLINE Messaging Exportは別。混同しない。
- `tdx wf run`やJourney resumeで紐付けを実行しない。

## 出典

- [Engage / rich-menu switching](https://docs.treasure.ai/products/marketing-cloud/engage-studio/channels/line/line-rich-menu-switching)
- [LINE Messaging Export Integration](https://docs.treasure.ai/int/line-messaging-export-integration)
- [tdx: connection / segment コマンド](https://tdx.treasure.ai/commands/connection.html)
- [LINE rich menu object](https://developers.line.biz/ja/reference/messaging-api/#rich-menu-object)
- [LINE tabs tutorial](https://developers.line.biz/ja/docs/messaging-api/switch-rich-menus/)
- [LINE richmenuswitch](https://developers.line.biz/ja/reference/messaging-api/#richmenu-switch-action)
