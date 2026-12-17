# セキュリティ更新記録 — 2026-12-17

作成: Treasure Work

> **履歴資料:** 12/03・12/04の記録は当時の判断として残します。現在の版・下限は [JSON台帳](security-inventory.json) と [README の台帳](../README.md) を優先してください。

## 結論

- **cross-spawn 7.1.0は修正前でした。** GHSA-w3gc-668g-rf8f（2026-12-04公開、High、Windowsでのコマンド注入）は7.1.1で修正されています。同梱マニフェストを **7.1.2**（7.xの最新）に固定しました。8.xへのメジャー移行はしていません。
- **Node.jsの最低版を更新しました。** 2026-12-09の告知（17件、うちHigh 4件）の修正版 **22.24.0 / 24.24.0 / 26.15.0** を下限にしています。11月の版（22.23.5 / 24.22.3 / 26.13.1）では不足です。
- **tarを8.1.2から8.1.9に上げました。** 8.1.8・8.1.9にはパス処理とシンボリックリンク周りの硬化が入っています。8.1.9は2026-12-15公開のため、公開待機7日に届きません。**tar名だけの例外を使って導入しています（要確認、後述）。**
- **実ビルドを検証しました。** 隔離した公式Node 24.24.0（SHA-256照合済み）、通信遮断で実行しました。npm audit 0件、署名179件、attestation 46件、互換性検証はすべてOKでした。
- **tdx CLIは2026.10.10のままです。** npmのlatestタグは2026.12.3ですが、CLI自体の修正や互換性の確認は別作業にしています。

## 上流の確認（2026-12-17、UTC／表記は各公式）

| 対象 | 公開・告知 | 内容 | 本更新での扱い |
|---|---|---|---|
| Node.js 22.24.0 / 24.24.0 / 26.15.0 | 告知2026-12-09（release indexは12/07） | 17件（High 4: HTTP/2の遠隔クラッシュ CVE-2026-143941、TLS クライアント証明書の再ネゴシエーション CVE-2026-143942、IPv6 SAN照合 CVE-2026-143943、PEM解析によるイベントループ停止 CVE-2026-143948）。undici・OpenSSL・llhttp・zstdも更新 | 下限を更新 |
| cross-spawn GHSA-w3gc-668g-rf8f | 2026-12-04 | High。Windowsでバッチ以外のコマンドを使う場合のコマンド注入。修正版 7.1.1 / 6.0.8 | 7.1.2に固定 |
| cross-spawn GHSA-m6qr-m48x-3xhh | 2026-12-04 | High。Windowsの引数注入。修正版 7.1.0 | 7.1.2で包含 |
| node-tar（GitHub Advisory、12/01〜12/07の複数件） | 同期間 | 修正版は 8.0.0 または 8.0.2（一部は7.5.24） | 8.1.2で解消済みだった |
| node-tar 8.1.8 / 8.1.9 | 2026-12-12 / 12-15 | 8.1.8: mkdirのlstat・deleteの排他作成。8.1.9: unpackで「ドットとバックスラッシュだけの名前の後の`..`」を拒否 | **8.1.9を採用** |
| node-semver GHSA-rfgr-cjwv-66j6 | 2026-12-15 | Mediumの正規表現DoS。修正版 7.8.6 | 採用版 7.8.6 で対応済み |
| @treasuredata/tdx | latest 2026.12.3（12-10）、next 2026.12.4（12-16） | 依存範囲は2026.10.10と同じ。CLIパッケージのadvisoryは未検出 | 2026.10.10のまま。CLI更新は互換性レビュー後 |
| fastify 5.12.10 / ignore 7.0.18 / @napi-rs/keyring 2.1.3 | 2026-12-15 / 12-15 / 12-14 | GitHub Advisory上の該当advisoryは未検出。いずれも公開7日以内 | 今回は採用しない（次回確認で再検討） |
| undici 8.14.1 | 2026-12-04 | 公開7日超。lockfileのトップレベル版 | 採用（台帳の8.13.1から更新） |
| Treasure Work同梱のNode | v24.22.1（確認時のPATH上） | 11月の下限（24.22.3）にも12月の下限（24.24.0）にも届かない | **変更していません。** アプリ提供元の更新が必要 |

## 変更内容

- `tdx-runtime-package.json`: overrides を `tar` 8.1.9、`cross-spawn` 7.1.2 に変更。
- `setup-tdx.sh` / `tdx-guard.sh` / `scripts/build-tdx-bundle.sh`: Node下限を `22.24.0 24.24.0 26.15.0` に変更し、説明文と案内文を12/09の告知に合わせました。
- `tests/`: 受理・拒否の一覧を更新しました。新しい下限のもとでは 22.23.5・24.22.3・24.23.0・26.13.1 は拒否されます。インストールの期待値（overrides）も新しい版に合わせました。
- `scripts/check-security-updates.py`: **不具合を修正しました。** 採用版を読むとき、入れ子の別版（例: `ora`配下のchalk 5.6.2）を採用版と誤認し、トップレベル（6.0.1）と差が出たように報告していました。トップレベルを優先するようにし、テストを1件追加しました。
- `references/security-inventory.json`: Node・npm・tdx・監査結果・同梱部品を12/17の値に更新しました。
- `README.md` / `SKILL.md` / `references/troubleshooting.md` / `scripts/README.customer.txt`: 版番号と履歴を更新しました。

