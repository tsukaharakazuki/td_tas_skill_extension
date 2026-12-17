#!/usr/bin/env bash
# build-tdx-bundle.sh — tdx を「検証済みのオフライン一式」に固めるスクリプト。
#
# Claude のセッションに registry.npmjs.org を許可できない環境向け。
# npm に到達できる管理された端末（または社内 npm ミラー）で 1 回だけ実行し、
# できた tgz と .sha256 を作業フォルダ（TreasureAI/）に置けば、
# setup-tdx.sh は npm に一切アクセスせずに tdx を展開する。
#
#   ./build-tdx-bundle.sh [バージョン] [出力先]
#   NPM_REGISTRY=https://npm.example.co.jp/ ./build-tdx-bundle.sh 2026.10.10 ~/TreasureAI
#
# やること:
#   1. バージョン完全固定で @treasuredata/tdx を入れる（依存も package-lock.json で固定）
#      公開待機は NPM_MIN_AGE_DAYS 日（既定 7）。完全固定した tar / cross-spawn のみ緊急例外
#      tdx-runtime-package.json の overrides を適用し、通信禁止の実 tdx 互換性テストを必須にする
#   2. install スクリプトを実行しない（--ignore-scripts）
#   3. OS 依存のネイティブモジュール（キーチェーン連携。APIキーを環境変数で渡すため不要）を除外し、
#      Mac で作っても Linux のセッションで動く純 JS の一式にする（--omit=optional）
#   4. npm audit signatures で全パッケージのレジストリ署名を検証する。失敗したら作らない
#   5. 既知の脆弱性レポート（npm audit）と SBOM（CycloneDX）を同梱する。セキュリティ審査に渡せる
#   6. tgz と SHA-256 を出力する

set -euo pipefail

VER="${1:-2026.10.10}"
OUT="$(cd "${2:-.}" && pwd)"
PLUGIN="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$PLUGIN/tdx-runtime-package.json" ] && [ -f "$PLUGIN/verify-tdx-runtime.mjs" ] \
  || { echo "依存固定マニフェストと互換性検証スクリプトが必要です"; exit 1; }
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "完全固定の安定版を指定してください（例: 2026.10.10）"; exit 1; }
REG_ARGS=()
case "${NPM_REGISTRY:-}" in
  '') ;;
  https://*)
    case "$NPM_REGISTRY" in *'@'*|*'?'*|*'#'*|*[[:space:]]*) echo "ミラー URL に認証情報・クエリ・空白は指定できません（認証は .npmrc）"; exit 1 ;; esac
    REG_ARGS=(--registry "$NPM_REGISTRY") ;;
  *) echo "NPM_REGISTRY は HTTPS が必要です"; exit 1 ;;
esac
MIN_AGE="${NPM_MIN_AGE_DAYS:-7}"
case "$MIN_AGE" in ''|*[!0-9]*) echo "NPM_MIN_AGE_DAYS は 0 以上の整数が必要です"; exit 1 ;; esac
[ "${SKIP_SIGNATURE_CHECK:-0}" != 1 ] || { echo "署名検証を省略した一式は配布できません"; exit 1; }
[ "${NODE_TLS_REJECT_UNAUTHORIZED:-}" != 0 ] || { echo "TLS 検証を無効にして一式を作成できません"; exit 1; }
command -v node >/dev/null || { echo "対応する Node.js LTS が必要です"; exit 1; }
NODE_VER="$(node -v)"; NODE_VER="${NODE_VER#v}"
[[ "$NODE_VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Node.js の安定版が必要です"; exit 1; }
case "${NODE_VER%%.*}" in
  22) NODE_MIN=22.24.0 ;; 24) NODE_MIN=24.24.0 ;; 26) NODE_MIN=26.15.0 ;;
  *) echo "未対応の Node.js 系列です（対応 LTS: 22 / 24 / 26）"; exit 1 ;;
esac
[ "$(printf '%s\n%s\n' "$NODE_VER" "$NODE_MIN" | sort -V | head -1)" = "$NODE_MIN" ] \
  || { echo "Node.js $NODE_MIN 以上（2026-12-09 のセキュリティ修正版）が必要です"; exit 1; }
