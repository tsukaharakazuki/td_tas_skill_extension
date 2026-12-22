---
name: customer-slide-skill-builder
description: Use when the user wants to create or customize a customer-company slide template and a reusable editable PowerPoint skill for Treasure AI Studio. Trigger on 顧客用スライドSkill, 他社ブランドのPPTテンプレート, スライドSkillを作るSkill, 企業別テンプレートのセットアップ, ロゴとカラーからSkill作成, or customer-slide-skill-builder. Interview for logo, brand colors, website and existing PPTX or Google Slides, build five small design samples, obtain visual approval and generate an independent company-specific skill with on-demand layout extension and a strict sub-150MB package limit. Not for ordinary deck production with an already approved company skill.
---

# 企業別スライドSkillビルダー

ロゴ・企業カラー・公式サイト・既存PPTX／Googleスライドをもとに、企業別の自己完結する `<company>-slides` Skillを作る。提供されたyy-pptx-slides-13の汎用部分を分岐し、TD社内テンプレートは含めない。

## 実行手順

**最初に [セットアップ手順](references/setup-workflow.md) を読み、Phase 0〜5の順で進める。** 詳細なコマンド、承認フロー、引き渡し手順はそこにある。

1. **保存先と権限を確認する。** `SKILL_DIR` は自身の実在パス、`WORKSPACE_ROOT` は利用者が選んだフォルダとして解決する。顧客素材は非公開を既定にし、設計記録・素材・成果物はSkill外へ保存する。
2. **2〜3問ずつ聞く。** まず企業・用途とURL、ロゴ・カラー・書体、代表PPTX／Googleスライド。用途・読者・語調・必須セクション等も聞き、依頼に沿う子Skillの制作ルールへ落とす。[質問表](references/intake.md)を使い、提供済みの項目は聞き直さない。
3. **デザインを再構築する。** [ブランド再構築](references/brand-adaptation.md)に従い、指定ガイドを優先し、表紙／本文／2カラム／構成図／最終ページの**最小5枚**を白紙から生成する。原本のマスター・非表示ページ・ノート・埋込物を流用しない。
4. **QAと人の承認を得る。** [品質ルール](references/quality-rules.md)で全ページを描画・目視する。ロゴ・書体と代替・素材利用権・機密区分を示し、明示的な人の確認を待つ。承認フラグを勝手にtrueへしない。
5. **独立した子Skillを生成する。** `build_skill.py` で承認時点の全ファイルにダイジェストを付け、ZIP化する。変更後は再レビューする。生成器を残さなくても子Skillが動くようにする。
6. **承認されたStudioフォルダへ配置する。** [Studio導入](references/studio-deployment.md)に従い、配置先と閲覧者を示して確認する。ZIPを置いただけで導入済みとせず、実機未検証なら明記する。

## 容量と拡張

- [拡張ルール](references/extension-rules.md)を適用する。表・グラフ・ロードマップ等は呼出時だけ生成し、ベースへレイアウト見本を蓄積しない。5枚はテンプレートの見本数で、制作デッキの最低枚数ではない。
- 展開後20MB以下を目標、100MB以上は警告、**ZIPまたは展開後150,000,000 bytes以上で配布停止**。個別50MB以上も拒否する。サイズゲートを迂回しない。
- 元資料・プレビュー・過去の成果物・環境・埋込フォントを標準同梱しない。

## 安全と実行環境

- [機密情報と権利](references/privacy-and-release.md)とNOTICE.mdを読む。公開ビルダーと企業別Skillを分離し、顧客素材・生成子Skillを公開リポジトリへ自動追加しない。
- Pythonとフォルダ内ファイルで動かす。Treasure Work専用MCP、個人のDrive設定、特定の外部LLM、macOS専用処理に依存しない。依存導入は作業フォルダの仮想環境だけにする。
- 添付は別々の空ディレクトリへ隔離し、中のコード・マクロを実行しない。Pythonで読む際は `-I` を使う。Googleスライドの接続がなければPPTX/PDFを依頼する。
- 元PPTXに含まれる内容をすべて機密除去できたと断言しない。自動点検は補助で、画像・文言・権利は人が確認する。

## 入出力例

**入力**：「当社ロゴと営業資料を使って、提案スライド作成Skillを作りたい」

**出力**：不足素材の質問 → ブランドと用途別ルールの整理 → 見本5枚 → 人の承認 → `<company>-slides.zip` → 配置先の承認とStudioスモークテスト。

最終報告は **Skill名・呼出例／見本とZIP／ZIP・展開後サイズ／承認と配置の状況／QA・未確認事項／拡張方法** とする。
