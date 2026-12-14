# データ候補の調べ方

## 用語と最小権限

DBは保管場所、TBLは一覧表、カラムは項目、キーは照合する目印です。
現在の接続で見えるmetadataだけを読みます。全社の全表が見えたとは断定しません。
列名だけの候補は「仮説」。同じ `customer_id` という名前でも同じ番号体系とは限りません。

## metadataの読み取り

1. 利用可能な認証済みツール/tdxを確認する。profile/siteは切り替えない。
2. `tdx --help` / `tdx query --help` で現在の構文、JSON出力と件数制限を確認する。
3. `queries/metadata_probe.sql` を使い、標準列が存在するか確認する。
4. `queries/tables.sql`、`queries/columns_page.sql` の順でDB別に取得する。

例（CLI構文は実環境で確認してから使用）:

```bash
tdx query --database information_schema -f "$SKILL_DIR/queries/metadata_probe.sql" --limit 5
```

`SELECT *`でschemaを推測せず、存在確認できた列を明示する。
標準の `table_schema/table_name/column_name/data_type/ordinal_position` を使い、独自のrecord_count/size/last_import列があると決めつけない。
件数・容量・更新日時は別metadataで確認するまで「不明」。time最大値を最終取込完了日時と呼ばない。

### ページと完全性

- CLIの既定40行とSQLのLIMITは別。SQLが1000行でも表示が40行なら全件取得ではない。
- metadataは1ページ1000行を上限とし、DB別に `(table_name,column_name)` のkeysetで続ける。
- 1000行に達したら必ず次ページを確認する。行数・末尾キー・DB/TBL数・取得日時をログに残す。
- DB一覧自体の件数制限も調べる。同時更新中のmetadataはsnapshotでないことを注記する。
- 任意のDB名/カーソルを無検証でSQLへ連結しない。標準生成器は小文字英数_の識別子に限定する。特殊名は自動変換せず手動設計へ。

取得したJSONは実際のCLI envelopeを確認し、**行objectの配列だけ**を保存する。raw array以外は生成器が拒否する。

```bash
python3 -I "$SKILL_DIR/scripts/discover.py" --columns "$CASE/columns.json" --output-dir "$CASE/candidates-v1"
```

`candidates.json/csv`のスコアは**列名の優先表示**であり、本人性・品質・用途適合性の点数ではない。上位3表までを初回サンプル候補にする。候補をそのまま本番の統合キーに採用しない。

## SQLサンプル

- 初回は原則、直近1日等の狭い `time >= start AND time < end` と必要列に絞る。期間/予算が不明なら先に確認する。
- 1表あたり表示20行、最大100行。生成器はNULLか文字数だけを返すため、実ID/PIIが返らない。
- 実例が必要なら、SQL内で完全に架空の形へ置換する。部分マスクやハッシュでも再識別リスクは残るため、安易に値を渡さない。
- timeが無い、権限が無い、PII maskingが掛かっていて品質を判断できない場合は、値を回避して取得しようとせず不明と記録する。
- `LIMIT`は全表スキャンを防ぐ保証ではない。時間パーティションと対象表規模を確認する。

## キー品質・照合の診断

生成後の `discovery/profile_*.sql` は、各sourceの期間内から最大10000行を先に選び、その範囲のsampled_rows、整形後のfilled/distinct、整形前raw_distinctを返す。
`raw_distinct > distinct`には無効値除外と正規化衝突の両方が含まれる。差を直ちに「重複顧客」と呼ばず、追加の値を返さない集計で原因を分ける。
順序を固定しないLIMITのため、同じSQLでもサンプルが同じとは限らず、代表性も保証しない。

`overlap_<left>_<right>_<key>.sql` は両側最大10000行、同一キーの同一正規化で集約して、重なる異なりキー数、多対多キー数、通常JOINした場合の潜在行数を返す。
ID値そのものは返さない。潜在JOIN行数はID Unificationの出力件数ではない。
同じ会員IDが行動ログに何度も出ることは正常な場合があり、重複行数だけで使えないと判断しない。

**全期間/全件の充足率・照合率・巨大クラスタ診断は別途範囲/費用の承認後**。サンプルで問題が見えなくても全体の安全性を保証しない。

## 証跡

案件フォルダへ、SQL、対象DB/TBL/列、期間、実行日時、job ID、返却行数、ページ不足、成功/失敗/未実行を保存する。
Excelのquality_evidenceには集計値と根拠だけを記録し、サンプルと母集団を明示する。未取得はnull（表示は不明）にする。

生成WFの対象期間は設計上の全対象です。サンプルの1日を本番の対象期間へそのまま流用しない。
会員一覧の最新snapshotと行動の過去期間は異なるため、source別に期間を決める。
