---
name: td-column-level-access-control
description: Use when the user wants to discover personal-data columns and configure Treasure Data column-level access control in Treasure AI Studio. Covers information_schema inventory of all accessible databases and tables, private per-column sampling, AI PII candidates, one Policy tag per column, resumable Saved Query and Workflow and connector lineage with execution evidence, tag-preserving refresh remediation, approval-gated tagging, and user-policy-tag Excel reporting. Trigger on カラムレベルアクセスコントロール, カラム権限, 個人情報カラム, PIIタグ, タグが消える, タグ付け, column-level access control, and td-column-level-access-control.
---

# TD Column-level Access Control

Treasure AI Studioで、全DBの列棚卸しから個人情報候補のレビュー、タグ設計、更新処理の安全化、承認付きタグ設定、利用者別Excel、最終確認まで支援する。**AIの候補判定は100%正確ではなく、法的判断・全件検査・保護の保証ではない**と最初に説明する。実データ値は、指示がなければチャット・Excel・進捗ファイルに載せない。

## 前提と境界

- 標準は対象TDへSSO接続済みのStudio Admin。既存の認証済みツールを使い、APIキーやCookieを要求・抽出しない。最初に [実行環境](references/studio-runtime.md) を読む。
- `WORKSPACE_ROOT` は対象work folderから確定する。`SKILL_DIR=$WORKSPACE_ROOT/.claude/skills/td-column-level-access-control`、`CASE=$WORKSPACE_ROOT/clac-cases/<案件slug>-<YYYYMMDD>`。案件フォルダはアクセス制限を確認する。公開Skillのフォルダへ顧客情報を置かない。
- 取得可能な全DBが対象。見えないDBまで取得できたと言わない。情報スキーマ・一覧API・件数を照合し、権限不足・未取得・対象外を残す。
- 読み取り調査と、ローカル修正案作成、本番デプロイ、データ削除・挿入、タグ設定、ポリシー変更を別の承認範囲として扱う。タグ設定も即時にアクセスを変え得る。
- ポリシーの新規設計は既存の `td-pbp-policy-builder` と連携する。あちらの「新規・未割当のみ」という制限を本Skillから迂回しない。既存ポリシー変更・利用者割当は本Skillでは実行せず、差分を渡す。
- 認証済みのタグ書き込み操作が提供されない環境では、設計・管理者用手順・Excelまで作って止まる。raw API有効化、認証変更で代替しない。

## 入口

新規調査、途中再開、特定DBだけ、設計のみ、設定後の確認のどれかを意図と保存済み状態から選ぶ。1回の質問は1〜3点。接続で分かることを質問し直さない。

最初に「対象account / region、対象DB範囲、今回の処理上限、サンプルは非表示」を表示する。未指定なら全DBの**メタデータ**棚卸しから開始し、実値のサンプル調査は小さいバッチで進める。費用・負荷・実値がAI処理に入る範囲を説明し、大量スキャンは承認を得る。

## 1. information_schemaで全カラムを取得

[棚卸しとサンプリング](references/inventory-and-sampling.md) を読む。

1. 現在のaccount / regionと機能・ツールをread-only確認する。
2. `information_schema.schemata / tables / columns` を使う。付属 `templates/inventory-*.sql` の列を基準に、全ページを取得する。UIやCLIの表示上限で切れた結果を全件としない。
3. `database / table / column / ordinal / type`、実在するDB ID・table ID、取得時刻、取得範囲・エラーを記録する。IDは情報スキーマから推測せず一覧・詳細操作で補完する。
4. 空テーブル、ビュー、外部catalog、到達不能も分類する。基準catalogは現在のTD catalogで確定する。
5. `scripts/audit_state.py` でアカウントに結び付いた状態を作り、DB単位などで分割する。正確な入力契約・CLIは [scripts/README.md](scripts/README.md)。

## 2. カラムごとのサンプルを非表示で確認

- 列名がPIIらしくない列も含め、全列に `sample_status` を持たせる。1表5〜20行程度の小さい取得で始め、疎な列だけ非NULLの再取得を検討する。LIMITは走査量の保証ではない。
- 生値は認証済みの対象環境内でのみ確認する。取得ツールの結果がUIに自動露出するなら、生値取得を始めず、非表示の保存先・集計手段を確認する。クエリのジョブ結果やチャットの内部履歴に残る可能性も説明する。
- 保存するのは件数・NULL有無・値の形・分類根拠・job ID等だけ。実値、メールの一部、電話末尾、可逆エンコード、実値のハッシュを根拠として残さない。
- `empty / all_null / denied / error / not_sampled` を非PIIに変換しない。マスク済み値しか見えない場合も「原本未確認」。JSON・自由記述中の混在PIIも確認する。

