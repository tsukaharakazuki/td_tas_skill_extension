# チーム運用・個人パッチ

## メール版と揃える構造

```text
WORKSPACE_ROOT/
  .claude/skills/
    td-engage-mail-creator/     # メール（任意。同時設置可）
    td-engage-line-creator/     # LINE（実行時は読み取りのみ）
  CLAUDE.md                    # Skillごとに独立した管理ブロック
  <担当者>/
    skill-patch.md              # 当人の好み・ルール
    <案件>/
      source/                  # 貼付JSON・取得した原本。上書きしない
      assets/                  # 画像のコピー
      verification/            # 検証の記録
      review.md                # 要件・承認・引き渡し
      line-edit/<slug>/        # LINE下書き、editor、計画、出力
      mail-edit/<slug>/        # 同じ案件でメール版を併用可能
```

- 担当者名・案件名はそのチャットで確認する。`my/`を作らない。他担当者名を推測して使わない。
- 同じ担当者／案件は再利用できるが、下書き名は競合時に新しい名前を使う。元のデータを消して作り直さない。
- 共有作業フォルダは共同閲覧の範囲。担当者別フォルダはセキュリティ上の分離ではない。本文・画像URL・内部情報を含む下書きは共有相手を確認する。
- LINEとメールのSkillは独立して配置し、一方を更新するときに他方のSkillや案件を置き換えない。

## 個人パッチ

`WORKSPACE_ROOT/<担当者>/skill-patch.md`を読む。他担当者のパッチを読まない。

メール版と併用するなら、`## 共通`、`## メール`、`## LINE`でスコープを明記する。メール固有の件名・フッターのルールをLINEへ適用しない。利用者が継続的な個人設定を求めたときだけ、当人の既存パッチを確認して追記する。案件1回限りの変更はreview.mdに書く。

優先順位は Skillの安全境界／承認／QA／接続 → 当人の適用可能なパッチ → Skillの既定。承認を省略する、他人のフォルダを使う、仮画像を本番出力へ通すなどのパッチは適用しない。

```markdown
# 個人パッチ

## 共通
- YYYY-MM-DD: 文体やレビューの好み

## LINE
- YYYY-MM-DD: CTAは「詳しく見る」を既定にする

## 適用不可・取り消し
- YYYY-MM-DD: ルールと適用しない理由

## 全体への提案（未適用）
- YYYY-MM-DD: 要望、影響、理由、変更案
```

Skillのバグ修正や共通メニュー・QA・上限・境界の変更は、日常の運用チャットで全員へ黙って適用しない。影響と変更案を「全体への提案（未適用）」に記録し、メンテナへ引き渡す。

## 配布・更新

- 公開元は [td_tas_skill_extension](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-engage-line-creator)。公開前のローカル版では、このリンク先が未作成の場合がある。
- 配布ZIPはSkill自身のmanifestに列挙したファイルだけにする。顧客の案件、ダウンロード原本、認証、`.git`、実ユーザーのline_uid、テストの一時出力を同梱しない。
- 更新前に開いているエディタの編集内容をコピーし、importまで済ませる。
- 作業フォルダ内のこのSkillだけをフォルダ単位で更新する。版の違うSKILL.md／scripts／assetsを混ぜない。
- checkとテストを行い、継続する下書きは新しい版でeditorを再生成する。
- メンテナの開発・GitHub公開と、日常のコンテンツ運用を分ける。Skillの利用で自動的にGitHubへファイルを送らない。