command -v npm >/dev/null || { echo "npm が必要です"; exit 1; }
COOL_ARGS=()
if [ "$MIN_AGE" -gt 0 ] 2>/dev/null; then
  AGE_SUPPORT="$(npm config get min-release-age-exclude 2>/dev/null)" \
    || { echo "npm の公開待機例外への対応を確認できません"; exit 1; }
  [ "$AGE_SUPPORT" != undefined ] || { echo "min-release-age-exclude 対応の npm に更新してください"; exit 1; }
  COOL_ARGS=("--before=$(node -e 'console.log(new Date(Date.now()-Number(process.argv[1])*864e5).toISOString())' "$MIN_AGE")" \
    --min-release-age-exclude=tar --min-release-age-exclude=cross-spawn)
fi

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
mkdir pkg && cd pkg
cp "$PLUGIN/tdx-runtime-package.json" package.json

echo "== 1. インストール（@treasuredata/tdx@$VER, scripts 無効, optional 除外, 修正版依存に強制固定）"
echo "依存の公開待機 ${MIN_AGE} 日。完全固定の tar / cross-spawn のみ緊急例外"
npm install ${REG_ARGS[@]+"${REG_ARGS[@]}"} ${COOL_ARGS[@]+"${COOL_ARGS[@]}"} --save-exact --ignore-scripts --omit=optional \
  --no-fund --no-audit "@treasuredata/tdx@$VER" \
  || { echo "インストールに失敗しました（tdx $VER が公開から ${MIN_AGE} 日未満なら、古い版を指定する）"; exit 1; }

echo "== 2. レジストリ署名の検証"
# 署名の取得に registry.npmjs.org と tuf-repo-cdn.sigstore.dev への到達が必要（この端末だけ）
if ! npm audit signatures ${REG_ARGS[@]+"${REG_ARGS[@]}"} --omit=optional > signature-check.txt 2>&1; then
  echo "署名検証に失敗しました。一式は作りません（署名対応ミラーと通信を確認）"; exit 1
fi

echo "== 3. 脆弱性レポートと SBOM"
# レポートを作るだけではなく、high/critical と監査エラーを配布前に遮断する
if ! npm audit ${REG_ARGS[@]+"${REG_ARGS[@]}"} --omit=dev --omit=optional --audit-level=high > audit-report.txt 2>&1; then
  echo "high 以上の脆弱性があるか監査不能です。一式は作りません。修正版を確認してください"; exit 1
fi
npm sbom --omit=optional --sbom-format cyclonedx > sbom.cdx.json \
  || { echo "SBOM を作成できません。一式は作りません（対応する npm を確認）"; exit 1; }
[ -s sbom.cdx.json ] || { echo "SBOM が空です。一式は作りません"; exit 1; }
find node_modules -name '*.node' -print > native-modules.txt || true

mkdir -p bin
cat > bin/tdx <<'SHIM'
#!/usr/bin/env bash
D="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec node "$D/node_modules/@treasuredata/tdx/dist/bin.js" "$@"
SHIM
chmod +x bin/tdx

echo "== 4. 修正版依存と互換性の確認（通信禁止・SDK は模擬クライアント）"
node "$PLUGIN/verify-tdx-runtime.mjs" "$PWD" "$VER" > compatibility-check.txt 2>&1 \
  || { echo "依存の固定・互換性検証に失敗しました。一式は作りません"; exit 1; }

echo "== 5. 梱包"
NAME="tdx-bundle-$VER.tgz"
tar czf "$OUT/$NAME" package.json package-lock.json bin node_modules audit-report.txt signature-check.txt compatibility-check.txt sbom.cdx.json native-modules.txt
cp compatibility-check.txt "$OUT/tdx-bundle-$VER.compatibility.txt"
cp package-lock.json "$OUT/tdx-bundle-$VER.package-lock.json"
cp audit-report.txt "$OUT/tdx-bundle-$VER.audit.txt"
cp signature-check.txt "$OUT/tdx-bundle-$VER.signatures.txt"
[ -s sbom.cdx.json ] && cp sbom.cdx.json "$OUT/tdx-bundle-$VER.sbom.cdx.json"
cd "$OUT"
if command -v sha256sum >/dev/null; then sha256sum "$NAME" > "$NAME.sha256"; else shasum -a 256 "$NAME" > "$NAME.sha256"; fi

echo
echo "できました:"
ls -l "$OUT"/tdx-bundle-"$VER"*
echo
echo "パッケージ数: $(grep -c '"node_modules/' "$OUT/tdx-bundle-$VER.package-lock.json")"
echo "$NAME と $NAME.sha256 を作業フォルダ（TreasureAI/）に置いてください。"
