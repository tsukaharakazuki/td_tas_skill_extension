# 設計JSONとExcel / Googleスプレッドシート

## 正本と保存先

- 正本は `plan.json`。Excel・Sheets・API previewを**同じJSON**から作る。手作業で別のAPI payloadを作らない。
- 顧客別ファイルはSkill／公開リポジトリの外の `$WORKSPACE_ROOT/pbp-cases/<案件名>-<YYYYMMDD>/` へ保存する。APIキーや接続秘密値を一切入れない。AI Studioでは対象work folder内だけで実行する。環境差は `references/studio-runtime.md` を参照する。
- 既存Excelを再利用しても、以前のYやチェックを無条件に現在の許可へ変換しない。旧FullとPBP Fullの範囲、新しい機能、PIIを再確認する。
- `examples/sample-plan.json` は架空のドラフト。ID、タグ、確認状態、承認をそのまま実行に使わない。

## JSONのトップレベル

| キー | 型・内容 |
|---|---|
| schema_version | 整数 `1` |
| title / created_at | タイトル／ISO日付文字列 |
| target | region, account_id, environment, evidence |
| status | `draft` または `reviewed`。設計レビュー済みは実機確認済みではない |
| open_questions | 未決事項の文字列配列。1件でもあればAPI不可 |
| roles | 利用者タイプ別の新規ポリシー定義 |
| resources | 正式ID・名称と照合根拠の一覧 |
| tests | 許可と拒否の受入試験。未実施を正直に保持 |
| notes | 任意の設計メモ文字列配列 |

