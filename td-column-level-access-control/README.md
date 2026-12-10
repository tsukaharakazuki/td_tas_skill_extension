# td-column-level-access-control

Treasure AI Studioで、Treasure Dataのカラムレベルアクセスコントロールを設定するためのSkillです。

## できること

1. `information_schema` で、アクセス可能な全DB・テーブル・カラムを棚卸し
2. 列ごとのサンプル確認（実値は既定でチャット・ファイルに出さない）
3. 列名とサンプルの特徴から、AIが個人情報の候補を提示（100%正しい判定ではない）
4. PII一括タグか、メール・電話等の種類別タグかを選んでタグを設計
5. Saved Query / Workflow（実行ログ含む）/ Connectorから作成元を調査し、途中から再開
6. DROP → CREATE等でタグが消えるおそれがある処理の修正を提案
7. 依頼された修正の作成
8. 承認後にタグを設定
9. ポリシー × ユーザー × タグの状況をExcelで報告
10. 最終確認

## 安全上の前提

- 書き込み（改修のデプロイ、データ削除・挿入、タグ設定）は、対象と内容を示した明示承認の後だけ行います。
- ポリシーの変更・利用者への割当はこのSkillでは行いません（設計は [td-pbp-policy-builder](../td-pbp-policy-builder) と連携）。
- 認証済みの専用操作がない環境では、設計書と手順書までで止まります。
- Saved Queryの「WITH句でDELETEしてINSERT」は採用せず、DELETEとINSERTを順番に実行するWorkflowに移す案を出します。

## 配置

Treasure AI Studioのwork folderへ、フォルダ一式を `.claude/skills/td-column-level-access-control/` として配置します。案件データは `$WORKSPACE_ROOT/clac-cases/` に保存され、Skillフォルダには置きません。

## 構成

| パス | 内容 |
|---|---|
| `SKILL.md` | 手順と境界 |
| `references/` | 実行環境、棚卸し、PII・タグ設計、生成元調査、改修、タグAPI、報告 |
| `templates/` | 情報スキーマSQL、タグを維持する更新のdig見本（既定無効） |
| `scripts/` | 再開可能な進捗管理、Excel出力（Python標準ライブラリのみ） |
| `examples/` | 架空データのサンプル |
| `tests/` | オフラインテスト |

## テスト

```bash
python3 -I -B -m unittest discover -s td-column-level-access-control/tests -v
```

実環境での動作確認（タグ付与・実ユーザーでの見え方・定期更新後のタグ維持）は、未実施です。
