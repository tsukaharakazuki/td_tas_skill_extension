# td-claude2tdx-connect

Treasure AI の公式 CLI **[tdx](https://tdx.treasuredata.com/)** を使って、Claude から Treasure Data を操作するプラグイン。

クエリ、スキーマ確認、CDP セグメント、ジャーニー、Engage、ワークフローの push / run まで、tdx が扱えるものはひととおり操作できます。API キーは利用者の PC 上のファイルに置いたままで、会話履歴には残りません。

接続を確立するときに、お客様の方針に合わせて次の2つを決めます。

- **導入プラン** — tdx をどこから入れるか。`registry.npmjs.org` を許可できない環境でも使えます
- **操作範囲** — tdx で何をしてよいか。例: SQL は実行できるが、ワークフローの更新はできない

---

## 技術・バージョン・パッチ管理台帳

**最終確認日: 2026-12-17（JST）／台帳作成: Treasure Work**

この節を今後の更新確認の入口にします。機械可読の値と公開日時は [security-inventory.json](references/security-inventory.json)、初回診断は [12/03の記録](references/security-review-2026-12-03.md)、強制移行は [12/04の記録](references/security-migration-2026-12-04.md)、12/17の更新は [更新記録](references/security-update-2026-12-17.md) が根拠です。

> **日付・適用範囲の読み方**
> - **上流最新版・公開日**: 提供元が公開した版とその日付。通常リリースとセキュリティリリースは別物です。npmの公開日はUTC表記です。
> - **採用・検証版**: 今回の分離した試験環境・生成bundleで確認した版。全利用者のPCに入っている版ではありません。
> - **本パッチ適用日**: ソース／試験用成果物へ変更を組み込んだ日（JST）。GitHubへの反映状況はcommit・branchで確認し、配布済み環境への導入とは別に扱います。実環境への導入は未実施です。
> - **OS提供ツールのパッチ適用日**: 今回は変更せず、提供元の更新履歴も未取得なので **未確認**。古い版番号だけでバックポート済み／未修正を断定しません。
> - **npm監査0件はnpm依存だけの結果**です。Bash・Python・curl・OpenSSL・OS・SaaSまで安全だという意味ではありません。

### 使用している言語・仕組み

| 種類 | 使用箇所・役割 | 更新の単位・管理者 |
|---|---|---|
| Bash | setup / guard / curlクライアント / bundle・キット作成の5本の `.sh` | 本プラグインのコードと、実行環境のBashを別管理。zshはsource互換性の確認対象で必須ではない |
| JavaScript / Node.js（ES Modules） | `verify-tdx-runtime.mjs` と実tdxの実行。tdx上流はTypeScript由来の配布JS・型定義を含む | Node.js本体とnpmライブラリ。独立したTypeScriptコンパイラはこのプラグインには導入しない |
| Python 3（標準ライブラリのみ） | プランDの任意のJSON整形、回帰テスト、更新確認スクリプト | 実行環境側。`python3 -I` で作業フォルダの同名モジュールを読み込まない |
| C/C++等のネイティブ部品 | Node/V8/OpenSSL・curl等の上流実装。PerlはOSの`shasum`を使う場合の間接依存 | 本プラグインに独自のネイティブソースやコンパイラは同梱せず、Node／OS提供元の更新で管理 |
| SQL（TD Trino / Hive） | クエリ文字列をTDへ送り実行 | SQLは言語。エンジンはTD側の管理で、ローカルにDBエンジンを同梱しない |
| JSON / YAML / Markdown / `.dig` | 設定・lockfile・SBOM・SKILL・README・Workflow定義 | データ形式。パーサーの版は下表、ホスト側の仕様は各提供元で確認 |
| REST / HTTPS / TLS・APIキー | TD API通信。curlとtdxで実装経路が異なる | TD側の権限と、クライアント／CA証明書／ホストのTLS更新を別管理 |
| npm overrides / package-lock / 公開待機 | 修正版の完全固定・依存解決の再現性・新しいパッケージの待機 | `tdx-runtime-package.json` と各bundleのlockfile |
| レジストリ署名・provenance / npm audit / CycloneDX SBOM | 改変・既知のnpm脆弱性・依存部品一覧の確認 | ビルド／導入時。署名・監査不能・High以上・互換性失敗時は停止 |
| tar/gzip・zip / SHA-256 | オフライン一式／顧客キットと転送時の整合性 | **npmのtarとOSのtarは別物**。SHA-256は真正性や脆弱性不在の証明ではない |
| 操作ポリシー・書込確認・監査ログ | コマンド分類、`TD_ALLOW_WRITE=1`、記録不能時の遮断 | ローカルは誤操作防止。最終的な権限境界はTD側のPolicies |
| ホストアプリ・TD SaaS | プラグイン起動、API・Workflow・CDP等 | 提供元管理。版・適用日時はこのリポジトリからは確定できず未確認 |

### 言語ランタイム・OSツールの採用版と上流最新版

「最新セキュリティ版」は公式に確認できたものだけを記載します。**上流最新版へ自動更新したわけではありません。**

| 対象 | 今回の採用・観測版 | 上流最新版／公開日 | 直近のセキュリティ修正・本パッチの状態 | 確認先 |
|---|---|---|---|---|
| Node.js 22 LTS | 下限**22.24.0** | 22.24.0／2026-12-07（index） | 12/17に下限を更新。セキュリティ告知12/09（High含む17件）。11月の22.23.5では不足 | [公式release index](https://nodejs.org/dist/index.json)・[12月告知](https://nodejs.org/en/blog/vulnerability/december-2026-security-releases) |
| Node.js 24 LTS | 下限**24.24.0**。**24.24.0で実ビルド検証** | 24.24.0／2026-12-07（index） | 公式SHASUMS照合のうえ隔離配置し、12/17にビルド・互換性を検証。**Treasure Work同梱Nodeは v24.22.1で下限未満**（アプリ提供元の更新が必要。こちらでは変更していない） | [12月告知](https://nodejs.org/en/blog/vulnerability/december-2026-security-releases) |
| Node.js 26 LTS | 下限**26.15.0**。26系の実ビルド検証は未実施（版判定のみ） | 26.15.0／2026-12-07（index） | 12/17に下限を更新。告知12/09 | [公式release index](https://nodejs.org/dist/index.json)・[12月告知](https://nodejs.org/en/blog/vulnerability/december-2026-security-releases) |
| npm | **11.21.3**（試験用Node同梱） | **12.2.3／2026-11-18 UTC** | 12系への更新は未実施。公開待機例外を扱えるnpmが必要 | [配布情報](https://registry.npmjs.org/npm) |
| Bash | OSの**3.2.57**で検証 | **5.3.20／2026-09-15**（patch 20告知） | 上流の最新security専用版は未特定。OS版の適用日は未確認・今回変更なし | [公式patches](https://ftp.gnu.org/pub/gnu/bash/bash-5.3-patches/) |
| Python | OSの**3.9.6**で検証 | **3.15.2／2026-10-25**（security release） | **3.9は2025-10-31に上流EOL**。OS提供元の対応状況は未確認。今回変更なし | [公式release](https://www.python.org/downloads/release/python-3152/)・[support](https://devguide.python.org/versions/) |
| curl / libcurl | OSの**8.7.1** | **8.23.0／2026-10-14**（security fixesを含む） | OS提供元パッチ・CA更新日は未確認。今回変更なし | [releases](https://curl.se/docs/releases.html)・[security](https://curl.se/docs/security.html) |
| OpenSSL（PATH上のコマンド） | **4.0.3** | **4.1.1／2026-12-01**。4.0系の修正版は4.0.4 | 新しいsecurity releaseあり。今回コマンドを更新していない。Node同梱ライブラリとは別 | [公式advisory](https://openssl-library.org/news/secadv/20261201.txt) |
| LibreSSL（OS版コマンド／curl表示） | **3.3.6** | **4.4.1／2026-11-11**（security fixを含む） | OS提供元の対応状況・適用日は未確認。今回変更なし | [公式](https://www.libressl.org/)・[release notes](https://ftp.eu.openbsd.org/pub/OpenBSD/LibreSSL/libressl-4.4.1-relnotes.txt) |
| OSのtar / libarchive | bsdtar **3.5.3**／libarchive **3.7.4** | libarchive **3.8.11／2026-10-30**（security/bugfix） | npmのtar 8.1.9に移行しても、このOSライブラリは更新されない。適用日は未確認 | [release](https://github.com/libarchive/libarchive/releases/tag/v3.8.11)・[advisories](https://github.com/libarchive/libarchive/security/advisories) |
| Info-ZIP Zip | Apple変更版**3.0** | **3.0／2008-07-07** | 同じ版番号でも安全性／ベンダーパッチ日は未確認。上流の最新security専用版も未特定 | [公式Zip](https://infozip.sourceforge.net/Zip.html)・[FAQ](https://infozip.sourceforge.net/FAQ.html) |
| OS基本コマンド | `find` / `awk` / `sed` / `grep` / `sort` / `tr` / `cut` / `head` / `tail` / `date` / `mktemp` / `wc` / `timeout` 等 | BSD/GNU混在のため一つの最新版は定義しない。各OSパッケージで確認 | OS提供元の適用日は未確認。`sha256sum`が無い環境の`shasum`はPerl実装で、Perlの版も実行環境側で確認 | [Apple security](https://support.apple.com/100100)／利用Linuxのsecurity tracker |

Nodeのセキュリティ版は22.24.0 / 24.24.0 / 26.15.0。**公式告知は12/09**、release indexの公開日は12/07で表記差があるため混同しません。11月の22.23.5 / 24.22.3 / 26.13.1は下限から外しました。27系はalphaで、採用対象外です。Bash patch 20も告知日9/15とFTPのタイムスタンプ9/14を区別します。

**Nodeに同梱される主な部品（24.24.0で12/17に`process.versions`から実測）**: OpenSSL **3.5.10**、libuv **1.52.1**、zlib **1.4-02826db**、Brotli **1.2.1**、Node内蔵undici **7.30.4**、V8 **13.6.233.17-node.66**。独立した最新版の確認・適用は未実施で、原則Nodeの配布更新で置き換えます。下表のnpm版undici 8.14.1とは別物です。

> **確認を優先する項目**
> 1. **Python 3.9のEOL**: 上流では修正が出ません。OS提供元の保守状況を確認し、対応するPythonへ移す判断が必要です。
> 2. **Node内蔵OpenSSL**: 24.24.0で3.5.10を確認（12/17、`process.versions`）。CVE-2026-120666はLowでAES-SIVへのAAD追加順という条件付き。通常のtdx HTTPS通信への影響は未確認で、直ちに悪用可能とは断定しません。`openssl`コマンドを上げてもNode内蔵は変わりません。
> 3. **PATH上のOpenSSL 4.0.3、OSのcurl / LibreSSL / libarchive / Bash**: ベンダーのバックポート・適用履歴を確認します。12/01のOpenSSL advisoryには4.xのECH等の条件付き問題もあり、当該機能の使用有無を別途評価します。

### tdxとnpmライブラリ一覧

既定tdxは **2026.10.10（公開2026-10-27 UTC）**、npmのlatestタグは **2026.12.3（公開2026-12-10 UTC）**（2026.12.4は12/16公開のnextタグで、未採用）。CLI自体は最新版に変えず、修正版依存への固定と互換性検証を適用しています。

以下は**2026-12-17に生成・検証したbundleの値**です（lockfileの採用版を[チェッカー](scripts/check-security-updates.py)の`--runtime`で照合済み）。tdxの直接依存20件に、重要な間接依存cross-spawnを加えています。全推移依存はbundleの`package-lock.json` / CycloneDX SBOMを正とし、READMEで179パッケージすべてを手作業管理しません。

| npmパッケージ | 役割 | 採用版 | 上流最新版 | 最新版公開日（UTC） |
|---|---|---|---|---|
| `tar` | Workflowのアーカイブ | **8.1.9** | **8.1.9** | 2026-12-15 |
| `cross-spawn` | MCP SDKの子プロセス起動（間接依存） | **7.1.2** | 8.0.0 | 2026-11-29 |
| `@modelcontextprotocol/sdk` | MCP実装 | 1.32.2 | 1.32.2 | 2026-10-23 |
| `fastify` | HTTPサーバー | 5.12.8 | 5.12.10 | 2026-12-15 |
| `@fastify/cors` | CORS制御 | 11.4.3 | 11.4.3 | 2026-11-13 |
| `undici` | HTTPクライアント | 8.14.1 | 8.14.1 | 2026-12-04 |
| `yaml` | YAML解析 | 2.9.1 | 2.9.1 | 2026-09-11 |
| `zod` | 入力・設定の検証 | 4.6.7 | 4.6.7 | 2026-10-12 |
| `dotenv` | 環境変数ファイル | 18.0.10 | 18.0.10 | 2026-11-09 |
| `commander` | CLI引数解析 | 15.1.0 | 15.1.0 | 2026-11-07 |
| `semver` | 版の判定 | 7.8.6 | 7.8.6 | 2026-11-02 |
| `ignore` | 除外ファイルの判定 | 7.0.17 | 7.0.18 | 2026-12-15 |
| `json-bigint` | 大きな整数のJSON | 1.0.0 | 1.0.0 | 2020-07-14 |
| `@types/json-bigint` | 型定義（実行処理なし） | 1.0.4 | 1.0.4 | 2023-11-07 |
| `jsonc-parser` | コメント付きJSON | 3.3.1 | 3.3.1 | 2024-06-24 |
| `@napi-rs/keyring` | OSキーチェーンのJS窓口。ネイティブoptionalは除外 | 2.1.2 | 2.1.3 | 2026-12-14 |
| `chalk` | 端末の色 | 6.0.1 | 6.0.1 | 2026-09-27 |
| `cli-table3` | 端末の表 | 0.6.5 | 0.6.5 | 2024-05-12 |
| `ora` | 進捗表示 | 9.4.1 | 10.0.0 | 2026-10-31 |
| `prompts` | 対話入力 | 2.4.2 | 2.4.2 | 2021-10-07 |
| `string-width` | 端末の文字幅 | 8.3.0 | 9.0.0 | 2026-11-11 |

各パッケージの根拠URL・採用版の公開日時は [JSON台帳](references/security-inventory.json) にあります。`latest`との差は **tdx / npm / cross-spawn / fastify / ignore / @napi-rs/keyring / ora / string-width の8件**。差があるだけで脆弱とは限らず、同じ版でも安全とは限りません。cross-spawnは修正済みの7.x最新 **7.1.2** を採用し、8.xへのメジャー移行は避けています。fastify・ignore・@napi-rs/keyringの新版は公開7日以内のため今回は採用しません（12/17時点でGitHub Advisory上に該当advisoryは見つかっていません）。今回はここに挙げた別ライブラリを追加更新していません。

### いつパッチを当てたか・何を確認したか

| 日付（JST） | 対象と変更 | 結果・適用範囲 |
|---|---|---|
| 2026-12-03 | Nodeの最低修正版更新、TLS・SQL・API参照範囲・監査ログのガード修正 | ローカルソース。提供済み環境の適用日は未確認 |
| **2026-12-04** | **tarを8.1.2、cross-spawnを7.1.0に強制固定**。公開待機の例外はこの2名だけ。Node 24.23.0を分離配置 | 試験bundleとA/B/Cの試験導入に反映。tar採用版の公開日は12/03 UTC、cross-spawn 7.1.0の公開日は11/28 UTC |
| 2026-12-04 | npm監査・署名・実tdx SDKのローカル往復・CLI help・顧客キット | npm指摘0件、179署名、A/B/C・24回帰テスト合格。Windows/Linux実機・顧客固有ミラーは未検証 |
| 2026-12-04 | この台帳と読み取り専用の版比較を追加 | **最新版確認と脆弱性監査は別**。OSツール更新・実TD更新・自動更新／定期実行は行っていない |
| **2026-12-17** | **tarを8.1.9、cross-spawnを7.1.2に固定**（cross-spawn 7.1.0はGHSA-w3gc-668g-rf8f未修正）。Node下限を**22.24.0 / 24.24.0 / 26.15.0**へ（12/09告知）。tar 8.1.9は公開7日未満のため**tar名だけの例外**で導入 | 隔離したNode 24.24.0（公式SHA-256照合）で実ビルド。npm audit 0件・署名179・互換性OK。**実TD API・Windows/Linux実機・Node 22/26の実ビルドは未実施** |
| 2026-12-17 | 版比較チェッカーの修正: 入れ子の別版（chalk・string-width）を採用版と誤判定していた不具合を、トップレベル優先に変更 | テストを追加。配布済みの一式・runtimeは自動では変わらない |

**配布先の本当の導入日時**は各作業フォルダの`tdx_setup.conf`の`INSTALLED_AT`（UTC）、実体の依存は`runtime/package-lock.json`で確認します。ファイルのmtimeやこのREADMEの適用日で代用しません。bundle名のtdx版が同じでも中身は変わるため、導入記録には**bundleのSHA-256・SBOM・監査時刻・Node/npm/OS版・導入日時**をセットで残してください。

### 次回以降の確認手順（自動更新しない）

推奨頻度は**週1回・配布前・上流security告知時**。次回の定期確認目安は**2026-12-23以降**。tar 8.1.9は2026-12-22に公開から7日を超えるため、その時点で名前指定の例外なしに再ビルドできるか確認し、可能なら例外を外します（完全固定は継続）。これは確認目安で、自動スケジュールを登録したものではありません。

```bash
# 1) 通信なし: 記録された採用版と最新版を一覧化
python3 -I /absolute/path/td-claude2tdx-connect/scripts/check-security-updates.py

# 2) 上流を再取得: 固定の公開npm 23件とNode release indexだけを照会
python3 -I /absolute/path/td-claude2tdx-connect/scripts/check-security-updates.py --online

# 3) 配布先のlockfile・INSTALLED_ATを読む（APIキーを読まない）
python3 -I /absolute/path/td-claude2tdx-connect/scripts/check-security-updates.py \
  --online --runtime /absolute/path/TreasureAI/runtime --json

# 4) 別工程: 実依存の脆弱性と署名を監査する（依存を更新しない）
npm audit --prefix /absolute/path/TreasureAI/runtime --package-lock-only --omit=dev --omit=optional --audit-level=high
npm audit signatures --prefix /absolute/path/TreasureAI/runtime --omit=optional
```

版比較は**ファイル変更・install・TD API呼び出し・キー読込をしません**。ネットワーク不調は「未確認」、7日超の古い記録は「再確認必要」と扱います。終了コードは **0=版差なし、1=版差あり（脆弱性確定ではない）、2=未確認／取得失敗／記録が古い**。`--runtime`時のnpmはlockfileから版を確定できないため未確認になります。Nodeの`runtime_node_at_install`も導入時の記録であり、現在のPATH上のNodeを保証しません。`--runtime`時はnpmが依存ロックに無いため常に「未確認」となり、終了コードは2になります（既知の制限）。

**版比較はCVE・署名の再監査をしません。** 以前の「監査0件」は確認日付き履歴として表示するだけです。OS・Bash・Python・curl・OpenSSL・CAストア・ホスト/SaaSの最新版とベンダーパッチは上の公式リンク／提供元情報で別途確認します。npm監査はレジストリに依存名・版を送るため、private依存を含む別プロジェクトには無断で流用しないでください。

- [ ] 提供元のsecurity advisory・EOL・最新releaseを確認し、**影響するAPI／OS／用途か**を評価する。深刻度だけで無条件に影響ありと決めない
- [ ] バージョン公開日、security告知日、本ソース適用日、配布先導入日を分けて記録する。不明は未確認のまま残す
- [ ] 修正する場合は別作業コピーで版を固定し、署名・audit・SBOM・ローカル互換性・回帰テストを再実行する。Node下限はsetup / guard / builderを同期する
- [ ] 変更後にこのREADME・JSON台帳・根拠資料・待機例外と確認日を一緒に更新する。最新版へ無条件に追従しない
- [ ] 新bundle／キットを作り直し、別途承認して配布・導入する。**既存runtimeが自動修復されたと扱わない**

npmの追加調査は [GitHub Advisory Database](https://github.com/advisories?query=type%3Areviewed+ecosystem%3Anpm)、Nodeは [公式security一覧](https://nodejs.org/en/blog/vulnerability) も参照してください。

---

## インストール

```
/plugin marketplace add tsukaharakazuki/td_tas_skill_extension
```

`td-claude2tdx-connect` をインストールしたあと、

> TDに繋ぎたい

と話しかけると、Claude が次の順に進めます。

1. 作業フォルダの場所を相談し、API キーを置いてもらう
2. **環境を診断し、導入プランを提示する**（お客様が選ぶ）
3. **操作範囲を確認する**（お客様が選ぶ）
4. 選ばれたプランで tdx を導入し、操作範囲のガードを組み込む
5. **導入結果を検証する**（版・通信・認証・権限範囲・ガードの判定）

---

## 導入プラン

| プラン | 導入元 | セッションに必要な通信許可 | 向いている環境 |
|---|---|---|---|
| **A. npm 直接** | registry.npmjs.org（版固定） | TD ドメイン + `registry.npmjs.org` | npm の許可に問題がない |
| **B. 社内ミラー** | お客様の npm ミラー（版固定） | TD ドメイン + ミラーのホスト | Artifactory / Nexus などの社内ミラーがある |
| **C. オフライン一式** | 管理端末で作った一式を SHA-256 照合して展開 | **TD ドメインのみ** | npm を許可できない |
| **D. curl のみ** | tdx を入れず、同梱の `td-api.sh` を使う | **TD ドメインのみ** | Node.js を用意できない（機能限定） |

A〜C は **Node.js 22.24.0 / 24.24.0 / 26.15.0 以上**（対応する LTS 系列内、2026年12月9日のセキュリティリリース以降）が必要です。それより前の版（11月の 22.23.5 / 24.22.3 / 26.13.1 を含む）、EOL 系列、未評価の新系列、プレリリースでは導入も実行もしません。どのプランでも、tdx は版を完全固定し、install スクリプトを実行せずに入れます。A / B では、公開から 7 日未満の依存パッケージを使いません（`NPM_MIN_AGE_DAYS`）。ただし修正版に完全固定した `tar@8.1.9`（公開 2026-12-15）と `cross-spawn@7.1.2` だけは名前指定の緊急例外とします（npm の `min-release-age-exclude` 対応が必要）。A / B の導入と C の一式作成は、レジストリ署名検証と `npm audit --audit-level=high` を必須とし、high / critical の検出時・検証不能時には中止します。

> **2026-12-17 更新:** `overrides` を `tar@8.1.9` / `cross-spawn@7.1.2` に変更し、Node.js の下限を 12/09 の修正版（22.24.0 / 24.24.0 / 26.15.0）に上げました。実ビルドでは npm audit **0件**、179パッケージの署名検証、実 tdx の互換性テストが合格。詳細は [更新記録](references/security-update-2026-12-17.md) を参照してください。12/04 に入れた `tar@8.1.2` / `cross-spawn@7.1.0` は cross-spawn の High 脆弱性（修正版 7.1.1 以上）より前だったため置き換えています。
>
> A / B / C 導入と C のビルド時に固定版・互換性を検証し、失敗時は停止します。既存 runtime や旧 bundle は自動修復されないため再作成・再導入が必要です。[12/04 の移行記録](references/security-migration-2026-12-04.md) も参照してください。

### 診断の例

```
== 環境の診断（作業フォルダ: .../TreasureAI / リージョン: ap01 / tdx 2026.10.10）
[OK] Treasure Data に到達できる（api.treasuredata.co.jp）
[OK] Node.js v22.24.0（セキュリティ修正版）
[--] 導入済みの tdx: なし
[--] registry.npmjs.org: 到達できない、または npm が無い
[--] 社内ミラー: 未指定（NPM_REGISTRY）
[OK] オフライン一式: tdx-bundle-2026.10.10.tgz（SHA-256 一致）

== 選べるプラン
  A npm 直接       × registry.npmjs.org の許可が必要
  B 社内ミラー     × NPM_REGISTRY に取得可能なミラーが必要
  C オフライン一式 ○ 利用可
  D curl のみ      ○ 利用可（tdx の全機能は使えない。参照・SQL・WF 参照中心）

== 推奨: プラン C
```

### 検証の例

```
== 検証（プラン C / リージョン ap01）
[OK] 到達: api.treasuredata.co.jp
[OK] 証明書チェーン: api.treasuredata.co.jp に emSign / eMudhra を含まない
[OK] 到達: api-cdp.treasuredata.co.jp
[OK] 証明書チェーン: api-cdp.treasuredata.co.jp に emSign / eMudhra を含まない
[OK] 到達: api-workflow.treasuredata.co.jp
[OK] 証明書チェーン: api-workflow.treasuredata.co.jp に emSign / eMudhra を含まない
[OK] Node.js v22.24.0（セキュリティ修正版）
[OK] 版: tdx 2026.10.10
[OK] 認証: 成功
[OK] 見えるデータベース: 12 件（多すぎる場合はポリシーで絞る）
[OK] ワークフロー API: 参照可

検証結果: 合格
```

選んだプランは作業フォルダの `tdx_setup.conf` に記録され、次回以降はそれに従います。

---

## 操作範囲

tdx の操作をカテゴリごとに `none`（不可）/ `read`（参照のみ）/ `write`（参照・更新）で制限します。

| カテゴリ | 対象 |
|---|---|
| data | DB・テーブル参照、SQL、ジョブ。SQL は文面で判定し、SELECT 系は read、INSERT / CTAS / DELETE などは write |
| workflow | 参照は read。push / run / retry / 削除 / スケジュール変更 / シークレット設定は write |
| cdp | 親セグメント、セグメント、アクティベーション、コネクション、CAS |
| journey | ジャーニー |
| engage | Engage・配信。キャンペーンの起動・送信は write |
| ai | LLM エージェント・チャット |
| admin | ユーザー・ポリシー（read まで） |

### プリセット

| プリセット | 用途 | データ・SQL | ワークフロー | CDP | ジャーニー | Engage | AI | 管理 |
|---|---|---|---|---|---|---|---|---|
| readonly | 参照のみ（SQL は SELECT 系だけ） | 参照のみ | 参照のみ | 参照のみ | 参照のみ | 参照のみ | 不可 | 不可 |
| analyst | 分析（書き込み SQL 可、WF は参照のみ） | 参照・更新 | 参照のみ | 参照のみ | 参照のみ | 参照のみ | 不可 | 不可 |
| wf-ops | 分析＋ワークフロー運用 | 参照・更新 | 参照・更新 | 参照のみ | 参照のみ | 参照のみ | 不可 | 不可 |
| marketing | 施策運用 | 参照のみ | 参照のみ | 参照・更新 | 参照・更新 | 参照・更新 | 不可 | 不可 |
| full | ほぼ全権 | 参照・更新 | 参照・更新 | 参照・更新 | 参照・更新 | 参照・更新 | 参照・更新 | 参照のみ |

プリセットを基に個別に変えられます。

```bash
bash setup-tdx.sh policy set analyst cdp=none        # SQL は書き込みまで可、WF は参照のみ、CDP は不可
bash setup-tdx.sh policy set readonly workflow=none  # 参照のみ、ワークフローは見せない
```

### 仕組み

- 導入時に `runtime/bin/tdx` を `tdx-guard.sh` 経由に差し替えます。`tdx` コマンドは必ずガードを通ります
- ガードは操作をカテゴリと read / write に分類し、`tdx_policy.conf` の水準と比べます。**分類できないコマンドは拒否**し、`tdx_policy.conf` が無ければ status 以外をすべて拒否します
- `write` が許可されたカテゴリでも、書き込み操作には `TD_ALLOW_WRITE=1`（Claude がユーザーの了承を得た印）が必要です。`--dry-run` のプレビューは了承なしで通ります
- 判定結果は `tdx_audit.log` に残ります（`wf secrets set` の値は記録しません）
- プラン D の `td-api.sh` も同じ `tdx_policy.conf` に従います
- `setup-tdx.sh verify` は、各カテゴリの代表操作をガードが操作範囲どおりに許可・拒否するかまで確認します

```
2026-10-13T15:05:48+0900  deny   workflow/write  --site ap01 wf push ./x
2026-10-13T15:05:48+0900  deny   data/write      query insert into a select 1
2026-10-13T15:05:49+0900  allow  data/read       --site ap01 databases
```

> **ガードは誤操作防止の仕組みで、セキュリティ境界ではありません。** 同じ PC 上で動くため、意図的に回避することはできます。最終的な権限境界は、API キーのユーザーに割り当てた Treasure Data のポリシーです。`policy show` / `policy set` は、TD 側で合わせるべき設定も表示します。

---

## 作業フォルダ

既定の名前は **`TreasureAI`**。

```
TreasureAI/
├── tdx_key.txt          1行目: API キー / 2行目: リージョン（任意、既定 us01）
├── tdx_setup.conf       選んだプランの記録
├── tdx_policy.conf      操作範囲の記録
├── tdx_audit.log        ガードの判定ログ
├── setup-tdx.sh         診断・導入・操作範囲・検証（Claude が配置）
├── tdx-guard.sh         操作範囲のガード（Claude が配置）
├── td-api.sh            プラン D 用（Claude が配置）
├── tdx-runtime-package.json  修正版依存の完全固定（overrides）
├── verify-tdx-runtime.mjs    通信しない固定版・互換性検証
├── tdx-bundle-*.tgz     プラン C 用の一式と .sha256
└── runtime/             tdx 本体（約 60MB）
```

**Claude Cowork 用のフォルダを既に接続している場合は、その中に `TreasureAI` を作ることを勧めます。** Claude がフォルダ名を確認してから作成します。

### API キーの置き方

`tdx_key.txt` の1行目に API キーを書きます。リージョンが `us01` 以外なら、2行目にリージョン名を書きます。

```
1234/abcdef0123456789abcdef0123456789abcdef01
ap01
```

指定できるのは `us01` / `ap01` / `eu01` / `ap02` です（`jp01` は `ap01` の別名）。

**キーをチャットに貼らないでください。** 作業フォルダが git リポジトリの中にある場合は、`.gitignore` に `tdx_key.txt`・`tdx_*.conf`・`tdx_audit.log`・`runtime/`・`tdx-bundle-*` を追加してください。

### ネットワークを許可する

Claude のネットワークアクセス設定で、許可ドメインに次を追加してください。全プランで必要です。

```
*.treasuredata.co.jp
*.treasuredata.com
```

リージョンを限定したい場合は、使うホストだけを許可しても動きます。

| リージョン | ホスト |
|---|---|
| us01 | `api.treasuredata.com` / `api-cdp.treasuredata.com` / `api-workflow.treasuredata.com` |
| ap01 | `api.treasuredata.co.jp` / `api-cdp.treasuredata.co.jp` / `api-workflow.treasuredata.co.jp` |
| eu01 | `api.eu01.treasuredata.com` / `api-cdp.eu01.treasuredata.com` / `api-workflow.eu01.treasuredata.com` |
| ap02 | `api.ap02.treasuredata.com` / `api-cdp.ap02.treasuredata.com` / `api-workflow.ap02.treasuredata.com` |

プラン A は `registry.npmjs.org`、プラン B はミラーのホストを追加で許可します。Team / Enterprise では管理者設定になります。

---

## プラン C: オフライン一式を作る

npm に到達できる管理された端末（または社内ミラーを使える端末）で1回だけ実行します。Node.js 22.24.0 / 24.24.0 / 26.15.0 以上が必要です。

```bash
./scripts/build-tdx-bundle.sh 2026.10.10 ~/TreasureAI
# 社内ミラーを使う場合
NPM_REGISTRY=https://npm.example.co.jp/ ./scripts/build-tdx-bundle.sh 2026.10.10 ~/TreasureAI
```

スクリプトが行うこと:

1. `@treasuredata/tdx` を版完全固定で取得し、`tdx-runtime-package.json` の overrides で `tar@8.1.9` / `cross-spawn@7.1.2` を強制する。ほかの依存は公開待機 7 日を保ち、全依存を `package-lock.json` に記録する
2. install スクリプトを実行しない
3. OS 依存のネイティブモジュール（キーチェーン連携。API キーは環境変数で渡すため不要）を除外し、Mac で作っても Linux のセッションで動く一式にする
4. `npm audit signatures` で全パッケージのレジストリ署名を検証する。失敗したら一式を作らない
5. 脆弱性レポートと SBOM（CycloneDX）を出力する
6. `tdx-bundle-<ver>.tgz`（約 8MB）と SHA-256 を出力する

| 出力ファイル | 用途 |
|---|---|
| `tdx-bundle-<ver>.tgz` / `.sha256` | 作業フォルダに置く |
| `tdx-bundle-<ver>.package-lock.json` | 含まれる全パッケージとハッシュ |
| `tdx-bundle-<ver>.sbom.cdx.json` | SBOM |
| `tdx-bundle-<ver>.audit.txt` / `.signatures.txt` | 脆弱性レポート / 署名検証結果 |
| `tdx-bundle-<ver>.compatibility.txt` | 固定版と実 tdx のローカル互換性検証結果（通信禁止） |

### お客様に配布するキットを作る

npm を許可できないお客様には、一式と導入に必要なファイルをまとめた zip を渡すと、置くだけで接続設定に進めます。リポジトリのクローン先で実行します。

```bash
bash td-claude2tdx-connect/scripts/make-customer-kit.sh 2026.10.10 ~/Desktop
```

`td-connect-kit-<ver>.zip` ができます。

| zip の中身 | 用途 |
|---|---|
| `TreasureAI/` | 一式と `.sha256`、setup / guard / td-api、`tdx-runtime-package.json`、`verify-tdx-runtime.mjs`、空の `tdx_key.txt` |
| `README.txt` | お客様向けの手順（`scripts/README.customer.txt` から生成。メモ帳で読めるよう CRLF） |
| `review/` | セキュリティ審査用の lockfile・SBOM・脆弱性レポート・署名検証結果 |

お客様の PC が Windows でも使えます。tdx とスクリプトは Claude のセッション側（Linux）で動き、PC のフォルダはそこに接続されるだけです。お客様の作業は、zip を展開して `tdx_key.txt` にキーを書き、Claude アプリでフォルダを追加して「TDに繋ぎたい」と話しかけるだけです。

---

## セキュリティ審査向けの情報

- どのプランでも、tdx は**版を完全固定**し、**install スクリプトを無効**にして導入します
- プラン C / D では、セッションは **Treasure Data のドメインにしか通信しません**
- プラン C の一式は展開前に **SHA-256 を照合**し、一致しなければ展開しません。一式の作成時には全パッケージの**レジストリ署名を検証**し、**lockfile・SBOM・脆弱性レポート**を出力します
- プラン D の `td-api.sh` は bash スクリプト1本（約250行）で、全文をレビューできます。API キーをコマンドライン引数に載せず、HTTPS で TD のホストにだけ送ります
- tdx は起動時に `registry.npmjs.org` へ新しい版の有無を問い合わせることがあります（タイムアウト 2 秒）。許可していない環境では失敗して無視されるだけで、動作に影響はありません
- 公開待機 7 日（`--before`）は維持します。修正版に完全固定した `tar` / `cross-spawn` だけを名前指定で例外化し、その推移依存には待機を適用します。全体の待機を無効化せず、署名・監査・互換性テストを併用します

### 2026-12-04 時点のセキュリティ情報への対応（12/17 に更新済み）

従来の Treasure AI の[セキュリティ情報](https://www.treasure.ai/blog/security-update-php-nodejs-emudhra-pingcap-tidb)に加え、Node.js の公式告知と npm / GitHub Advisory の一次情報を確認しました。12/17 の対応は [更新記録](references/security-update-2026-12-17.md) にまとめています。

| 件 | このプラグインへの影響 | 対応（現在） |
|---|---|---|
| Node.js 2026年12月9日のセキュリティリリース（HTTP/2 の遠隔クラッシュ CVE-2026-143941、TLS 証明書検証の不備 CVE-2026-143942 / 143943 ほか） | tdx は Node.js で動き、API キーを付けて TLS で TD に接続する | 修正版（22.24.0 / 24.24.0 / 26.15.0）以上を同じ LTS 系列内で要求。11月の修正版（22.23.5 等）は不足。setup / guard / builder で古い版・未対応系列・プレリリースを拒否 |
| cross-spawn: Windows のバッチ起動時のコマンドインジェクション（GHSA-ghv9-86vm-4v8m）、Windows のコマンド注入（GHSA-w3gc-668g-rf8f） | 旧依存 `7.0.6` を検出。12/04 に入れた `7.1.0` は後者の修正前 | overrides で `7.1.2`（7.x の最新）に完全固定。Windows 実機でのテストは未実施 |
| node-tar のシンボリックリンク経由のパス逸脱等（CVE-2026-140244 ほか）、8.1.8・8.1.9 の硬化 | 旧依存 `tar@7.5.24` を検出。SHA-256 だけでは修復されない | overrides で `8.1.9` に固定。実 tdx のアーカイブ作成・比較・展開を模擬 API で確認し、依存監査は0件 |
| eMudhra（emSign）の中間 CA 鍵の侵害 | 侵害された CA で TD のドメインの偽証明書が作られると、API キーを盗まれるおそれがある | Node.js 修正版は CA 証明書を更新済み。`plan` / `verify` が TD への接続の証明書チェーンを調べ、emSign / eMudhra が含まれていれば中止する。`td-api.sh`（curl）はシステムの CA ストアを使うため、OS の CA 証明書も最新にする |
| TLS 検証を緩める設定 | `NODE_TLS_REJECT_UNAUTHORIZED=0` や `~/.curlrc` の `insecure` があると上記の対策が効かない | `NODE_TLS_REJECT_UNAUTHORIZED=0` なら導入・実行しない。`td-api.sh` は `~/.curlrc` を読まない（`curl -q`） |
| PingCAP / TiDB Cloud の侵害（サポート用資料に含まれていた認証情報の流出） | このプラグインは TiDB を使わない。教訓は「ログや問い合わせ資料に API キーを入れない」こと | 監査ログ（`tdx_audit.log`）では API キーの形の文字列を `***` に置き換える。サポートへの問い合わせに `tdx_key.txt` を添付しない。キーを共有してしまった疑いがあれば無効化して作り直す |
| PHP の脆弱性 | 関係しない（PHP を使わない） | なし |

---

## ⚠️ 権限について

**最終的な権限境界は、API キーが指す Treasure Data ユーザーの権限です。** 操作範囲のガードと、書き込み前の Claude の確認は誤操作を防ぐためのもので、それを唯一の防波堤にしないでください。

### 先に Treasure Data 側を設定してください

1. Control Panel → **Users** で用途専用のユーザーを作成
2. Control Panel → **Policies** でポリシーを作成し、**対象データベースと操作範囲を実際の用途まで絞る**
3. そのポリシーをユーザーに割り当てる
4. そのユーザーの **My Settings → API Keys** から API キーを取得

キーの権限が広いかどうかは、検証の「見えるデータベース」の件数で当たりがつきます。

### 操作範囲に関係なくガードが止める tdx コマンド

| コマンド | 理由 |
|---|---|
| `auth login` / `auth logout` / `profile` | キーファイル方式の認証を壊す。`auth status` は通します |
| `claude` / `codex` / `opencode` / `pi` / `mcp` / `chats` / `work` | 対話・常駐プロセスで返らなくなる |
| `skill` | PC 上の AI エージェントの設定を書き換える |
| `api` | 任意の API 呼び出しは操作範囲で分類できない |
| `upgrade` | `tdx_setup.conf` の版とずれる。版を上げるときはプランに沿って入れ直す |

どのコマンドも `--help` は操作範囲に関係なく通します（上の表のコマンドを除く）。

---

## 手動で流す場合

```bash
cp setup-tdx.sh tdx-guard.sh td-api.sh tdx-runtime-package.json verify-tdx-runtime.mjs ~/TreasureAI/
cd ~/TreasureAI
bash setup-tdx.sh plan                          # 診断（何も変更しない）
bash setup-tdx.sh policy presets                # 操作範囲のプリセット
bash setup-tdx.sh policy set analyst cdp=none   # 操作範囲を決める
bash setup-tdx.sh install C                     # 導入（A / B / C / D）
bash setup-tdx.sh verify                        # 検証
source setup-tdx.sh && tdx --site "$TDX_SITE" databases
```

| 環境変数 | 既定 | 用途 |
|---|---|---|
| `TD_WORKDIR` | 自動検出 | 作業フォルダ |
| `TDX_VERSION` | `tdx_setup.conf` / `2026.10.10` | 導入する tdx の版 |
| `NPM_REGISTRY` | `tdx_setup.conf` / 未設定 | プラン B のミラー URL |
| `NPM_MIN_AGE_DAYS` | `tdx_setup.conf` / `7` | プラン A / B と一式の作成で、公開から N 日未満の依存パッケージを使わない（`0` で無効） |
| `TDX_SITE` | キーファイル2行目 / `us01` | リージョン |

版を上げるときは `TDX_VERSION=<版> bash setup-tdx.sh install <プラン>` を実行します（プラン C は新しい版の一式を作って置き換える）。失敗した場合は以前の `runtime/` に自動で戻ります。

---

## 構成

| | |
|---|---|
| `SKILL.md` | 作業フォルダの決定、導入プランと操作範囲の確認、導入、検証、コマンド実行 |
| `setup-tdx.sh` | `plan` / `policy` / `install` / `verify`、`source` で環境読み込み |
| `tdx-guard.sh` | 操作範囲のガード。`--check <tdx の引数>` で判定だけ確認できる |
| `tdx-runtime-package.json` | tar / cross-spawn の修正版を完全固定する共通マニフェスト |
| `verify-tdx-runtime.mjs` | 通信禁止で固定版と実 CLI / Workflow SDK の互換性を検証する |
| `td-api.sh` | プラン D の curl クライアント |
| `scripts/build-tdx-bundle.sh` | プラン C の一式を作る（管理端末で実行） |
| `scripts/make-customer-kit.sh` | プラン C の一式をお客様配布用の zip にまとめる（管理端末で実行） |
| `scripts/README.customer.txt` | 配布キットに入れるお客様向け手順 |
| `scripts/check-security-updates.py` | 公開npm / Nodeの最新版と記録・runtimeの版を読み取り専用で比較。CVE監査・更新はしない |
| `references/security-inventory.json` | 確認日、公開日時、採用版、パッチ適用範囲、公式参照先の機械可読台帳 |
| `references/tdx-commands.md` | tdx のコマンド早見、クエリの流儀 |
| `references/troubleshooting.md` | 症状別の対処 |

---

## 既知の制限

- **フォルダ接続は毎回必要です。** Claude のセッションはタスクごとに許可が要ります
- プラン D は参照・SQL・ワークフロー参照が中心です。ジャーニーや Engage、ワークフローの push / run は A〜C を使ってください
- 1コマンドの実行時間には上限があります。重いクエリは `job submit` → `job status` に分けてください
- 作業フォルダが iCloud や Dropbox の同期対象にあると、`runtime/`（約 60MB）が同期されます

---

## ライセンス

Apache-2.0

## 不具合報告

https://github.com/tsukaharakazuki/td_tas_skill_extension/issues
