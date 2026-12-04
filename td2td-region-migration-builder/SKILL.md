---
name: td2td-region-migration-builder
description: Use when the user wants to migrate Treasure Data tables from US to Tokyo with a pre-created TD2TD Data Exchange connection. Supports リージョン移行, USからTokyoへ引っ越し, TD2TD移行, 候補テーブルとLast Import確認, Hive全件転送, 1000タスク対策の独立バッチ分割, td2td_result_log and safe recovery. Does not migrate all account configurations or execute transfers without approval.
---

# TD2TD Region Migration Builder

US (`us01`) → Tokyo (`jp01`) の**テーブルデータ**移行を支援する。事前作成済みData Exchange / TD2TD Authenticationを使い、候補選定→顧客設定→独立バッチ生成→パイロット→移行→検証を案内する。環境丸ごとの移行や増分同期とは区別する。

## 配布物

このSkillの`assets/template/`が自己完結したWFテンプレート。外部リポジトリを取得しなくても使える。
まず`assets/template/README.md`を読み、該当フェーズのreferencesだけ追加で読む。
顧客の設定・取得メタデータ・実行結果は**Skillフォルダではなく顧客の作業フォルダ**に保存する。

## 安全境界

- Treasure Workの現在のprofile/site/アカウントをAIが切り替えたり上書きしない。`--profile`やsite指定で迂回しない。
- 認証切れはSettings → Add Account / Re-authenticateへ案内する。キーをチャットで要求しない。
- source USが現在の接続先であると確認できなければ読み取りも止める。
- データ転送、ログ書込、push、削除、上書き、retry、schedule変更は事前に対象と影響を示して承認を得る。
- `tdx wf run`は先に`--dry-run`。バッチごとの送信先・テーブル数・レコード規模・appendを説明し、明示承認後だけ本実行する。
- 全バッチの包括実行を勝手に行わない。日次scheduleやキャンペーン送信を追加しない。
- ソース読み取りも費用を伴う。メタデータ取得を優先し、全候補のCOUNTやMAX(time)を勝手に実行しない。
- ローカルの設定生成・静的検証と、TD実機での成功を区別して報告する。

## 1. 必要な入力を確認する

提供済みの事項は再質問せず、不足分だけまとめて尋ねる。

1. 移行元US・移行先TokyoのAccount ID、現在の接続が元USである確認。
2. **US側で事前作成済みのTD2TD Authentication名**。キーそのものは不要。
3. AuthenticationのAPI HostnameがTokyo `api.treasuredata.co.jp`であり、正しい宛先アカウントのキーが登録済みか、顧客自身に確認してもらう。
   クロスリージョンではAPI Hostnameが必要。先のIP制限には元USの送信IP許可も必要となる。
4. 対象DB/TBL（未定なら次の候補提案へ）。先の名前は標準で元と同名とし、変えたい場合のみ確認する。
5. USの管理ログDB、先DBの事前作成・権限、先テーブルが新規または空であること。
6. 元表の更新・取込・TTL削除などを停止する時間帯。COUNTとexportは別ジョブなので、変化する表の整合性は保証できない。

接続名だけで宛先の正しさを証明したと扱わない。現在の接続がTokyoならユーザーにUS用のTreasure Work環境を選択してもらい、AIがprofileを切り替えない。

## 2. 対象未指定ならinformation_schemaから候補を提案する

`assets/template/references/metadata.md`を読む。

1. Trinoで`queries/discovery/metadata_probe.sql`を読み取り実行し、実フィールドを見る。
2. `queries/discovery/tables.sql`でアクセス可能な候補を収集する。CLIの40行既定制限に注意し、保存件数が上限に達したらDB別に取得して全件性を照合する。
3. `scripts/build_inventory.py inspect`でフィールドを確認し、明示的なfield-mapを作る。
4. `record_count`等の独自information_schema列は存在を推測しない。不足時は`tdx tables --database DB --json`等の読み取りメタデータを実フィールド確認後に補完する。
5. `scripts/build_inventory.py build`でCSV/JSONを生成する。必要なら`--supplement`でAPI由来の正規化メタデータをDB/TBLキー突合で補う。
6. **Last Import (JST)とその意味・根拠を各テーブルに併記する**。
   TD画面のLast Importは`time`列の最大値で、実際の最終取込完了日時ではない。
   `updated_at`/`counter_updated_at`を勝手に代用しない。取得不能は不明、0件は0件と区別する。
7. 一時表・バックアップ表・中間表は除外候補として理由を示すが、自動で不要と判断しない。
8. 候補表・概算容量・Last Import・推奨を提示し、ユーザーの対象選択を待つ。対象未指定を「全表移行の承認」と解釈しない。

対象が指定済みでも存在・権限・schema・time列・危険な型・0件表を確認する。
管理DBの`td2td_result_log`自身は移行対象から外す。

### 候補の提示形式

| 元DB | 元TBL | 概算件数 | 推定容量 | Last Import (JST) | 意味/根拠 | 推奨/理由 |
|---|---|---:|---:|---|---|---|

加えて、アクセス権外の表は列挙できないこと、実際の取込日時は別項目で不明になり得ることを明記する。

## 3. 顧客設定と独立バッチを生成する

1. `assets/template/config/plan.example.json`を顧客作業フォルダへコピーし、承認された対象だけ入れる。
2. `migration_id`を移行単位で一意にし、接続名、Account ID、US管理DB、元先DB/TBLを確定する。
3. `transfer_enabled`と3つの確認フラグは初期falseを維持する。フラグ変更は実行承認の代わりではない。
4. Skill内の生成スクリプトを、出力先を新規顧客フォルダとして実行する。

