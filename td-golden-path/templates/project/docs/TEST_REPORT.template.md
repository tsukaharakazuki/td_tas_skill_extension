# td-golden-path 実機テスト・修正報告

> 未記入のひな形。実行結果ではありません。顧客環境のStudioで実施した内容だけを記入してください。
> handoffは返却候補です。匿名化・人のレビュー・外部共有の承認が済むまで送信しません。

## 1. 結論

- test-id / 作成日時（timezone付き）:
- 対象モード: web_only / purchase_join
- 最終状態: not_run / passed / failed / blocked / partial
- 到達点: not_started / config / compile / deploy / ddl / normalize / identity / path / aggregate / qa / publish / export / render / studio_ui
- 未解決の阻害不具合 / その他不具合:
- 修正済み・未修正・修正後未検証:
- 対象範囲での結論／できなかったこと:
- 安全な次の一手／必要な承認:

## 2. 版・環境・条件

| 項目 | 値（未取得はunknown） |
| --- | --- |
| Skill取得元URL・commit SHA・取得日 | |
| 修正前／修正後revision・生成物との対応 | |
| ローカル変更・生成元ファイルの変更 | |
| TD region / Studio / tdx / Python | |
| 実ジョブengine・version・pool／上限（関連時のみ） | |
| ソースの入力形・型・注文／明細粒度 | |
| TD timeの意味・実イベント／購買日時式・timezone | |
| 対象購入期間・Web参照期間・置換範囲（半開区間） | |
| 商品粒度・キー対応・人物接続・履歴の充足 | |
| 金額・数量・取消／返品の定義 | |
| 入力snapshotの根拠・固定可否・再実行間の変化 | |
| テスト出力先・実行規模・費用（共有許可範囲のみ） | |
| deploy/run/再実行の承認範囲・schedule状態 | |

実アカウント・profile・DB/table・内部URL・IDはinternalに残し、この共有候補では別名にしてください。
型・順序・粒度・エラー位置等の再現に必要な意味は残してください。

## 3. E2E結果

状態はpass / fail / blocked / not_run / not_applicable。対象外は理由を必須とします。

| ID | 対象 | 状態 | 期待値 | 実測／証拠の相対パス | 未実施・対象外理由 |
| --- | --- | --- | --- | --- | --- |
| E01 | 設定・コンパイル | not_run | | | |
| E02 | デプロイ・型・権限 | not_run | | | |
| E03 | 初回・正規化・ソース照合 | not_run | | | |
| E04 | 経路・分類・境界 | not_run | | | |
| E05 | 集計・QA・金額・分母 | not_run | | | |
| E06 | 日次7日洗い替え | not_run | | | |
| E07 | 固定条件の再実行 | not_run | | | |
| E08 | 訂正・復旧（安全な範囲） | not_run | | | |
| E09 | run状態・集計抽出 | not_run | | | |
| E10 | HTML生成・Studio表示・切替 | not_run | | | |
| E11 | 更新失敗時の旧HTML保持 | not_run | | | |
| E12 | 依頼範囲の追加分析 | not_run | | | |

採用しないモードの結果を実施済みにしないでください。初回／日次／再実行は区別してください。

## 4. 不具合（1件ごとにこの節を複製）

### ISSUE-001 — タイトル

- 重要度: blocker / major / minor
- 状態: open / fixed_unverified / verified / not_reproduced
- 最初に失敗した層・タスク名（digの完全タスクパス）:
- 実行別名: project_1 / session_1 / attempt_1 / job_1
- 論理session日時と実開始・終了日時:
- engine/version・所要時間・scan/メモリ（取得できた範囲）:
- 再現条件と再現手順:
- 期待する結果（列・型・粒度・件数・金額・画面）:
- 実際の結果と差（成功ジョブだが値が違う場合も記載）:
- 最初の原因エラー・code・行／列番号:
- 確定した原因と根拠:
- 未確定の仮説・不足情報:
- 影響（対象注文・期間・後続集計／表示）:
- 証拠ファイル（相対パス）／未取得の理由:

### 修正・再検証

- 修正対象: shared_skill / customer_adapter / config / environment
- 変更した生成元ファイル・行・基準revision:
- 生成物だけの一時修正なら、その旨と恒久修正すべき生成元:
- 変更内容・必要性・意味互換／既存履歴への影響:
- unified diffの相対パス:
- 最小合成reproの相対パス／作れない理由:
- 修正前後で期待／実測がどう変わったか:
- 再テスト日時・attempt/job別名・同一入力か:
- 修正タスク単体／後続QA／集計抽出／HTML／日次・再実行のどこまで確認したか:
- 残る不具合・未確認:

## 5. 途中更新と復旧（不明ならunknown）

- 最後に完了したタスク・停止タスク:
- DELETE済み／INSERT済みの表別名・範囲・件数:
- ステージと置換範囲の記録の保存先・復旧可能性:
- 本体／マート／gp_runsの部分書込・published記録:
- 前回成功HTMLは維持されているか:
- 外部送信・その他副作用（none / occurred / unknown）:
- 再開位置、再DELETE＋全量INSERT等の必要処理、追加承認:

「Workflow失敗＝ロールバック済み」とは書かないでください。

## 6. 共通Skillへ戻す提案

- 汎用化できる修正と、顧客固有で戻さない変更:
- 回帰テストに追加する合成fixture／境界条件:
- パッチの適用元revisionと適用順:
- 再生成で修正が保持されるか:
- 互換性・既存顧客で必要な再構築:

## 7. 返却物と匿名化

- report.md / summary.json:
- patches/:
- evidence/:
- 欠けているファイルと理由:
- 匿名化: not_reviewed / pending / approved / rejected
- レビュー者の役割・確認日時（氏名不要）:
- ファイル名、ログ、diff削除行／context、SQL literal、画面、ID／URLも確認したか:
- ready_to_share: false（レビュー完了まではfalse）
- 外部送信の承認: not_requested / granted / denied
- 実際に外部送信したか: していない（送信操作は本手順の対象外）

---
作成: Treasure Work
