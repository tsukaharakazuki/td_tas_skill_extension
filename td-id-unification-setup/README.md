# td-id-unification-setup

Treasure Dataに詳しくないマーケターと対話し、**どの一覧表を、どの目印で、ひとまとまりにするか**を決めるSkillです。

- 対象未指定ならinformation_schemaで候補を調べ、値を返さない少期間SQLサンプルからデータ/キーを提案
- 会員番号の体系・共有端末・メールの表記・間接的なつながりを確認し、誤結合を避けて設計
- 公式のID Unification `http_call>`を使うWF、設定、日本語Excel（12シート）、オフラインHTML列リネージュを生成
- DB書込・デプロイ・WF実行は別途承認。初期実行無効、scheduleなし。開発のために実データへ接続しない

**状態: ローカルの合成データテスト済み。TD/AI Studio実機でのSQL・API・WFは未実行。**

## リポジトリURLからセットアップ

次の依頼をTreasure Work/利用環境へ貼り付けてください。

```text
https://github.com/tsukaharakazuki/td_tas_skill_extension
このリポジトリのtd-id-unification-setupをREADMEに従って一式セットアップしてください。
SKILL.mdだけでなくscripts/references/queries/examples/testsを含め、既存同名Skillを先に確認してください。
TD実データは使わず、オフラインテストと架空サンプルのExcel/HTML生成で確認してください。
```

配置と手順は [setup.md](references/setup.md)。Treasure Workは`~/.treasure-work/.claude/skills/td-id-unification-setup/`、AI Studioは対象work folderの`$WORKSPACE_ROOT/.claude/skills/td-id-unification-setup/`です。
フォルダ一式が必要です。追加Skill/外部Pythonパッケージは必須ではありません。認証済みTD接続は利用時に別途必要です。

## 使い方

「ID統合のWFを作りたい。どのデータを使うかから相談したい」と依頼します。
AIが調査と設定編集を行い、利用者には用語の説明と確認表を出します。SQL/YAML/JSONを書ける必要はありません。

| 用語 | 意味 |
|---|---|
| DB/TBL | データの保管場所/一覧表 |
| キー | 同じまとまりか照合する目印 |
| 正規化 | 前後空白等の表記をそろえること |
| 統合ID | 統合したまとまりに付けるID。永久不変/本人証明ではない |
| データリネージュ | 入力から統合・出力までのデータの道筋 |

## オフラインの動作確認

```bash
python3 -I -B -m unittest discover -s td-id-unification-setup/tests -t td-id-unification-setup/tests
python3 -I td-id-unification-setup/scripts/idu.py validate --plan td-id-unification-setup/examples/sample-plan.json
python3 -I td-id-unification-setup/scripts/idu.py generate --plan td-id-unification-setup/examples/sample-plan.json --output-dir /tmp/idu-example-v1
```

生成先は新規フォルダとしてください。入力サンプルは架空です。そのまま本番へpush/実行しないでください。
スクリプトはPython3標準ライブラリのみ、ネットワーク通信/TD操作なしです。

## 配布物

| パス | 内容 |
|---|---|
| `SKILL.md` | 対話の入口 |
| `references/discovery.md` | metadata取得・件数制限・マスクサンプル・提案の限界 |
| `references/interview.md` | 業務の言葉でのヒアリング・誤結合防止 |
| `references/native-service.md` | 正確なnative設定・地域/認証・出力・更新/ID仕様と出典 |
| `references/plan-and-deliverables.md` | 設計モデルと12シートExcel/HTML |
| `references/safety-and-run.md` | push/実行承認・dry-run・QA・障害復旧 |
| `references/setup.md` | repo URLからフォルダ一式のセットアップ |
| `scripts/idu.py` | ローカル検証・WF/SQL/Excel/HTML生成 |
| `scripts/discover.py` | information_schema.columnsの保存JSONから候補を整理 |
| `queries/` | 標準metadataプローブとDB別ページ取得のSQL |
| `examples/` | 架空の設計とmetadata |
| `tests/` | 実TDを使わない自動テスト |

## v1で自動生成する範囲

期間を固定した**完全更新**、全入力をカバーする統合ID1つ、マスター1つ、属性ごとに1つの入力元とfirst/lastを使う保守的な構成です。
出力DBは公式仕様どおり`cdp_unification_<unification_name>`で、任意名に変更できません。正規化ステージは別の新規専用DBです。
調査用sample_windowと本番WF用windowは別設定で、本番SQLへサンプルのLIMITは入りません。

増分・persistent_ids・do_not_merge・複数canonical/master・全期間制限なし・複雑な属性優先は公式に機能があっても本生成器の対象外です。
必要な場合は要望を黙って落とさず、管理者と公式仕様に基づく別途詳細設計へ進みます。
同じname再利用は既存出力の更新です。共有IDを加えるほど精度が上がるとは限りません。
ID統合は配信同意や匿名化ではなく、統合IDの不変性も保証しません。

公式: [ID Unification](https://docs.treasure.ai/ja/products/customer-data-platform/id-unification)

Generated with Treasure Work
