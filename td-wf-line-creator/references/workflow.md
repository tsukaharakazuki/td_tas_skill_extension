# Workflow（td-wf-line-creator）の構成

`wf_project.py`が作る。ファイルを手で直すときも、まずSkillのコマンドで作り直せないかを考える（`add-creative --update`）。

## フォルダ

```text
td-wf-line-creator/                 # フォルダ名＝WFプロジェクト名（変えない）
  tdx.json                          # {"workflow_project": "td-wf-line-creator"}（tdx wf push 用）
  lw-settings.json                  # 初期設定（シークレットの値は入れない）
  .gitignore                        # test_recipients.json と _history をGitに入れない
  config/common.yml                 # td.endpoint / lw.main_db / テーブル名 / LINE認証名
  common/
    lw_common.py                    # TD・LINE APIの共通処理、送信先の安全確認
    line_send.py                    # メッセージ送信（差し込み・UTM・マッピングKEY・検証・送信・ログ）
    line_richmenu.py                # リッチメニュー作成・画像・alias・（api方式の）紐付け
    error.dig                       # 失敗時のメール通知（notify_to があるとき）
    sql/ddl_store.sql ほか          # CREATE TABLE IF NOT EXISTS
    sql/mapping_build.sql           # マッピング（weblog 設定時）
  line_id_mapping.dig               # LINE UID ↔ Cookie ↔ 会員ID（マッピング設定時・送信しない）
  msg_<id>__test.dig                # ランチャー（テスト）
  msg_<id>__prod.dig                # ランチャー（本番）
  rm_<id>__test.dig / rm_<id>__test_unlink.dig / rm_<id>__prod.dig
  creatives/<id>/
    run.dig                         # 本体（ランチャーから call>）
    lw_entry.py                     # common/ を読み込む入口
    messages.json | richmenu.json   # エディタからexportした内容
    creative.json                   # send_key、prod_send_enabled、上限件数など
    audience_test.sql               # テスト送信先（test_recipients.json のUID）
    audience_prod.sql               # 本番の送信対象（セグメントSQL）
    test_recipients.json            # テスト送信先のLINE UID（1〜20件）
    _history/<日時>/                 # --update 前のファイル
```

## ランチャー

テストと本番は**別のファイル**。`--param`／`-p`で切り替えない。

```yaml
timezone: Asia/Tokyo
_export:
  !include : config/common.yml
  creative_id: spring_sale
  run_mode: test        # prod のランチャーは prod
  lw_action: send       # リッチメニューは link / unlink
_error:
  +notify:
    call>: common/error.dig
+ensure_tables:          # 送信ログ・マッピング・台帳の CREATE TABLE IF NOT EXISTS
  ...
+run:
  call>: creatives/spring_sale/run.dig
```

## メッセージ送信（run.dig）

1. `+audience`: `audience_${run_mode}.sql`を実行し、`lw_aud_<id>_<mode>`へ保存する（`line_uid`と差し込み列）。
2. `+send`: `treasuredata/customscript-python:3.12.11-td4`（Python 3.12、pytd・pandas同梱）のコンテナで`lw_entry.send`。シークレットは`_env`で渡す。

Pythonの処理（`common/line_send.py`）:

| 順 | 内容 |
|---|---|
| 1 | `line_uid`を`U`＋32桁の16進に限り、重複を除く |
| 2 | **送信先の確認**: テストは全員が`test_recipients.json`にあり20件以下。本番は`prod_send_enabled: true`かつ件数が`max_recipients`以下。外れたら送信前に停止 |
| 3 | 本番は、同じ`send_key`で`status='success'`のUIDを除く（再実行しても二重に送らない） |
| 4 | 差し込み・UTM・マッピングKEYを入れた内容を、最大3人分LINEの`/v2/bot/message/validate/push`で検証。失敗なら**1通も送らずに停止** |
| 5 | `creative.json`の`validate_only: true`ならここで終了 |
| 6 | 送信: 変数やマッピングKEYがあれば1人ずつ`/v2/bot/message/push`（並列`max_workers`）。なければ500人ずつ`/v2/bot/message/multicast` |
| 7 | 各リクエストに`X-Line-Retry-Key`を付ける。429・5xxは同じキーで再試行し、409（受付済み）は成功として扱う |
| 8 | 結果を`store_messaging_api`へ、マッピングKEYを`line_uid_mapping`へ書き込む |
| 9 | テストで1件でも失敗、または全件失敗ならWFを失敗にする（`_error`で通知） |

## リッチメニュー（run.dig）

- `+prepare`（Python）: 送信先の確認 → 台帳`store_richmenu_registry`に同じ内容（`design_sha`）のメニューがあれば再利用（LINEに存在するかGETで確認） → なければ`/v2/bot/richmenu/validate` → 作成 → 画像を取得（https・1MB以下・寸法一致）してアップロード → タブがあればalias作成。初期表示のメニューIDを`${rich_menu_id}`として次へ渡す。
- コネクタ方式: `+link`がTDのLINE Messagingコネクタ（`target: rich_menu`、`rich_menu_action: link`、`use_rich_menu_id: true`、`rich_menu_id: ${rich_menu_id}`、`rich_menu_skip_invalid_users: true`）へ`line_uid`を渡し、`+record`がログに`status='submitted'`で残す。
- api方式: Pythonが`/v2/bot/richmenu/bulk/link`（または`unlink`）を500人ずつ呼び、`status='accepted'`で残す。
- 他のクリエイティブが作ったaliasを上書きしそうなときは停止する。既存のメニュー・aliasは削除しない。デフォルトメニューは変えない。

## 送信ログ store_messaging_api

| 列 | 内容 |
|---|---|
| `time`, `sent_at` | 送信時刻（UNIX秒、JST文字列） |
| `send_id`, `attempt_id` | WFのセッションID・試行ID |
| `creative_id`, `creative_name`, `plan_id`, `design_sha` | 何を送ったか |
| `run_mode`, `send_key`, `method` | test/prod、重複防止キー、push/multicast/richmenu_* |
| `line_uid`, `trk_id` | 宛先、クリックKEY（マッピング時） |
| `message_types`, `message_count`, `richmenu_id` | 内容の種類 |
| `utm_*` | 付けたUTM |
| `status`, `http_status`, `line_request_id`, `retry_key`, `error_message` | 結果 |
| `messages_json` | 送った内容（テスト・1人ずつ送信のとき） |

効果検証の例（読み取り）:

```sql
SELECT creative_id, run_mode, status, COUNT(DISTINCT line_uid) AS users
FROM line_crm.store_messaging_api
WHERE creative_id = 'spring_sale'
GROUP BY 1, 2, 3
```

## 確認とpush

```bash
python3 -I "$WFP" check --project-dir "$PROJ"   # 必須ファイル、シークレット名、三項演算子の引用符、テスト送信先
tdx wf push "$PROJ" --dry-run                  # 変更の確認（送信しない）
tdx wf push "$PROJ"                            # 承認後
```

- `tdx.json`があるので、プロジェクト名は`td-wf-line-creator`になる。
- `test_recipients.json`は`.gitignore`でGitから外しているが、WFの実行に必要なのでpushには含まれる。Gitで共有する場合は、別の担当者が受け取った後に`add-creative --update --test-recipients`で入れ直す。
- スケジュールは付けない。定期の送信・マッピング更新は、内容と対象を示して別途承認を得てから`schedule:`を追加する。
