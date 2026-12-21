# 初期設定ヒアリング

初回だけ行う。答えは`lw-settings.json`にまとめ、`wf_project.py init`でWFプロジェクト`td-wf-line-creator`を作る。未回答の項目だけを1回にまとめて聞き、推測で埋めない。確認に使うコマンドは読み取りだけ。

## 質問の順序

| # | 質問 | 確認方法（読み取り） | 設定キー |
|---|---|---|---|
| 1 | Engage StudioのDAMを画像の置き場に使いますか | — | `dam_enabled` |
| 2 | WFのメインDBはどれにしますか（送信ログを保存するDB） | `tdx databases` | `main_db` |
| 3 | TDのリージョン（APIエンドポイント） | 現在のprofileの設定 | `td_endpoint` |
| 4 | 差し込みに使うプロファイルはどこにありますか（Audience Studio／他のテーブル／使わない） | `tdx ps list`、`tdx describe <db>.<table>` | `profile_source` |
| 5 | LINE UIDの列名、セグメントとの結合キー | `tdx describe`、`LIMIT 5`のクエリ（UIDはマスクして表示） | `profile_source.line_uid_column` / `key_column` |
| 6 | リッチメニューを使いますか。紐付けはTDのLINE Messagingコネクタか、Pythonか | `tdx connection list`（`line_messaging`の認証名） | `richmenu.link_method` / `line_connection` |
| 7 | クリックの計測にUTMを付けますか。LINE UIDと会員IDの突合（マッピング）をしますか | Webログの`tdx describe` | `weblog`、`secrets.mapping_salt` |
| 8 | WFが失敗したときの通知先メール | — | `notify_to` |
| 9 | シークレット名（既定のままでよいか） | — | `secrets` |

### 補足

- **1. DAM**: 使う場合は、DAMへのアップロードを1枚ずつ承認して行い、返された公開URLを使う。使わない場合は、自社CDNなどの公開HTTPSのURLをエディタかチャットで指定してもらう。LINEが取得できるURLであること（認証・署名付きの期限切れURLは不可）。
- **2. メインDB**: ここに`store_messaging_api`（送信ログ）、`line_uid_mapping`（マッピングKEY）、`store_richmenu_registry`（作成したリッチメニューID）、送信対象の一時テーブル`lw_aud_<creativeId>_<mode>`を作る。作成はWFの実行時（`CREATE TABLE IF NOT EXISTS`）。WFのTD APIキーに書き込み権限が必要。
- **4. Audience Studio**: 親セグメントの出力DBは`cdp_audience_<親セグメントID>`、テーブルは`customers`。親セグメントIDはURLから推測せず、親セグメント名を聞いて`tdx ps list`・`tdx ps desc -o`で確かめる。
- **5. 結合キー**: `tdx sg sql`のSQLが返す列（多くは`cdp_customer_id`）と`customers`をつなぐ列。
- **6. コネクタ**: メッセージ送信にはコネクタを使わない（Pythonで送る）。リッチメニューの紐付けだけ、コネクタ（`target: rich_menu`、`rich_menu_action: link`）を既定にする。認証名がない・使いたくない場合は`api`（PythonがLINEの一括紐付けAPIを500件ずつ呼ぶ）。
- **7. マッピング**: リンクに付けるのはLINE UIDのHMAC-SHA256（先頭32桁）で、LINE UIDそのものは付けない。秘密値（salt）はシークレットに置き、一度決めたら変えない（変えるとKEYがつながらなくなる）。

## lw-settings.json

```json
{
  "format": "td-wf-line-settings",
  "version": 1,
  "main_db": "line_crm",
  "td_endpoint": "api.treasuredata.co.jp",
  "dam_enabled": false,
  "secrets": { "td_apikey": "td.apikey", "line_token": "line.channel_access_token", "mapping_salt": "line.mapping_salt" },
  "profile_source": { "enabled": true, "type": "audience_studio", "database": "cdp_audience_12345", "table": "customers", "line_uid_column": "line_user_id", "key_column": "cdp_customer_id" },
  "richmenu": { "link_method": "connector", "line_connection": "<tdx connection list で確認した認証名>" },
  "notify_to": ["line-ops@example.co.jp"],
  "weblog": { "enabled": true, "database": "web", "table": "pageviews", "url_column": "td_url", "cookie_column": "td_client_id", "member_id_column": "member_id", "days": 90 }
}
```

上の値は形の例。マッピングを使わないなら`secrets.mapping_salt`と`weblog`を省く。プロファイルを使わないなら`profile_source.enabled: false`。

案を表で示し、承認後に`$CASE_DIR/source/lw-settings.json`へ保存して実行する。

```bash
python3 -I "$WFP" init --project-dir "$PROJ" --settings "$CASE_DIR/source/lw-settings.json"
```

`init`は無いファイルだけを作る（既存は上書きしない。`lw-settings.json`だけは更新する）。Skillの更新で`common/*.py`を新しくするときだけ`--refresh-common`を付ける。

## シークレットの案内

```bash
python3 -I "$WFP" secrets --project-dir "$PROJ"
```

返された表をそのまま伝える。

| シークレット名（既定） | 入れる値 |
|---|---|
| `td.apikey` | TDのAPIキー（書き込み可能なマスターキー）。WF内のクエリと送信ログの書き込みに使う |
| `line.channel_access_token` | LINE Developers → 対象チャネル → Messaging API設定の「チャネルアクセストークン（長期）」 |
| `line.mapping_salt` | マッピングKEY用の秘密文字列（32文字以上のランダム値）。マッピングを使うときだけ |

- 登録は**担当者自身**が、TDコンソール → Workflows → プロジェクト`td-wf-line-creator` → Project Settings（歯車） → Secretsで行う。プロジェクトは最初の`tdx wf push`の後にできる。
- 値をチャット・ファイル・Gitに書かないよう伝える。貼られた場合は使わず、トークンの再発行を勧める。
- 登録後、`tdx wf secrets list td-wf-line-creator`で**キー名だけ**を確認する。
- LINEのチャネルは、テスト用と本番用で分けるのが望ましい。同じプロジェクトでチャネルを分けたい場合は、シークレット名を変えた別の設定にする（運用の相談として扱う）。
