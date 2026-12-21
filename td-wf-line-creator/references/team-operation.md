# チーム運用・個人パッチ

## 構造

```text
WORKSPACE_ROOT/
  .claude/skills/td-wf-line-creator/   # このSkill（実行時は読み取りのみ）
  CLAUDE.md                            # Skillごとの管理ブロック
  td-wf-line-creator/                  # 共有のWFプロジェクト（1つ）
  <担当者>/
    skill-patch.md                     # 当人の好み・ルール
    <案件>/
      source/                          # 貼付JSON・セグメントSQL・設定・テストUID。上書きしない
      assets/                          # 画像のコピー
      verification/                    # 検証の記録
      review.md                        # 要件・承認・引き渡し
      line-edit/<slug>/                # 下書き、editor、計画、出力
```

- 担当者名・案件名はそのチャットで確認する。`my/`を作らない。他の担当者名を推測しない。
- WFプロジェクトは共有。`creativeId`が他の人と重ならないよう、案件ごとに接頭辞を付けるなど決めておく（`add-creative`は既存のcreativeIdを`--update`なしでは上書きしない）。
- 共有の作業フォルダは共同閲覧の範囲。テストUID・セグメントSQLを含むフォルダの共有相手を確認する。
- `tdx wf push`はプロジェクト全体を上書きする。push前に`tdx wf pull`等で、他の人の変更がサーバーにだけ残っていないかを確認する（衝突したら、どちらを残すか担当者に確認）。

## 個人パッチ

`WORKSPACE_ROOT/<担当者>/skill-patch.md`を読む。他の担当者のパッチは読まない。`## 共通`、`## LINE`でスコープを書く。

優先順位は Skillの安全境界・承認 → 当人のパッチ → Skillの既定。承認の省略、テスト送信先の上限の変更、本番を既定で有効にする、などのパッチは適用しない。

```markdown
# 個人パッチ

## LINE
- YYYY-MM-DD: CTAは「詳しく見る」を既定にする
- YYYY-MM-DD: UTMの medium は line_msg にする

## 適用不可・取り消し
- YYYY-MM-DD: ルールと適用しない理由

## 全体への提案（未適用）
- YYYY-MM-DD: 要望、影響、変更案
```

Skillのバグ修正や安全装置の変更は、日常の運用で黙って適用しない。「全体への提案」に記録してメンテナへ引き渡す。

## 配布・更新

- 公開元: [td_tas_skill_extension / td-wf-line-creator](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-wf-line-creator)。
- 配布物は`setup/manifest.txt`のファイルだけ。顧客の案件、実在のLINE UID、認証情報、WFプロジェクト、テストの一時出力を入れない。
- 更新前に、開いているエディタの内容をコピーしてimportまで済ませる。Skillはフォルダ単位で入れ替え、版の違うファイルを混ぜない。
- Skillを更新したら、WFの`common/*.py`は`init --refresh-common`で更新する（creativeのファイルは変わらない）。その後check → push（dry-run → 承認）。