`target`:
```json
{"region":"ap01","account_id":"123456789","environment":"sandbox","evidence":"管理者がConsoleの対象アカウントで確認。確認日と確認経路を記録する"}
```
[公式Treasure Console URLs](https://docs.treasure.ai/apis/endpoints/endpoints#treasure-console-urls)に従い、日本は `ap01` または `co.jp`。設計JSONでは `ap01` を基本とし、公式別名 `co.jp` も同じ固定APIホストとして受け付ける。`jp01` は公式一覧にないため受け付けない。`us01`・`eu01`・`ap02`にも対応。標準/v5のConsole URLとAPIホストの対応は `assets/regions.json` を参照し、Console URLの文字置換でAPIホストを推測しない。その他のsiteは未検証としてAPIを止める。アカウントIDは正の数値文字列。環境は `sandbox` / `production`。

## role

| キー | 内容 |
|---|---|
| key | 小文字英数・ハイフン・アンダースコアの識別子 |
| name | 新規ポリシー名。重複不可。承認後の変更には再承認が必要 |
| user_type | restricted / administrator / owner。API作成支援はrestricted向け設計のみ |
| description / use_case | 説明と、日本語の業務ユースケース |
| permissions | 正式API resource名をキー、operationとselectorを含む配列を値にする |
| column_permissions | 任意。省略＝column PATCHをしない。空配列＝空配列を明示的にPATCH。混同しない |
| reviewed_categories | 実際に確認を終えた分野。不要な分野も回答を得てから記録 |
| requirements | できること・できなくすること・分野別の不要理由・同意や利用目的等 |
| risks | 既定値・他権限との合成・持ち出し等のリスク説明 |
| risk_acknowledgements | 説明をして利用者が確認した `Resource.operation` の配列。API実行承認とは別 |
| manual_steps | UIでしか設定できない条件、API表現不明等。残っていれば自動作成を止める |
| assignments | 割当案。API作成では参照されても**割り当てない** |

全7分野は `database, workflow, authentication, audience, column, llm, additional`。

`permissions`のキー・operationは `assets/permission-spec.json` が基準。未知のキーを追加して通さない。UIのNoneを `operation:none` にしない。UI表現との1対1対応が不明ならmanual_stepsに残す。

### scopeの取り違えを防ぐ

- DBのQuery/Edit/ImportとAuthenticationのuse_limitedは `ids:"1,2"`。配列やDB名ではない。
- WorkflowProjectLevelは `name`、Journeyは `audience_id`、LlmProjectは `project_id`。
- MasterSegmentColumnの `column_identifiers` は実在確認済みの正式identifierを使う。例から未知の形式を組み立てない。
- column_permissionsのDB scopeは `{"type":"db","names":["analytics_mart"]}`。ここだけはIDではなく**DB名**。
- Global権限にselectorを付けて限定できると考えない。validatorはDatabases.manage等の不要なselectorを拒否する。
- MasterSegmentAllColumnsの通常Blockedは現行schemaとの表現差がある。migration-purpose値を代用しない。本ツールはその値を拒否する。
- 特殊な空タグルールはドラフトでは保存可能だが、意味を誤ると広い許可になるため、本実装のAPI作成では止める。必要なら管理者と別途手動設計する。

### resources

```json
{"kind":"database","id":"1001","name":"analytics_mart","verified":true,"evidence":"現在のアカウントで管理者が正式IDと名前をread-only確認した経路・日時"}
```
kindは `database`, `workflow`, `authentication`, `audience`, `folder`, `llm_project`, `column_tag`, `audience_column` 等。workflowは正式project名をnameへ、tagは正式タグ文字列をidへ、audience_columnは正式identifierをidへ記録する。

`verified:true`は確認できた場合のみ設定。Studioでは既存のログイン済みAdmin接続からread-onlyで確認し、キー発行や既知情報の再入力を要求しない。clientはアカウントをライブ確認するが、全対象resourceのIDを自動再解決しない。証拠は**事前のread-only棚卸し記録**。この区別を利用者に伝える。

### assignments（割当案）

```json
{"user_id":"123","email":"","existing_policies":["既存ポリシー名"],"notes":"ユーザー種別・直接権限・祖先フォルダ等も別途確認"}
```
個人情報は必要最小限とし、公開Skillに入れない。実効権限を確認していなければnotesに未確認と明記する。

### tests

```json
{"role":"analyst","scenario":"許可DBの承認済み列をクエリできる","expected":"allow","actual":"not_run","evidence":""}
```
expectedはallow/deny、actualはnot_run/pass/fail。各roleに少なくとも正例と負例を1件ずつ。未割当作成時はnot_runが自然。GETで設定が一致しただけでpassにしない。failが残るとAPIを止める。

## Excelの11タブ

1. はじめに：対象環境、状態、凡例、JSONのSHA-256、注意事項
2. 権限マトリクス：旧テンプレート型の**設定項目×利用者タイプ**。現行API定義の全operationを比較
3. ユースケース：要望、できるようにする業務、留意点
4. 対象リソース：ID・名称・確認根拠
5. カラム制御：タグ、except、hash、DBスコープ
6. 利用者割当案：ユーザーと既存ポリシー、未割当の表示
7. 確認・未決事項：全分野の確認状況、リスクと確認記録、手動対応
8. 受入テスト：許可／拒否の期待と実測を分離
9. API設定案：同じJSONから出した設定値（実行なし）
10. 変更履歴：設計版・SHA-256。適用履歴は別receiptが正本
11. 出典：公式資料・同梱資料へのポインター

入力を数式として解釈しないinlineStrで出力する。マクロ・外部接続・APIキーを含まない。長いJSONはAPI設定案タブにも記載し、Excel上で省略される場合は正本JSONを併せて渡す。

```bash
python3 -I "$SKILL_DIR/scripts/export_workbook.py" \
  --plan "$CASE_DIR/plan.json" --output "$CASE_DIR/pbp-design-v1.xlsx" \
  --sheets-json "$CASE_DIR/pbp-sheets-v1.json"
```

`SKILL_DIR`はこのSkillの所在、`CASE_DIR`は案件の保存先。実際の絶対パスで設定する。引数は常に引用する。出力先は新規のファイル名のみ許可。上書きしない。`--check-ready`を付けるとAPI作成と同等の事前設計チェックも行う。追加ライブラリは不要。

## Googleスプレッドシートを希望された場合

1. 同じJSONからExcelと `--sheets-json` を生成する。ローカルExcelは標準成果物として残す。
2. 新規作成か既存への更新か、保存先・閲覧対象を確認。既存の参考シートへは書き込まない。
3. 新規ならtitleと11タブ、書き込み範囲、顧客情報を含むことを説明し、保存先がユーザーの依頼に含まれていなければ承認を得る。
4. **実行先で使える**Google Sheets連携のschemaを取得し、新規spreadsheet → 必要タブ作成 → 範囲更新の順で同じvaluesを**RAW**で書く。Treasure WorkのMCP名は例でありAI Studioでは同名を前提にしない。USER_ENTEREDだと式注入になるため使わない。
5. 既存なら先に全対象範囲をreadして、前後差分・上書き範囲を明示し、個別承認後にのみ更新する。
6. 書き込み後に主要ヘッダー・行数・ポリシー名・設計SHAをread-backし、URLを渡す。公開リンク化や共有範囲の変更はしない。
7. Google未接続なら、Treasure WorkではSettings → Connectors、AI Studioでは実行先のGoogle接続設定を案内。利用可能な連携がない場合や権限不足時は管理者確認を促し、XLSXを代替として渡す。保存先や共有範囲は環境ごとに確認し、固定しない。

Sheetsの編集も正本JSONへ逆同期されない。変更は対話でJSONに反映し、再出力・再承認する。
