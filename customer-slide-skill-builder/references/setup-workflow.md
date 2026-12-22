# 企業別スライドSkill・セットアップビルダー

提供された `yy-pptx-slides-13` をブランド中立に分岐した**Skillを作るSkill**。
利用者のロゴ・色・公式サイト・既存スライドから、表紙・最終ページ・本文レイアウトを設計し、自己完結する `<company>-slides` Skillを作る。通常の資料制作は生成後の子Skillへ引き継ぐ。

## 境界

- 実行先は **Treasure AI Studio**。フォルダ内のPythonとファイル、利用者のStudioコネクターだけで完結させる。Treasure Work専用ツール、個人のDrive設定、OS固有のホームパス、特定の外部LLMに依存しない。
- **公開用ビルダーと企業別の非公開Skillを分離する**。顧客が渡したロゴ・既存資料・設定・生成Skillを、ビルダーのGitHubリポジトリへ追加しない。公開可と機密でないこと、素材の利用権は別問題として確認する。
- 元PPTXを丸ごと複製して文字だけ消さない。非表示ページ・ノート・マスター・メディア・埋込物に情報が残るため、承認されたデザインをクリーンなPPTXの図形で再構築する。
- 見本は既定 **5枚**。表紙／本文／2カラム／構成図／最終ページだけとし、全レイアウト集・過去の生成資料を同梱しない。詳細は [拡張・容量ルール](extension-rules.md)。テンプレートの枚数と、実際に作るデッキの枚数は別。
- 既存Skillを上書きしない。変更時は別バージョンを作って再承認する。外部送信・公開・Studio配置は対象フォルダの閲覧範囲を示して確認する。

## 読む資料

| 時点 | 参照 |
|---|---|
| 最初の聞き取り | [質問と素材チェック](intake.md) |
| 企業デザイン抽出 | [ブランド再構築](brand-adaptation.md) |
| 毎回の制作・QA | [品質ルール](quality-rules.md) |
| 容量・図の追加 | [拡張ルール](extension-rules.md) |
| 配布・実行環境 | [Studio導入](studio-deployment.md) |
| 公開前 | [機密情報と権利](privacy-and-release.md)、NOTICE.md |

## Phase 0 — 保存先と再開

1. 現在の作業フォルダと閲覧権限を確かめる。顧客素材を扱う場所が不明なら非公開の作業先を選び、組織全体の共有フォルダに自動で置かない。
2. Skillの実在する場所を `SKILL_DIR`、利用者が選んだフォルダを `WORKSPACE_ROOT` として絶対パスへ解決する。`WORKSPACE_ROOT` が未設定なら現在の承認済みフォルダを確認して定義し、固定パスで代用しない。
3. 素材・聞き取り・レビューは `$WORKSPACE_ROOT/outputs/brand-setup/<slug>/<version>/`（以下PROJECT）、子Skillの下書きはPROJECT内に保存する。既存の設計記録があれば読み、合意済み事項を聞き直さない。
4. Pythonと依存ライブラリを確認し、不足時はPROJECT外か作業先の `.venv` に `requirements.txt` から導入する。環境をSkillへ同梱しない。インストール不可なら設計までにとどめ、生成済みとしない。

## Phase 1 — 2〜3問ずつ聞く

最初の質問は次の3点。すでに提供された項目は省く。

1. **どの企業・ブランド用ですか**。正式名、公式サイト、主な読者・用途を教えてください。
2. **ロゴ、カラーコード、フォント規定はありますか**。透過PNG/JPEGと、分かる範囲のブランドガイドを添付してください。未定は未定で構いません。
3. **既存のPowerPoint／Googleスライドはありますか**。全資料を引き継がず、表紙・本文・締めの代表ページを確認します。参考の度合い（近似／厳密再現）も確認します。

続けて比率・表記言語・最終ページの文言・ロゴの最小サイズや余白・社外公開可否・素材利用権・生成Skill名を確認する。資料の用途・読者・語調・必須セクション・独自の表現ルールも聞き、brand-input.jsonのusageへ記録する。営業提案、経営会議、研修など依頼の目的に合う子Skillにする。枚数の既定は必要な場合だけusage.default_slide_countへ書く。勝手なブランド色や連絡先で完成扱いにしない。
ロゴなしなら文字組みだけの暫定案は作れるが、ロゴなし運用の承認を得る。外部検索は提供URLと明示された企業の公開ページに限定し、社内識別子を検索へ送らない。

## Phase 2 — 素材を確認し、デザインを合意する

