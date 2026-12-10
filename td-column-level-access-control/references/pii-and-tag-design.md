# PII候補とタグ設計

## AI判定の位置付け

AI判定は、列名・型・サンプルの特徴から人が確認する候補を出すもの。法的判断、全行検査、完全な網羅ではない。誤検知・見落としがあり、承認者が採用・除外・要確認を決める。

## 公的資料の整理

[政府広報オンライン](https://www.gov-online.go.jp/article/201703/entry-7660.html)（2025-06-02更新版を確認）は、個人情報を生存する個人に関する情報で特定個人を識別できるもの、他の情報と容易に照合でき識別できるものも含むと説明する。個人識別符号、要配慮個人情報、匿名加工情報・仮名加工情報の区分もある。

[IPA 安心相談窓口だより 2026-10-26](https://www.ipa.go.jp/security/anshin/attention/2026/mgdayori20261026.html)は、漏えい時に情報の種類を確認し、パスワード・カード・本人確認書類等に応じて対応することを説明する。分類時に漏えい影響の大きさも考慮する。

## 候補カテゴリ

| カテゴリ | 例 | 注意 |
|---|---|---|
| PII_NAME | 氏名、カナ、ニックネーム | 法人名・担当部署と区別 |
| PII_EMAIL | メール | 共通窓口でも照合可能性を検討 |
| PII_PHONE | 電話、携帯 | 会社代表番号と区別 |
| PII_ADDRESS | 住所、郵便番号、緯度経度 | 粒度・組合せで識別性が変わる |
| PII_BIRTH | 生年月日、年齢 | 年齢のみでも他列との組合せを確認 |
| PII_ID | 会員ID、Cookie、端末ID、広告ID、外部ID | 他表と照合可能なら候補 |
| PII_GOVID | 免許・旅券・マイナンバー等 | 個人識別符号候補として厳格 |
| PII_SENSITIVE | 病歴、健康、信条、犯罪等 | 要配慮情報候補。業務・法務確認 |
| PII_FREE_TEXT | 問合せ、メモ、JSON | 混在PIIを見落としやすい |
| SECRET | パスワード、トークン、カード | PIIとは別に厳格な非表示を検討 |

確信度は「高・中・低」とし、統計的確率として扱わない。ハッシュ・暗号化済みでも照合・復元可能性があればレビュー対象にする。

## Policyタグ設計

TD公式では、Policyタグはポリシーによるアクセス制御に使われ、**1列に1つだけ**付けられる。Resourceタグは検索用（[Create Tags](https://docs.treasure.ai/products/control-panel/security/tag-management/creating-editing-and-deleting-tags#create-tags-1)）。

### 方式A: PII一括

- タグ：`PII`
- 向く場合：個人情報は原則すべて同じ利用者だけに見せる。
- 欠点：メールだけ配信担当に見せる等の分離ができない。

### 方式B: 種類別

- タグ：`PII_EMAIL`, `PII_PHONE`, `PII_NAME` 等
- 向く場合：業務ごとに見える種類が違う。
- 注意：ポリシーへ全タグを漏れなく設定する。新規タグは既存の `except:true` ルールで許可される場合がある。

### 混在列

複数種類が1列にある場合は、最も厳しい種類、`PII_MIXED`等の複合タグ、または上流で列を分割する案を出す。2つ目のPolicyタグを付ける前提にしない。

## アクセス設定の考え方

公式説明では、アクセスは None（見えない・クエリ不可）、Masked（文字列はハッシュ、他型はnull）、View。複数ポリシーは加算で、`None < Masked < View` の強い方が勝つ（[Policy-based CLAC](https://docs.treasure.ai/products/control-panel/security/policies/policy-based-column-level-access-control-permissions)）。Maskedは匿名化ではない。

列権限の例（[Tag-based API](https://docs.treasure.ai/products/control-panel/security/tag-management/tag-based-access-control-using-the-rest-api)）：

```json
{"column_permissions":[{"tags":["PII"],"except":true}]}
```

これは PII以外を見られる設定で、未タグ・新規タグも見える可能性がある。逆にallow-list型は未タグ列も見えなくなるため、業務影響を確認する。

DB scopeは `PATCH` 時に全ルールを置換し、`scope` なしのルールは全DBに適用される（[DB-scoped CLAC](https://docs.treasure.ai/products/control-panel/security/policies/database-scoped-column-level-access-control)）。DB query権限も別途必要。`time` 列は同資料の例で読取可能と説明されているため、例外として報告する。

## 設計表

`タグ名 / namespace / 方式 / 対象分類 / 対象DB・列数 / 期待: 利用者タイプごとのView・Masked・None / 既存タグ衝突 / 未タグ・新規列の扱い / 例外 / 責任者 / 承認`。
