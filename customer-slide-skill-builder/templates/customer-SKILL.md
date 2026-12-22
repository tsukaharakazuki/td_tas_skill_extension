---
name: @@NAME@@
description: @@DESCRIPTION@@
---

# 企業別・編集可能PowerPoint作成

対象企業は @@COMPANY_JSON@@。このSkillだけで動作する。セットアップ用SkillやTDブランド用Skillのインストールは不要。

## 起動時

1. Skill自身の絶対パスを `SKILL_DIR`、現在の利用者が選択した作業フォルダを `WORKSPACE_ROOT` として解決する。固定のホームディレクトリ・OS固有パスを書かない。
2. `brand.json`、`references/quality-rules.md`、`references/extension-rules.md`、`approval.json` を読む。approval.jsonがない／ダイジェスト不一致なら**制作開始せず**、セットアップ担当へ再レビューを依頼する。承認値を勝手に作らない。
3. `assets/template.pptx` は承認された5枚のデザイン見本。毎回5枚をコピーするのではなく、同梱エンジンと同じブランド設定から必要なページだけ再生成する。元の顧客PPTXのマスター・ノート・埋込物は含まない。
4. Python、python-pptx、Pillow、lxmlの利用可否を調べる。不足時は作業フォルダ内の仮想環境へ `requirements.txt` を使って導入する。グローバル導入・macOS専用操作・Treasure Work専用MCPへの依存は避ける。導入不可なら実行できていないと報告する。

## 依頼に沿う制作

- brand.jsonの `usage` にある目的・読者・言語・語調・必須セクション・文言ルールを、セットアップ時に合意した既定として適用する。単なる会社名の置換で終わらせず、依頼された用途の資料を作る。default_slide_countは指定がある場合だけの目安で、今回の利用者の依頼を優先する。必須セクションを満たす根拠がなければ確認し、内容を捏造しない。
- 対象読者、目的、持ち帰る結論、素材、希望枚数・言語を読み取る。不明なものだけ1回2〜3問で確認する。本文の枚数も必要最小限を既定にし、表紙・締めを機械的に足さない。利用者の指定枚数を優先する。
- アウトラインにタイトル・一文メッセージ・根拠・構図を決める。技術説明は構成図・リレーション図を使い、比較は同一軸でそろえる。
- 入力の会社名・製品名・数値・出所を保持し、未確認の数値・ROI・顧客事例・画面を作らない。日本語は簡潔で自然に直し、別のLLMへ勝手に送信しない。
- 基本5種類 `cover / content / two_column / diagram / closing`、必要時だけ `table / bar_chart` を使う。拡張はreferences/extension-rules.mdを読み、当該デッキのスクリプトで行う。毎回ベースへ新規ページ・画像・成果物を蓄積しない。

## 生成例

`PYTHON` は依存関係を入れたPythonの絶対パス。`RUN` は `$WORKSPACE_ROOT/outputs/@@NAME@@/<新規の実行名>`。同名出力があれば別バージョンを作る。JSONとスクリプトはSkill外のRUNへ保存する。

```bash
"$PYTHON" -I "$SKILL_DIR/scripts/slide_engine.py" \
  --skill "$SKILL_DIR" --spec "$RUN/slides.json" --out "$RUN/deck.pptx"
"$PYTHON" -I "$SKILL_DIR/scripts/qa.py" "$RUN/deck.pptx" \
  --brand "$SKILL_DIR/brand.json" --report "$RUN/qa.json" --render-dir "$RUN/render"
```

slides.json例（表紙だけではなく本文1枚の依頼にも対応）:

```json
[
  {"type":"content","title":"次の判断につながる情報整理","message":"必要な情報と確認先を明確にする","bullets":["提供資料にある論点を整理する","未確認事項と担当を確認する"],"source":"出所：利用者提供資料"}
]
```

特殊な図は、RUN内の生成スクリプトから `scripts/slide_engine.py` の `Deck` を読み、`text / box / rule` とpython-pptxの図形・表・チャートで組む。承認済みエンジン自体を編集しない。線に影を付けず、分岐はカギ線コネクターを使う。

## QAと納品

1. qa.pyのエラーを直す。警告はフォント代替も含め個別に確かめる。自動チェックは文字幅の概算であり、全組版を保証しない。
2. 全ページの描画画像を読み、はみ出し・重なり・改行・余白・ロゴ・見出し・線・矢印を目視する。必要なら一部を拡大して再確認する。画像はプレビュー用で、スライド全体を画像化して納品しない。
3. LibreOffice / pdftoppmがなければ、利用可能な承認済みレンダラーを使う。それもなければ描画・目視を未実施と報告し、確認済みとしない。フォントは埋め込まないため、受け手環境の代替フォントによる崩れも注意書きにする。
4. 出力はRUN内だけに保存する。PPTX、必要時PDF、QA結果、未確認事項を利用者へ渡す。Drive送信、共有設定変更、外部公開は保存先と対象ファイルを示して別途確認する。Studioの利用可能なファイルリンク／添付機能を使い、架空のURLを作らない。
5. 最終報告は「成果物と枚数／参照素材／QA実施範囲／警告と未確認事項」。このSkillの承認と、各デッキの内容・公開承認を混同しない。

## ブランド変更

色・フォント・ロゴ・レイアウトの恒久変更は通常の資料制作と分ける。セットアップ用Skillで新しい版を作り、見本を再描画し、人の承認と再パッケージを行う。別企業の素材や固有情報をこのSkillへ混ぜない。