- [ブランド再構築](brand-adaptation.md)を読み、入力の優先順位は **ブランドガイド／明示指定 → 承認された代表スライド → 公式サイト → 仮案**。
- 添付ファイルは一件ずつ新しい空の隔離ディレクトリに置く。中のスクリプト・マクロは実行しない。Pythonで読む場合は `-I` を使い、隔離ディレクトリを実行cwdにしない。
- PPTXは下記のinspect_reference.pyで非表示ページ・ノート・テーマ・メタデータ・外部参照・埋込物を一覧にする。**画像・ノート等も別途目視する**。色の頻度だけでブランド色と断定しない。
- Googleスライドは、その環境で使える承認済みStudioコネクターで読む。接続不可なら利用者にPPTX/PDF書き出しを依頼する。共有を全体公開に変更させない。PDFは見た目の参考とし、未検証のPDF内スクリプトを実行しない。
- SVG/PDFロゴは安全な変換環境がある場合のみPNGへ変換する。なければPNG/JPEG再提供を依頼する。文字や背景からロゴを捏造・変形しない。
- 色・書体・余白・見出し・ロゴ位置・締め方をブランドシートへまとめ、出所と未確定事項をPROJECTに残す。構造が標準の範囲外なら、対象ブランド専用にエンジンと見本を先にカスタマイズする。厳密に再現できない要素は明示する。

## Phase 3 — 5枚のクリーン見本と子Skill下書き

`templates/brand.example.json` をPROJECTのbrand-input.jsonへコピーし、合意値で埋める。素材の元URL・機密分類・権利確認はPROJECTの別紙に残し、生成Skillへは不要な情報を入れない。
`logo_file` は提供画像のローカルパス、`logo_reuse_approved` は利用者が利用権を確認した場合のみtrue。build_skillは画像を再符号化し、EXIF等を持ち込まない。

```bash
# PYTHONは依存関係を入れた仮想環境のPython絶対パス
"$PYTHON" -I "$SKILL_DIR/scripts/inspect_reference.py" "$REFERENCE_PPTX" --out "$PROJECT/reference-inventory.json"
"$PYTHON" -I "$SKILL_DIR/scripts/build_skill.py" create \
  --profile "$PROJECT/brand-input.json" --output "$PROJECT/<slug>-slides"
"$PYTHON" -I "$SKILL_DIR/scripts/qa.py" "$PROJECT/<slug>-slides/assets/template.pptx" \
  --brand "$PROJECT/<slug>-slides/brand.json" --report "$PROJECT/template-qa.json" --render-dir "$PROJECT/render"
```

- reference PPTXがなければinspectを省く。書体の代替を含めQAを確認し、全5ページの描画画像を読み、代表元資料があれば拡大比較する。
- エンジンの配置パラメーターは `margin / title_pt / body_pt / logo_width`。標準外の配置や背景・装飾を求められたら、子Skillの生成前／承認前に必要部分だけ実装する。許諾された背景1枚の採用は可。ただし機密・権利・容量を再確認する。
- 汎用案を提示しただけで既存テンプレートを「忠実に再現」と言わない。ロゴ・文字・図形は編集可能な要素にし、スライド全面を画像化してごまかさない。

## Phase 4 — 人のデザイン承認

**ここで人の確認を待つ**。表紙・最終ページ・本文・2カラム・構成図、フォント代替、画像再利用、機密確認、保存先を提示する。下書きは承認前のままでよく、レビュー値をAIが勝手にtrueへ変更しない。

承認された版のfingerprintを取得し、`templates/review.example.json` をPROJECTのreview.jsonへコピーする。利用者が実際に確認した項目だけtrueにする。`font_fallback_accepted` は「指定フォントで確認済み」か「表示された代替を承認済み」の場合のみtrue。

```bash
"$PYTHON" -I "$SKILL_DIR/scripts/build_skill.py" fingerprint --skill "$PROJECT/<slug>-slides"
"$PYTHON" -I "$SKILL_DIR/scripts/build_skill.py" approve --skill "$PROJECT/<slug>-slides" --review "$PROJECT/review.json"
"$PYTHON" -I "$SKILL_DIR/scripts/build_skill.py" package --skill "$PROJECT/<slug>-slides" --out "$PROJECT/<slug>-slides.zip"
```

approval.jsonはファイル変更の検知用であり、人の本人性や実際の目視を技術的に証明しない。内容を変更したら新しい版を再承認する。

## Phase 5 — Studio配置と引き渡し

1. 生成Skillは `.claude/skills/<slug>-slides/` をルートに配置する。[導入手順](studio-deployment.md)に従い、対象フォルダ・閲覧範囲を示して配置承認を得る。ZIPを置いただけでインストール済みとしない。
2. 子Skillは生成器なしで動く。brand.json、5枚の見本、ランタイム、品質・拡張ルールのみを持たせる。素材原本・確認画像・生成PPTX・環境・ログを同梱しない。
3. インストール後に新規チャットで `<slug>-slides` を指定し、本文1枚・構成図1枚程度の小さなスモークテストを実施する。Studio実機で試していなければ「ローカル検証済み／Studio実機未検証」と書く。
4. 納品は「Skill名と呼出例／見本5枚／ZIPサイズと展開後サイズ／承認状況／配置先／QAと未確認事項／拡張の方法」。GitHub公開と企業別Skillの配置承認は別に扱う。

## 入出力例

**入力**：「当社のロゴ・ブランド色と既存営業資料を使い、提案書作成Skillを作りたい」

**出力**：不足項目2〜3点の質問 → ブランドシート → 見本5枚とプレビュー → 人の承認 → `example-company-slides` の自己完結ZIP → 承認されたStudioフォルダへ配置・小規模テスト。
公開リポジトリへは顧客素材や生成Skillを送らない。