## 公開待機の例外（要確認）

- `tar@8.1.9` は2026-12-15公開で、7日の公開待機に届きません。
- 例外は従来どおり名前指定（`--min-release-age-exclude=tar`）だけです。他の依存は7日の待機を維持しています。
- `cross-spawn@7.1.2` は2026-11-29公開で、例外なしでも通ります。名前指定に含まれているのは従来の設定のままです。
- 代替案: **tar 8.1.6**（2026-12-09公開）なら例外なしで入ります。ただし8.1.8・8.1.9の硬化は入りません。
- 解消条件: **2026-12-23以降**に例外なしで8.1.9を再ビルドできるか確認し、例外を外します。

## 検証結果

| 検証 | 結果 |
|---|---|
| 隔離Node 24.24.0の取得 | 公式配布のtarballを、公式`SHASUMS256.txt`とのSHA-256照合で確認（OK） |
| 同梱部品（process.versions） | OpenSSL **3.5.10**、libuv 1.52.1、zlib 1.4-02826db、Brotli 1.2.1、undici 7.30.4、V8 13.6.233.17-node.66 |
| `build-tdx-bundle.sh 2026.10.10` | **成功**（2回目）。1回目は依存インストール中に `registry.npmjs.org` のアイドルタイムアウト（EIDLETIMEOUT）で停止しました。成果物は作られていません。再実行で成功 |
| 依存の脆弱性監査（`npm audit --omit=dev --omit=optional`） | **found 0 vulnerabilities** |
| レジストリ署名（`npm audit signatures`） | **179 packages have verified registry signatures**、46 attestations |
| 互換性（`verify-tdx-runtime.mjs`、通信遮断） | OK: workflow SDKのアーカイブ作成・比較・展開とtar v8の一覧／cross-spawnのシェルなし起動／CLIのversionとhelp 5種。結果: tdx 2026.10.10、tar 8.1.9、cross-spawn 7.1.2、Node v24.24.0、network disabled |
| lockfile（トップレベル） | tar 8.1.9、cross-spawn 7.1.2、undici 8.14.1、@treasuredata/tdx 2026.10.10。台帳の他の版と照合し、変わったのは undici のみ |
| SBOM（CycloneDX） | 175 components |
| 成果物 | tgz 9,190,222 bytes、SHA-256 `7111107c8fdc90bb8adfa173b19025951bc6106cd9fdb95860a3e3b117f06255`。リポジトリには含めていません |
| オフライン回帰テスト | `test_guards` 10件、`test_install_security` 14件、`test_security_updates` 11件 — すべて合格 |
| 版チェッカー（`--online --runtime`） | 終了コード2。npmは依存ロックに無いため「未確認」になるためです（既知の制限）。それ以外の行は台帳と一致し、tarとundiciは「最新と同じ」 |

## 残る事項（未検証・未対応）

- **Node 22.24.0と26.15.0の実ビルドは未実施です。** 版判定の試験だけ行っています。
- **Treasure Work同梱のNode（v24.22.1）は下限未満です。** ガードは同梱Nodeを拒否します。アプリ提供元の更新が必要です。こちらでは書き換えていません。
- **tdx CLI 2026.12.3／2026.12.4の互換性レビューは未実施です。**
- **fastify 5.12.10・ignore 7.0.18・@napi-rs/keyring 2.1.3は未採用です。** 公開7日以内のためです。
- **OS提供のツール（bash・OpenSSLコマンド・LibreSSL・libarchive・curl）は変更していません。**
- **Windows／Linux実機、実TD API、顧客キットの再作成は未実施です。** 既存の顧客キットには旧版の表記が残るため、作り直しが必要です。
- **既存のruntimeと配布済みの一式は自動では変わりません。** 新しい手順で再導入・再作成が必要です。
- **作業はローカルのみです。** commit・push・PRは未実施です。

## 再現手順

```bash
# 公式SHASUMS256で照合したNode v24.24.0を先頭に置く（作業は空の新規ディレクトリで）
PATH=<isolated-node-24.24.0>/bin:$PATH bash <repo>/td-claude2tdx-connect/scripts/build-tdx-bundle.sh 2026.10.10 <new-empty-output-dir>

# オフライン回帰テスト（スクリプトのあるディレクトリ以外から、絶対パスで）
python3 -I <repo>/td-claude2tdx-connect/tests/test_guards.py
python3 -I <repo>/td-claude2tdx-connect/tests/test_install_security.py
python3 -I <repo>/td-claude2tdx-connect/tests/test_security_updates.py
```