```bash
python3 -I <SKILL_DIR>/assets/template/scripts/generate_batches.py --plan <CUSTOMER_DIR>/customer-plan.json --output-dir <CUSTOMER_DIR>/migration-001 --batch-size 25 --project customer_region_migration
```

- 生成先は新規ディレクトリのみ。既存ファイル・古いbatch設定を上書きしない。
- 標準**25表/バッチ**、最大33表。`100 + 24 × 表数 <= 900 < 1000`の保守的見積り。
- **1,000タスク上限はattempt全体**。DBごとでなく表数で分割する。
- バッチごとに`config/batches/batch_NNN.yml`と`migration_batch_NNN.dig`を作り、別々のrun/sessionにする。
- 親WFから`call>`で全バッチを繋がない。ループを分けるだけでも同一attemptの上限は解消しない。
- `batch_manifest.json`と`RUNBOOK.md`を提示し、回数・件数・推定タスク数を説明する。
- `tdx.json`にはworkflow_projectのみ。profile/siteや認証情報を入れない。
- configで制御し、`--param` / `-p`で`_export`を上書きする設計にしない。
- SQLは別ファイルのまま。データCOUNT・転送・ログのengineはHive、メタデータだけTrino。
- timeを含めた全件コピーとし、勝手な期間条件で一部データを落とさない。

## 4. パイロット→デプロイ→各バッチの実行

1. まず小さい1表だけの新規パイロット設定を作る。元/先の停止・空表・型/権限を確認する。
2. 前提を確認後、configの確認フラグとtransfer_enabledをtrueにする。実行設定の内容を提示する。
3. Pythonテスト、YAML構文をローカル検証する。静的検証だけでHive成功や1000 task実機適合を保証しない。
4. push前にprojectと差分を示し承認を得る。`tdx wf push --dry-run`は差分previewである。
5. 各バッチで`tdx wf run <project>.<workflow> --dry-run`を先に行う。
6. 以下を文章で提示して実行の明示承認を待つ:
   - US/TokyoのAccount ID、Authentication名、元→先のDB/TBL一覧。
   - 表数、元件数とその根拠（メタデータ概算/承認済みCOUNT/不明）、容量、appendであること。
   - US管理DBへのログ追記、元COUNT+exportの読み取り費用、先のデータ増加。
   - 同じmigration_idの実行中sessionがなく、排他運用中であること。
7. 本実行後、source count・export job output count・job ID・エラーを確認し、Tokyo側の件数/型/timeを照合する。
8. パイロットで確認した表を本番計画に再び含める場合は、同じmigration_id/transfer_keyでスキップされる構成にする。
   別IDにしたなら既送信の表を除外し、二重送信しない。
9. 次バッチも別のrunと承認を経る。自動連続起動・無断retryをしない。

## 5. 完了ログと復旧

`assets/template/references/recovery.md`を読む。

- ログはUS管理DBの`td2td_result_log`。BATCH_OPENED→STARTED→EXPORT_SUCCEEDEDを追記する。
- 元/先region・Account・DB/TBL、source_record_count、export_record_count、export_job_id、completed_at/JST、session/attemptを残す。
- source_record_countは送信前COUNT、export_record_countはTDジョブ出力件数であり、どちらも先の独立検証件数ではない。
- 完了時刻には処理時刻を使う。論理session_timeを流用しない。
- 元COUNTとexport job出力件数を比較する。不一致はEXPORT_COUNT_MISMATCH、STARTED欠落/重複や完了ログ未可視も停止する。
- 成功済みはスキップ、STARTEDが残り成功なしなら自動停止する。
- appendとログは非原子的。exactly-onceや分散排他を保証しない。ログの可視化遅延も考慮する。
- 送信後ログだけ失敗した場合は、先とjob履歴を確認して承認済みのEXPORT_CONFIRMED追記を検討する。
  盲目的にsend_dataを再実行しない。
- 一部着地/不明は調査して止める。削除・overwriteやログリセットは自動で行わない。
- 確認済み再送対象だけを新migration_idに絞る。成功済み表を丸ごと新IDで再送しない。
- 最後にTokyo側でCOUNT、time、NULL、型、主キー重複、必要な集計/サンプルを検証する。
  **export成功だけで「移行完了」と言わない**。

## 回答形式

1. **現状** — 候補選定 / 設定生成 / 静的検証済 / 実行待ち / 先検証済。
2. **スコープ** — 元先、対象DB/TBL、Last Importの意味、件数根拠。
3. **生成物** — 顧客設定、独立バッチ数・表数・タスク見積り、手順書の場所。
4. **検証** — 実施結果、未実施、ログ上のexport成功と先検証の違い。
5. **次の操作** — 必要な確認または明示承認を1つ示す。

## 例

**入力**: 「USからTokyoへ。対象DBはまだ決めていない。認証はtd2td_tokyo」

**対応**: 元/先Accountと接続先を確認し、information_schemaから候補を作る。Last Importはtime最大値相当と明記し、必要なメタデータを補って対象選択を求める。転送はしない。

**入力**: 「1,200テーブルを移したい」

**対応**: 標準25表で48バッチを新規フォルダに生成。1親WFには繋げず独立runにする。まず1表でpilotし、各バッチごとの承認後に実行する。

**入力**: 「途中で失敗したので全部もう一度」

**対応**: 成功・STARTED未解決・未着手を分類する。全件再送せず、先とjob履歴の照合を優先し、承認済みの復旧案を提示する。