## 3. AIのPII候補をレビュー

[分類基準とタグ設計](references/pii-and-tag-design.md) を読む。列名・型・サンプルの特徴・関連キーから、メール、電話、氏名、住所、生年月日、識別子、要配慮候補、自由記述等を提案する。サンプルに無かっただけで安全としない。

表示する表：`DB / テーブル / カラム / 候補分類 / 根拠（値なし） / 確信度（高・中・低、統計確率ではない） / 未確認点 / 人の判断`。

顧客に採用・除外・要確認を求め、AI候補と人の承認を別に残す。**これはAIによる確認であり、誤検知・見落としがあり、最終確認が必要です**と明記する。

## 4. タグを設計して合意

- 「PIIでまとめる」か「PII_EMAIL / PII_PHONE等で分ける」かを確認する。アクセスさせたい利用者が種類別に違うなら分類別を勧める。
- **1列に付けられるPolicyタグは1つ**。PIIとPII_EMAILを同時にPolicyタグとして付けない。複数分類を含む列は厳しい方・複合タグ・列分割の案を提示する。Resourceタグは検索用でアクセス制御の代わりにならない。
- 既存default / customタグを読み、用途・namespace・正式name・UUIDを確認して再利用する。列ごとの既存Policyタグとの衝突は自動置換しない。
- 各タグについて目的、対象列、除外、View / Masked / Noneの期待、対象DB、未タグ列、新規列、責任者を合意する。DB scopeはポリシーの適用範囲であり、「DB全体へタグを付ける」操作ではない。
- 新規タグが既存の `except:true` ルールでViewになる可能性を先に示す。タグ作成・付与だけでは保護完了ではない。

## 5. 作成元と更新方式を調べ、途中経過を保存

[生成元調査・再開](references/lineage-and-resume.md) を読む。

- Saved QueryのSQLだけでなく結果出力先・mode・schedule、WFの全revision・include・設定・SQL・td_run/td_load参照、connectorのSource設定・replace方式を確認する。
- WFは `${...}`、ループ、動的DB・テーブル名を解決する。実行attempt / task log / job ID / 展開済みSQL / 実際の出力設定を照合する。ファイルの文字列一致だけで確定しない。
- 複数writer、外部スクリプト、PS等の管理生成物、履歴が取れない処理も扱う。調査期間内に見つからないものを「生成元なし」としない。
- writerごとに根拠、最新実行、更新方式、ID変化・タグ消失リスク、確定度を記録する。秘密や実値のあるログ全体を保存しない。
- 1表・1工程ごとにチェックポイントを更新する。`pending` で未処理から再開し、DB・件数・時間予算で分割する。table ID / schemaの変化を検知したら完了扱いを無効化する。writer revision変更時も生成元以降を再調査する。

## 6. タグを失わない更新への修正を提案

[保持設計と改修](references/preservation-and-remediation.md) を読む。DROP→CREATE、CTAS、`create_table`、rename / swap、connector replaceを同じ挙動と断定せず、実ジョブ・前後ID・タグで検証する。

- 対象の恒久テーブルを残す `DELETE FROM ... WHERE 1 = 1` → `INSERT INTO` の順次実行を候補にする。例は `templates/refresh-preserve-tags.dig`（既定無効）。
- **WITH句内のDELETEとINSERTを1本のSaved Queryで行う方式は採用しない**。独立したDELETE成功後にINSERTを依存実行するWFへの移管等を提案する。Hive INSERT OVERWRITE等は候補だが、タグ保持・同時取り込みを実測するまで推奨確定しない。
- DELETE→INSERTは非原子的。空白時間、失敗・再実行・二重append、自己参照、streaming、500k partition制限とコスト、復旧方法を説明する。タグを保ててもデータ安全性が保証されるわけではない。
- Parent Segment refreshには公式に論理名でタグが再結合される記載もある。管理生成物を手修正せず、対象機能・バージョン・実測を優先する。全refreshがタグを失うと断言しない。

## 7. 依頼された範囲の改修

元revisionを保存し、SQL・dig・出力設定のbefore/after差分、並列度、失敗時手順を作る。承認されたローカル案のみ編集する。デプロイ・schedule変更・削除/挿入の実行は別途対象と影響を示して承認を待つ。全角空白・制御文字・コピー由来の不可視文字を持ち込まない。

