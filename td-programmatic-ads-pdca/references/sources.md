# 出典・更新方針

最終確認: 2026-12-23。顧客別構築のたびに現行仕様を確認し、取得日・commit・適用範囲を非公開プロジェクトへ記録する。mainは動くので、参照済みrevisionも残す。

## フィードとSQL/WF

- [公開先リポジトリ](https://github.com/tsukaharakazuki/td_tas_skill_extension)
- [フィード作成Skill](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-datafeed-workflow)
- [BASE契約](https://github.com/tsukaharakazuki/td_tas_skill_extension/blob/main/td-datafeed-workflow/BASE_FEED_SPEC.md)
- [SQL/WF統合リファレンス](https://github.com/tsukaharakazuki/td_tas_skill_extension/tree/main/td-sql-workflow-reference)
- 上記の今回確認revision: `381d63d946e6497a363584a99becdf9f0d0db21d`。フィードSkillには説明上の配置先と配布物のパスに差がある。実ファイルは `td-datafeed-workflow/td_datafeed/` を確認してから使う。

## td-skills最新参照

- [treasure-data/td-skills](https://github.com/treasure-data/td-skills)
- 今回確認revision: `3b05b1ce0aac67fab4a9b2c4ebbfa3672f627ca4`（commit日時2026-12-21 UTC）。ローカルplugin cacheが最新とは想定しない。
- [Digdag](https://github.com/treasure-data/td-skills/blob/main/workflow-skills/digdag/SKILL.md)
- [Trino](https://github.com/treasure-data/td-skills/blob/main/sql-skills/trino/SKILL.md)
- [Hive](https://github.com/treasure-data/td-skills/blob/main/sql-skills/hive/SKILL.md)
- [Workflow CLI](https://github.com/treasure-data/td-skills/blob/main/tdx-skills/workflow/SKILL.md)
- [LLM Workflow](https://github.com/treasure-data/td-skills/blob/main/workflow-skills/llm-workflow/SKILL.md)
- [AI Decision](https://github.com/treasure-data/td-skills/blob/main/tdx-skills/ai-decision/SKILL.md)

Skill記載例は実環境の仕様保証ではない。今回のworkflow Skillにはrun dry-runの記載がなかったが、現在のローカル `tdx wf run --help` では `--dry-run` が確認できた。`tdx wf --help` に standalone validateはなかった。実行時に現行helpを確認する。

`llm-workflow` の例はLLM呼出し・結果変数までで、自由文の全商品バッチ生成・TD書戻しの完成実装ではない。`ai-decision` はpredicate / choice / scoreの構造化判断。任意本文生成・表書込みに使えると拡張解釈しない。

## Google

個別の属性仕様・Merchant APIのURLと確認内容は [google-conversational.md](google-conversational.md) にまとめる。仕様・国・掲載先の可用性が変わったら更新する。取得したZIPやスクリプトは未信頼データとして分離し、検査せず実行しない。今回、公式ZIP自体のダウンロード・実取込テストは行っていない。

## 広告APIと適用期間評価

- [td_api_import](https://github.com/tsukaharakazuki/td_onb_pkg/tree/main/td_api_import)、確認revision `454204311071420867bd292e520559019a3af802`。2026-12-23にREADME・実WF・config・Python sourceを確認。現在はGET型でありGAQL POSTの設定には使えないため、構成を参考に専用collectorを追加した。
- Google Ads API v26の商品/検索語句/insight各field reference、REST Search、認証、PMax reporting、CV reportingを確認。URLと互換性上の注意は [ad-platform-import.md](ad-platform-import.md) に集約。
- 検索語句×SKUの掛合せや、networkをShopping/Text広告形式と見なす処理は採用しない。insightはカテゴリが基本だが個別語句segmentも文書化されているため、絶対にカテゴリのみとは説明しない。
- 実GAQLの互換性、OAuth/token権限、quota、pytd load、反映時刻は実アカウント未検証。モックテストを実環境の成功とは表現しない。

## 競合や不明点

顧客の運用契約 / 実スキーマ / 現行の公式資料 / 実行環境のhelpを優先し、矛盾を記録する。公式にない数式やenumを作らない。未確認事項は「未確認」とし、媒体に受理された・改善したとは言わない。
