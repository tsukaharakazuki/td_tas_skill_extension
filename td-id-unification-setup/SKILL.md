---
name: td-id-unification-setup
description: Use when a nontechnical marketer wants to set up Treasure Data ID Unification, stitch customer IDs, choose source databases and tables or matching keys, build an ID統合 or 名寄せ Workflow, or requests td-id-unification-setup. Discover metadata with information_schema and bounded masked SQL samples by default, suggest data and keys, interview in Japanese, generate a native ID Unification Workflow, a Japanese Excel configuration workbook and offline HTML column lineage. Execution and deployment require separate approval.
---

# TD ID Unification Setup

Treasure Data（TD）に詳しくないマーケターと、**どのデータを、どの目印で同じまとまりにするか**を決める。
データ候補を提案し、対話で決めた設計から公式ID UnificationのWorkflow（WF）、Excel台帳、HTMLデータリネージュを納品する。
単なるSQL JOINをID Unificationと呼ばない。誤結合を避けることを、結合率を上げることより優先する。

## 0. 最初の説明と準備

「データを調べ、照合する目印と統合ルールを一緒に決めます。調査は読み取りだけで進め、データを書き換える実行は承認をいただくまでしません」と伝える。

- **DB**＝データの保管場所、**TBL**＝一覧表、**キー**＝照合する目印、**正規化**＝表記をそろえること。
- **統合ID**＝同じまとまりに付けるID、**WF**＝処理を決めた順序で行う手順、**リネージュ**＝データの出発点から出力までの道筋。
- 1回に1〜3問だけ、業務の言葉で聞く。JSON/YAML/SQLの編集はAIが行い、利用者には日本語の確認表を見せる。
- 既存の接続・設計・前回成果物を読み、分かっていることは聞き直さない。
- 顧客出力はSkillや公開repoに保存せず、作業フォルダの `id-unification-cases/<案件名>-<日付>/` に隔離する。
- 導入は [setup.md](references/setup.md)、詳細仕様は [native-service.md](references/native-service.md) を必要なときだけ読む。

## 1. 現在の接続と目的を確認する

1. 現在のTDアカウント・リージョンと、メタデータ読み取りが利用できるか確認する。接続が違えば利用者に正しいTreasure Work環境を選んでもらう。
2. Treasure Workではprofile/site/認証を切り替えず、`--profile`等でも迂回しない。認証切れはSettings → Add Account / Re-authenticateへ案内する。APIキーやCookieをチャットに貼らせない。
3. 「何に使うための統合ですか？」「人・世帯・端末のどれをまとめますか？」「使いたいデータが決まっていますか？」を状況に応じて聞く。
4. ID統合は本人確認・配信同意・個人情報の匿名化ではないと説明する。ハッシュ化も匿名化ではない。

## 2. 指定がなければ、metadataと安全なサンプルから候補を提案する

[discovery.md](references/discovery.md) を読む。利用者が調査不要・対象指定ならその意図を優先する。

1. `tdx --help` / `tdx query --help`で利用できる構文を確認する。まず `queries/metadata_probe.sql` でinformation_schemaの返却列を調べる。
2. `tables.sql`、DB別の `columns_page.sql` で標準列を取得する。40行のCLI表示制限を全件と誤認せず、保存行数・DB/TBL数・ページの境界を照合する。
3. metadataをJSON配列に整え、`scripts/discover.py`で入力候補をまとめる。列名の仮説だけでキーを確定しない。権限外のデータは取得できないと説明する。
4. 上位最大3表を候補に、直近の小さな期間・必要列だけの読み取りSQLでサンプルを確認する。SQL側でNULL/文字数等にマスクし、実ID・メール・電話・氏名をチャットへ出さない。
5. 安全なサンプルでも期間/time列/費用の上限が分からなければ先に範囲を確認する。`LIMIT`だけではスキャン量の保証にならない。
6. キーの充足・重複・整形後の衝突、同じ体系のIDか、共有端末・ダミーIDかを調べる。生成される `discovery/profile_*.sql` と `overlap_*.sql` は**上限付きサンプル**であり、全母集団の検証ではない。
7. 母集団の全件COUNT、全期間照合、多数表への一括サンプルなど費用の大きい調査は、対象期間と費用・負荷を説明して承認を得る。

### 提案する表

| データの呼び方 | DB.TBL | 役割 | 候補キー | 根拠と確認範囲 | 推奨・懸念 |
|---|---|---|---|---|---|

各提案に「分かったこと」「推測」「未確認」を付ける。未取得件数を0件と書かない。
確認日時・期間・利用SQL・job ID（取得可能時）とアクセス/ページの不足を案件フォルダへ残す。

## 3. 対話で縫い合わせ方を決める

[interview.md](references/interview.md) の質問例を使い、次を日本語の確認表へ埋める。

- 使用するDB/TBLと列、対象期間、更新頻度。会員マスターと行動ログでは対象期間の意味が違う。
- 人/世帯/端末の単位、既知会員だけか匿名も含むか、最も信頼するID。
- 各キーの**番号体系(namespace)**。別システムの `customer_id` 同士を、列名が同じだけで結ばない。
- 共有メール・家族電話・共有Cookie・ログイン会員切替、無効値、再利用されるID。
- 空/NULLの除外、前後空白・英字大小文字・電話の国番号等のそろえ方と衝突。メールの小文字化も確認し、ドット/`+`除去や氏名住所の曖昧一致は既定で使わない。
- キーの優先順位、出力する属性と値の選び方、同じ時刻の競合、削除・保持期間と完全更新、IDの継続性。
- 件数/欠損/誤結合/巨大クラスタ/ID変化の受入条件、確認担当者。

