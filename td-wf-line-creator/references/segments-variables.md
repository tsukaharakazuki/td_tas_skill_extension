# 送信対象（セグメント）と差し込み変数

送信対象は、`line_uid`列（と差し込みに使う列）を返す**1文のSELECT**。WFの`+audience`が実行し、`lw_aud_<creativeId>_<mode>`に保存してからPythonが読む。

## A. Audience Studioのセグメントを使う

1. **名前で確認する**: 親セグメント名、フォルダ、セグメント名を聞く。コンソールのURLやIDだけで親セグメントを推測しない。分からなければ`tdx ps list`・`tdx sg list`の結果から本人に選んでもらう。
2. **SQLを取得（読み取り）**:
   ```bash
   tdx sg use "<親セグメント名>"
   tdx sg sql "<フォルダ>/<セグメント名>" > "$CASE_DIR/source/segment_<名前>.sql"
   ```
   `tdx sg use`はセグメント操作の対象を選ぶだけで、tdxのprofileは変えない。
3. **送信対象SQLにする**（ローカル）:
   ```bash
   python3 -I "$WFP" segment-sql --project-dir "$PROJ" \
     --segment-sql "$CASE_DIR/source/segment_<名前>.sql" --segment-name "<フォルダ>/<セグメント名>" \
     --variables "first_name,rank" --out "$CASE_DIR/source/audience_prod.sql"
   ```
   セグメントのSQLを`WITH seg AS (...)`で包み、`customers`と`key_column`で結合して`line_uid`と変数の列を取り出す。LINE UIDがNULLの人は除く。
4. **読み取りで確認**: `SELECT COUNT(*)`、`COUNT(DISTINCT line_uid)`、変数列のNULL件数、`LIMIT 10`。UIDはマスクして報告する。
5. セグメントの条件を変えたら、SQLを取り直して`add-creative --update --audience-sql`で入れ替える。SQLはpush時点の内容で固定され、Audience Studioの変更は自動では反映されない。

## B. Audience Studioを使わない

条件を聞き取り、SQLを作る。テーブルと列は`tdx describe`で確かめる。

```sql
-- 例: 直近90日に購入があり、LINE連携済みの会員
SELECT DISTINCT
  CAST(m.line_user_id AS VARCHAR) AS line_uid,
  m.first_name
FROM crm.members m
JOIN crm.orders o ON o.member_id = m.member_id
WHERE TD_INTERVAL(o.time, '-90d', 'JST')
  AND m.line_user_id IS NOT NULL
```

- 出力列名は`line_uid`が必須。変数は列名そのまま。`trk_id`は予約語なので出さない。
- 1文だけ（`;`で区切らない）。`TD_INTERVAL`などで期間を絞る。
- 件数とNULL率を読み取りで確認してから使う。

## テスト送信先

- 担当者に、テストに使うLINE UID（`U`＋32桁の16進）を1〜20件聞く。LINE公式アカウントを友だち追加済みの、社内の端末に限る。
- `$CASE_DIR/source/test_recipients.json`へ`{"line_uids": ["U…"]}`で保存し、`add-creative --test-recipients`で入れる。
- `audience_test.sql`は自動で作られる。プロファイルの取得元が設定されていれば、テストUIDの変数もそこから取る（無ければ既定値）。テスト用UIDがプロファイルに無いときは、差し込みが既定値になることを伝える。

## 差し込み変数

エディタの文字欄に`{{ profile.<列名> }}`、または既定値付きの`{{ profile.<列名> | default: "お客様" }}`を書く（エディタの「変数」パレットから入れられる）。

- 使える列: プロファイルの取得元（`customers`など）で`tdx describe`した列のうち、送信対象SQLで出力した列。エディタの`design.variables`に一覧を入れておくと、パレットに出る。
- 予約語: `line_uid`、`trk_id`（LINE UIDを本文やURLに出さない）。
- 値が空・NULLのとき: 既定値。既定値も無ければ空文字。
- URLの欄: 値はURLエンコードして入る。欄全体を変数にするときは、値が`https://`で始まらないと送信前に停止する。
- textV2: 値に含まれる`{` `}`はエスケープされ、LINE絵文字の置換と衝突しない。
- Liquidの`{% if %}`などの制御は使えない（Engageの機能のため）。条件で文面を変えたいときは、セグメントを分けて別のクリエイティブにする。
- 変数またはマッピングKEYがあると1人ずつpushになり、multicastより時間がかかる（並列数は`creative.json`の`max_workers`）。
