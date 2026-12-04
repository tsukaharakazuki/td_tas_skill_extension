# 公開・配布手順（未実施）

公開先は利用者指定の既存リポジトリ。
https://github.com/tsukaharakazuki/td_tas_skill_extension

独立GitHubリポジトリ・GitHub Pages・実データビューアーは作らない。

## 現在の作業場所

このtd-golden-pathフォルダは設計用のローカル作業物で、公開先リポジトリのcloneではない。
ルートのDESIGN.mdに対する方針から、実装雛形は既存のtd-ad-purchase-analytics等に合わせ `templates/project/` にまとめた。
実行中に作る顧客設定・データ・HTMLは、インストール済みSkillの中ではなく別のプロジェクトへ保存する。

## 公開配置

```text
td_tas_skill_extension/
├── .claude-plugin/marketplace.json  # 既存ファイルへ登録を追加
├── README.md                       # Skill一覧へ追記
└── td-golden-path/
    ├── SKILL.md
    ├── README.md / DESIGN.md / VALIDATION.md
    ├── marketplace-entry.json      # マージ用の登録1件
    ├── references/
    ├── templates/project/
    ├── examples/                   # 架空データだけ
    ├── scripts/
    └── tests/
```

## 確認した登録形式

既存marketplace.jsonはplugins配列を持ち、各登録はname、description、source="./"、strict=false、skills=["./<folder>"]の形式。
本Skillの登録候補は `marketplace-entry.json`。既存配列の他Skillを消したり上書きしたりしない。
登録例があるだけではインストール済み・公開済みにはならない。

## 公開前チェック

1. 実装段階か設計プレビューかを明示する。現版は設計版であり、本番稼働をうたわない。
2. 公開先の最新mainとREADME・marketplace構造を再確認する。作業ブランチを切り、このフォルダを配置する。
3. 既存Skillの内容・登録順・descriptionを無関係に変えない。
4. 自動テスト、リンク、設定例、HTML表示、実装済みならTD少期間QAを確認する。
5. 顧客設定・実テーブル名・個人情報・認証情報・実データHTML・実行ログ・ローカルパスが公開ファイルに混ざらないか確認する。
6. td-sql-workflow-referenceとtd-tas-dashboard-templateは兄弟パッケージとして参照。未導入時の取得方法を案内する。
7. 配布HTMLに使う公式テンプレートの参照revisionを固定し、ブランド表記と出典を維持する。
8. READMEへ目的・入力2モード・制限・導入例を追加し、marketplace-entryを既存pluginsへ重複なくマージする。
9. 利用者の明示承認後にcommit・push・PR／公開する。公開先を聞いたことだけをpush承認としない。
10. commit・PRの帰属はTreasure Workとする。

## 公開物に入れないもの

- 顧客固有config/project.json、生成params.yml、顧客向けMEMORY.md。
- エクスポートJSON、注文・顧客ID、実テーブル名、API key。
- 実データ入りHTML、顧客run記録、撮影画面の個人情報。
- venv/node_modules・ダウンロードした未確認コード。

テンプレートとして配布するMEMORY.mdは空のひな形であり、実運用の記録ではない。

作成: Treasure Work
