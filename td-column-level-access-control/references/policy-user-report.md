# ポリシー × ユーザー × タグの報告

## 取得

- policy一覧・詳細：`tdx policy list --json`, `tdx policy show <id> --json`、または認証済みPBP操作。
- 列ルール：`GET /v3/access_control/policies/{policy_id}/column_permissions` 相当。tdxで返らなければ `unavailable`。
- 割当：`GET /v3/access_control/policies/{policy_id}/users` または `/users/{user_id}/policies` 相当（[Permission Policy API](https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api)）。
- ユーザー：`tdx users --json`。保存はID・表示名・Admin/Owner・状態など最小限。

既存の [td-pbp-policy-builder](../../td-pbp-policy-builder/SKILL.md) の棚卸し結果がある場合は、同じaccount・取得時刻を照合して再利用する。

## 判定ルール

1. ユーザーの全policyを集める。
2. タグ・DBごとに、各policyの列ルールを当てはめる。
   - `except:false` / 省略：列挙タグを許可。`masking:"hash"` ならMasked。
   - `except:true`：列挙タグ以外を許可。未タグも含み得る。
   - `scope.type:"db"`：指定DBのみ。scopeなし：全DB。
3. 複数policyは `None < Masked < View` で最も強いもの。
4. DB query権限が無ければ列が許可でも利用できない。DB権限を別列で表示。
5. Admin / Owner / 直接権限 / 未知のルールは判定を確定しない。

表示値：`View / Masked / None / Unknown / Not tested`。根拠のpolicy・ルール番号を併記する。

## Excelタブ

`scripts/export_report.py` が作る：サマリー、カラム候補、タグ設計、生成元、改修、ポリシールール、ユーザー割当、ユーザー×タグ×DB、検証、未解決・根拠。

## 注意

- この表は設定から算出した見込み。実際の結果は代表ユーザーの検証列で示す。
- Maskedは文字列のハッシュで、匿名化や出力防止ではない。
- 配信・外部出力・WF・AIエージェントの経路は別途確認する。AI Agent FoundryはLLM Project側の設定が必要な場合がある。
- 個人情報を含むExcelを共有する前に、保存先・閲覧者を確認する。
