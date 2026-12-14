# 設計JSONと納品物

利用者にJSON編集を依頼しない。AIが対話の合意をJSONへ反映し、日本語の表で確認する。
`examples/sample-plan.json`は架空の会員表とWebログ、実データを一切含まない。

## 設計モデル

| 項目 | 内容 |
|---|---|
| schema_version | 1 |
| title/status | 日本語案件名、design_unexecuted固定 |
| project | 新規TD Workflow project名 |
| unification_name | native root.name。サービス出力DBがこの値から決まる |
| output_database | 必ずcdp_unification_<unification_name>。任意の出力先ではない |
| staging_database | 正規化済み中間表の新規専用DB。入力DB/サービス出力DBと分離 |
| region | us/tokyo/eu/korea。現在の接続との一致を確認し、profile/siteを変えない |
| entity | person/household/device。業務上の合意で、本人性保証ではない |
| keys | name/logical_name/namespace/semantic/shared。共有キーはv1では拒否 |
| sources | alias/database/table/columns/key_mappings/window/sample_window |
| canonical_ids | v1は全sourceと全keyをカバーする1つのname/merge_by_keys/source_tables。merge_iterationsは省略時3、必要に応じ明示 |
| master_tables | v1は1つのname/canonical_id/attributes |
| quality_evidence | metric/value/scope(sample・population・unknown)/job_id/observed_at/notes。値不明はnull |
| exclusions/approvals/open_questions | 日本語の除外理由/承認履歴/未決事項の文字列配列 |

列定義はname/type/logical_name/purpose。v1はUnix秒bigintのtime列がある表、およびvarchar/bigint/double/boolean型を扱う。
識別子は英小文字から始まる英小文字・数字・_、最大63文字。サービスが生成する接尾辞付き名も上限内でなければ拒否する。
名前を変えて既存表に勝手に合わせず、未対応名/型は別設計へ。SQLの入力DB・表・列は引用し、order/group等の予約語も識別子として扱う。
反復数merge_iterationsは1〜100の整数（この生成器の運用上限でありサービス上限ではない）。変更は計算量・収束確認に関わるため、影響を説明し計画とExcelへ同時反映する。

### 期間を分ける

- **window**は本番WFが統合する全対象の半開区間（start以上、end未満）。SQLにLIMITは入らない。
- **sample_window**は調査用の期間。window内で最大7日、標準は直近1日。調査SQLには20行または10000行の上限がある。
- 合意した本番期間をSQLサンプルの期間に縮めない。保持/削除、会員snapshot、古い会員を落とす影響を確認する。
- 本v1の生成器は期間固定モデル。期間制限なし全件・rolling schedule・watermarkは詳細設計へ。生成器に合わせて目的を削らない。

### キー

mappingはcolumn/key/namespace/normalization/invalid_values/normalization_confirmed。
namespaceは同じ番号体系でのみ一致させる。v1では同じkeyの正規化方法も全sourceでそろえる。
exactは文字列化のみ、trimは前後空白除去、trim_lower_emailはメール向け前後空白＋小文字化。
exact以外はnormalization_confirmed:trueを明示する。無効値も同じ正規化の後に比較する。
SQL NULLと空文字はNULLにし、`0`等は利用者が確認してinvalid_valuesへ追加した場合だけ除外する。

### 属性

attributesはname/logical_name/source/column/strategy(first・last)。元列はステージでa_<column>となり、native属性から明示参照する。
全属性を1source内のtimeで選ぶ。属性ごとに別sourceを選べるが、1属性を複数sourceから優先合成する高度なsurvivorshipはv1対象外。
同じtimeで複数値がある場合のtie-breakを保証しない。更新日時がtimeと異なるときは設計を再検討する。

## 生成

```bash
python3 -I "$SKILL_DIR/scripts/idu.py" validate --plan "$CASE/plan.json"
python3 -I "$SKILL_DIR/scripts/idu.py" generate --plan "$CASE/plan.json" --output-dir "$CASE/design-v1"
```

生成先は新規ディレクトリだけ。既存ディレクトリ/ファイル/symlinkとsymlink親は拒否する。
生成器はネットワーク通信・TD操作・DB作成・push/実行を行わない。
planの未知フィールド・未知参照・重複・不整合を拒否し、確認できない設定を黙って落とさない。

## ファイル

| ファイル | 内容 |
|---|---|
| plan.json | 確認済み設計のコピー |
| tdx.json | workflow_projectのみ。認証/region/profileなし |
| main.dig | 正規化ステージ作成→公式http_call>。初期実行無効、scheduleなし |
| config/safety.yml | execution_enabled:false。人の明示承認とは別 |
| config/unification.yml | native仕様だけの設定。JSONはYAML互換構文 |
| queries/prepare_*.sql | 本番window全体、必要列、正規化、LIMITなし |
| discovery/*.sql | 別のsample_windowを使うマスクサンプル・品質・正規化の衝突群集計・照合SQL。collisions_*は無効値を除外し実値を返さない |
| ID統合設定台帳.xlsx | 12シートの日本語台帳 |
| data-lineage.html | 外部通信なしの設計リネージュ |
| RUNBOOK.md | 対象・副作用・secret確認・承認・dry-run・実行/復旧 |
| manifest.json | 設計状態と成果物一覧 |

## ExcelとHTMLの意味

Excelは「はじめに/入力データ/カラム一覧/縫合キーと整形/統合ルール/出力属性/出力テーブル/品質確認と証跡/除外理由/承認履歴/未決事項/出典と注意」。
入力DB/TBL/列を全部記録し、調べたが使わない列も使用有無を表示する。
WF対象期間と調査期間を分け、実値のサンプルを含めない。
全セルをOOXMLの文字列セルとして出し、`=`, `+`, `-`, `@`から始まる内容も数式にしない。

HTMLは入力DB.TBL.列 → 正規化するステージ → 共有するkey・番号体系・優先順位 → canonical、別表でcanonical → マスター属性を示す。
静的HTMLのみで、script/CDN/外部フォントや通信なし。文字列はescapeし、値をJSへ埋め込まない。

この生成器は**未実行設計専用**である。実機結果を装うstatusは受け付けない。
実行後はattempt/job ID/日時/実schema/件数と品質QAを別の実行報告へ保存する。設計が変わった場合はv2のExcel/HTMLを生成し、実行報告と紐付ける。