WF実行は本Skillでは通常行わない。明示依頼時も先に `--dry-run` し、外部送信・対象人数・影響を説明して再確認する。validate / dry-run成功を実機試験成功としない。タグ保持の受入試験は後述。

## 8. 合意したタグを設定

[タグAPI・承認](references/tag-api-and-approval.md) を読む。タグ設計合意と書き込み承認は別。

1. 正確な対象account / region、DB・table ID・列、タグ名・UUID / 新規作成、衝突、既存権限への影響、件数、payloadのSHA-256をプレビューする。
2. 既存タグ・schema・writerリスクを再取得し、承認済み設計との差異があれば停止する。未解決の再作成リスクは原則ブロックし、残すならリスクと暫定対策への明示承認を得る。
3. 人の明示承認後、利用可能な認証済み専用操作で小さいバッチを適用する。Policyタグ既存衝突・大量更新・部分成功で止まり、再取得して照合する。
4. 1操作ずつintent / 結果 / read-back差分をreceiptに残す。タイムアウトで自動再送しない。同じタグ付与が既にあればno-opにする。
5. タグの設定と、ポリシー権限変更・利用者割当を混同しない。後者は設計を `td-pbp-policy-builder` または管理者へ引き継ぐ。

## 9. ポリシー × ユーザー × タグをExcel化

[利用者別レポート](references/policy-user-report.md) と `scripts/README.md` を読む。

- 設定後のタグ実体・policy全列ルール・通常DB権限・全ユーザー・全割当を取得する。ユーザー情報はID、表示名、role / Admin / Owner、在籍状態等の必要最小限にする。メール・電話は原則不要。
- 全policyを照合し、DB scope・未タグ列・将来タグ・`time`例外・広い既存許可を含める。列アクセスは `None < Masked < View` の加算。DB query権限が別に必要。
- **設定上の見込み**と**実ユーザーで検証した結果**を分ける。未取得をNone、未試験を合格としない。全経路の保護・実効権限を計算だけで断定しない。
- 取得結果は `scripts/README.md` の台帳形式（`collections.*`、`rules_status: collected` 等）へ値なしで正規化してから渡す。TD APIの応答をそのまま渡さない。
- `scripts/export_report.py` で版付きXLSXを生成する。契約は `scripts/README.md`。数式・生サンプル・秘密を入れず、共有先へ自動アップロードしない。

## 10. 最終確認

- [ ] 全DB/TBL/列の母数・取得範囲・未処理・除外・エラーが一致している
- [ ] 列サンプルの未取得・空・NULL・マスク済みと、人の分類判断が残っている
- [ ] 1列1Policyタグ、既存衝突、未タグ/新規列の運用が確認済み
- [ ] 全writerと実行根拠、再作成リスク、未解決・暫定対策が報告済み
- [ ] 承認範囲とreceiptが一致し、設定後GETでタグを照合した
- [ ] 承認済みの安全な定期更新1回の前後でID・タグ・件数・型・time・集計を比較した（未実施はnot_run）
- [ ] 代表利用者でView / Masked / None、未タグ列、他DB、複数policy、必要な出力・AI経路を確認した（未実施はnot_run）
- [ ] Excelのユーザー・割当・タグ・設定値と取得時刻・不足を照合した
- [ ] 人による最終レビュー結果と運用責任者・次回確認日を記録した

未完があれば「設定済み・検証未完」「一部設定」「設計のみ」のように段階を正しく報告する。生サンプルは出さず、次の形式で締める。

> 対象 / 棚卸し進捗 / AI候補と承認済み列 / 更新リスクと改修状況 / タグの適用・照合 / 利用者別の主な差異 / Excelとreceipt / 未確認・次の承認

## 例

**入力**「全DBのPIIを探して」→ 情報スキーマの全列と取得範囲を収集し、小さい非表示サンプルで候補表を作る。タグ設計の選択を確認し、勝手に付与しない。

**入力**「前回の続きでsales DBだけ」→ account / regionと保存状態を照合し、ID・schemaの変化を検知して未処理から再開する。前回完了を無条件に信用しない。

**入力**「メールタグを付けたのに見える」→ 列タグ、対象DB、利用者の全policy、Viewが残るルール、DB権限、実行者/AI接続主体をread-only確認する。既存権限を無断変更しない。