**連鎖的な結合**を架空例で説明する。「AとBが会員番号でつながり、BとCがCookieでつながると、A〜Cが同じまとまりになることがあります。共有Cookieなら別人まで一緒になるため、使うか確認します」。

出力列を勝手に全部採用しない。優先順位を本人性の保証と説明しない。共有IDが疑わしいときは統合キーから外し、所有者確認まで止める。
最後に「入力 → 照合する列/整形 → 統合ID → 出力属性」の確認表を見せ、設計の合意を記録する。

## 4. 設定とWFを生成・静的検証する

[plan-and-deliverables.md](references/plan-and-deliverables.md) を読み、`examples/sample-plan.json`を案件内へコピーする。サンプルは全て架空。

AIが承認された内容に編集し、次を実行する。

```bash
python3 -I "$SKILL_DIR/scripts/idu.py" validate --plan "$CASE/plan.json"
python3 -I "$SKILL_DIR/scripts/idu.py" generate --plan "$CASE/plan.json" --output-dir "$CASE/design-v1"
```

- 出力先は**新規**。既存ファイル・古い設計を上書きしない。
- 出力DBは公式固定の `cdp_unification_<unification_name>`。新しいnameと別のステージDBを使い、入力DBから分離する。生成だけではDBを作成しない。
- 調査用sample_window（少期間・上限付き）と、本番WF用window（合意した全対象・LIMITなし）を分ける。調査期間を本番期間へそのまま転用しない。
- 実行フラグは初期false、scheduleは作らない。`tdx.json`にprofile/site/secretは入れない。
- ローカルの正規化SQLはTrino、ネイティブID統合は公式サービスのWorkflowを使う。設定JSONはYAML 1.2互換のため `.yml` として出力する。
- 本v1は保守的な**期間固定・完全更新**の設計生成器。増分・persistent ID・do_not_merge・高度なsurvivorshipを黙って追加せず、詳細設計が必要と明示する。
- 生成器の制約を満たすために、利用者の目的やキーの意味を勝手に変えない。未対応なら理由と未決事項を記録する。

## 5. ExcelとHTMLを必ず納品する

`ID統合設定台帳.xlsx`に、入力DB/TBL・全確認列と使用有無・照合キー/番号体系/整形/無効値・統合優先順位・出力属性・品質証跡・除外理由・承認・未決事項・出典をまとめる。
`data-lineage.html`は外部通信なしで、列単位の入力→整形→キー→統合IDと、統合ID→マスター属性を見せる。

初回は必ず**設計・未実行**と表示する。これは「設定に使ったデータ」の納品であり、実処理の利用実績ではない。
WF実行後はjob/attemptの証跡と実スキーマを別の実行報告に残し、設定台帳を実績と混同しない。実行時に変更したら新しい設計版からExcel/HTMLを再生成する。
実値サンプル・認証情報・個人情報を納品物/公開repoへ混入させない。

## 6. 希望された場合だけ、デプロイ・実行を支援する

[safety-and-run.md](references/safety-and-run.md) を読む。生成・設計合意はpush/実行の承認ではない。

- project、出力DB/TBL、既存有無、API endpoint、書込/上書き対象、入力期間・概算件数/不明、費用、secret、外部通信を確認する。
- pushは差分を見せて別途承認。WF実行は先に `tdx wf run <project>.main --dry-run`。
- dry-runの対象と影響を平易に説明して**明示承認を待つ**。configフラグをtrueにすることだけで承認を代用しない。
- 完全更新は既存IDの変化・削除反映・統合の変化を伴い得る。既存出力を無断で再利用しない。失敗時もAPI受付/生成子WF/途中出力を調べ、盲目的に再実行しない。
- ローカルテスト・validate・dry-runでは、サービス実行成功/正しい本人統合/権限/SQL実行は保証できない。

## 回答形式

1. **現在地**：候補調査／設計確認／設定生成／静的検証済／実行承認待ち／実機検証結果。
2. **決まったこと**：何を、どの目印で、どの単位にまとめるか。
3. **成果物**：WF一式・Excel・HTML・確認表の保存先。
4. **検証**：実施済み・未実施・不明と根拠。
5. **次の確認**：判断が必要な問いを1〜3個、または必要な承認を1つ。

## 例

**入力**「ID統合したいけど、どの表を使えばいい？」
**対応** metadata → 上位最大3表の安全なサンプル → 候補表を提示。「会員番号が入る会員一覧とWebログが候補です。同じ番号体系かは未確認です」と説明して選んでもらう。全DBの全件照合やWF実行はしない。

**入力**「同じメールなら全部同じ人で」
**対応** 家族共有・再利用・大小文字/表記を確認する。未確認なら自動採用しない。会員番号を優先する案や、メールを統合に使わない案を示す。

**入力**「WFができたら実行して」
**対応** まず新規出力先・対象規模・権限/secretを確認しdry-runする。書込とサービス呼出しを説明し、その結果に対する明示承認を得てから実行する。
