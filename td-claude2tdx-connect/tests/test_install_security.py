#!/usr/bin/env python3
"""Offline regression tests. Fake credentials/tools only; no npm or TD network calls.

Run from a trusted directory: python3 -I /absolute/path/to/test_install_security.py
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1]


class InstallSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tdx-install-tests-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.out = self.root / "out"
        self.out.mkdir()
        (self.work / "tdx_key.txt").write_text("0/test-only-not-a-key\nus01\n")
        (self.work / "tdx-guard.sh").write_text("#!/bin/bash\nprintf 'mock guard\\n'\n")
        for filename in ['tdx-runtime-package.json', 'verify-tdx-runtime.mjs']:
            shutil.copyfile(PLUGIN / filename, self.work / filename)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("TDX_", "TD_", "NPM_", "npm_config_", "NODE_"))
                    and k != "SKIP_SIGNATURE_CHECK"}
        self.env.update(PATH=str(self.bin) + ":" + os.environ["PATH"],
                        TD_WORKDIR=str(self.work), MOCK_NODE_VERSION="v24.24.0",
                        MOCK_NPM_LOG=str(self.root / "npm.log"))
        self.tool("node", '''#!/bin/bash
if [ "$1" = -v ]; then printf '%s\\n' "$MOCK_NODE_VERSION"
elif [ "$1" = -e ]; then printf '2026-11-26T00:00:00.000Z\\n'
else
  [ "${MOCK_VERIFY_STATUS:-0}" = 0 ] || exit "$MOCK_VERIFY_STATUS"
  printf 'tdx 2026.10.10\\n'
fi
''')
        self.tool("curl", "#!/bin/bash\nprintf 'Subject: CN=test.invalid\\nIssuer: CN=Test CA\\n'\n")
        self.tool("npm", '''#!/bin/bash
printf '%s\\n' "$*" >> "$MOCK_NPM_LOG"
prefix="$PWD"
args=("$@")
for ((i=0; i<${#args[@]}; i++)); do
  [ "${args[i]}" != --prefix ] || prefix="${args[i+1]}"
done
case "$1" in
  config) [ "${MOCK_UNSUPPORTED_AGE:-0}" != 1 ] || printf undefined; exit 0 ;;
  init) printf '{"name":"runtime","version":"1.0.0"}\\n' > "$prefix/package.json" ;;
  install)
    [ "${MOCK_INSTALL_STATUS:-0}" = 0 ] || exit "$MOCK_INSTALL_STATUS"
    mkdir -p "$prefix/node_modules/@treasuredata/tdx/dist"
    printf '// mock only\\n' > "$prefix/node_modules/@treasuredata/tdx/dist/bin.js"
    printf '{"packages":{"node_modules/@treasuredata/tdx":{"version":"2026.10.10"}}}\\n' > "$prefix/package-lock.json" ;;
  audit)
    if [ "$2" = signatures ]; then
      printf 'mock signature result\\n'; exit "${MOCK_SIGNATURE_STATUS:-0}"
    fi
    printf 'mock advisory result\\n'; exit "${MOCK_AUDIT_STATUS:-0}" ;;
  sbom)
    [ "${MOCK_SBOM_STATUS:-0}" = 0 ] || exit "$MOCK_SBOM_STATUS"
    printf '{"bomFormat":"CycloneDX"}\\n' ;;
  *) exit 99 ;;
esac
''')

    def tool(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o700)

    def run_script(self, script, *args, **env):
        return subprocess.run(["bash", str(PLUGIN / script), *args],
                              cwd=self.root, env={**self.env, **env},
                              capture_output=True, text=True, timeout=20)

    def npm_log(self):
        p = self.root / "npm.log"
        return p.read_text() if p.exists() else ""

    def test_setup_node_release_matrix(self):
        accepted = ["v22.24.0", "v22.24.1", "v24.24.0", "v24.25.0", "v26.15.0", "v26.16.0"]
        rejected = ["v22.23.5", "v22.23.4", "v24.22.3", "v24.23.0", "v24.22.1", "v24.22.2",
                    "v26.13.1", "v26.14.0", "v26.12.1", "v26.13.0",
                    "v20.99.0", "v23.99.0", "v25.99.0", "v27.0.0", "v99.0.0",
                    "v24.24.0-rc.1", "v24.24.0+unreviewed", "garbage"]
        for version in accepted + rejected:
            with self.subTest(version=version):
                result = subprocess.run(
                    ["bash", "-c", 'source "$1" >/dev/null; _node_ok', "test", str(PLUGIN / "setup-tdx.sh")],
                    cwd=self.root, env={**self.env, "MOCK_NODE_VERSION": version},
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode == 0, version in accepted, result.stderr)
        self.assertEqual(self.npm_log(), "")

    def test_zsh_source_support(self):
        if not shutil.which("zsh"):
            self.skipTest("zsh is unavailable")
        result = subprocess.run(
            ["zsh", "-c", 'source "$1" >/dev/null; _node_ok', "test", str(PLUGIN / "setup-tdx.sh")],
            cwd=self.root, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_online_install_requires_audit_and_signature_before_guard(self):
        result = self.run_script("setup-tdx.sh", "install", "A")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.work / "runtime/bin/tdx").is_file())
        log = self.npm_log()
        self.assertIn("--save-exact --ignore-scripts --omit=optional", log)
        self.assertIn("audit signatures", log)
        self.assertIn("--audit-level=high", log)
        manifest = json.loads((self.work / 'runtime/package.json').read_text())
        self.assertEqual(manifest['overrides'], {'tar': '8.1.9', 'cross-spawn': '7.1.2'})
        self.assertIn('--before=', log)
        self.assertIn('--min-release-age-exclude=tar', log)
        self.assertIn('--min-release-age-exclude=cross-spawn', log)
        self.assertNotIn('--min-release-age-exclude=*', log)
        self.assertNotIn(" -g ", log)
        self.assertLess(log.index("install"), log.index("audit signatures"))

    def test_online_failure_removes_unapproved_runtime(self):
        for field, status in [("MOCK_AUDIT_STATUS", "1"), ("MOCK_AUDIT_STATUS", "2"),
                              ("MOCK_SIGNATURE_STATUS", "1"), ("MOCK_INSTALL_STATUS", "1")]:
            with self.subTest(field=field, status=status):
                result = self.run_script("setup-tdx.sh", "install", "A", **{field: status})
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertFalse((self.work / "runtime").exists())
                self.assertFalse((self.work / "tdx_setup.conf").exists())

    def test_migration_requires_policy_verifier_and_supported_npm(self):
        for field in ['tdx-runtime-package.json', 'verify-tdx-runtime.mjs']:
            with self.subTest(missing=field):
                original = self.work / field
                backup = original.read_bytes()
                original.unlink()
                result = self.run_script('setup-tdx.sh', 'install', 'A')
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.work / 'runtime').exists())
                original.write_bytes(backup)
        result = self.run_script('setup-tdx.sh', 'install', 'A', MOCK_UNSUPPORTED_AGE='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.work / 'runtime').exists())

    def test_online_and_bundle_reject_failed_compatibility_gate(self):
        result = self.run_script('setup-tdx.sh', 'install', 'A', MOCK_VERIFY_STATUS='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.work / 'runtime').exists())
        result = self.run_script('scripts/build-tdx-bundle.sh', '2026.10.10', str(self.out), MOCK_VERIFY_STATUS='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_online_failure_restores_previous_runtime(self):
        runtime = self.work / "runtime"
        runtime.mkdir()
        (runtime / "previous-runtime").write_text("unchanged")
        result = self.run_script("setup-tdx.sh", "install", "A", MOCK_AUDIT_STATUS="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((runtime / "previous-runtime").read_text(), "unchanged")
        self.assertFalse((runtime / "node_modules").exists())
        self.assertFalse((self.work / "runtime.old").exists())

    def test_online_rejects_unpinned_version_and_insecure_registry(self):
        for env in [{"TDX_VERSION": "latest"}, {"TDX_VERSION": "^2026.10.10"},
                    {"NPM_REGISTRY": "http://registry.example.invalid/"},
                    {"NPM_REGISTRY": "https://user:token@registry.example.invalid/"}]:
            with self.subTest(env=env):
                result = self.run_script("setup-tdx.sh", "install", "B", **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.npm_log(), "")

    def test_guard_deployment_failure_is_not_success(self):
        (self.work / "tdx-guard.sh").unlink()
        result = self.run_script("setup-tdx.sh", "install", "A")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.work / "runtime").exists())
        self.assertFalse((self.work / "tdx_setup.conf").exists())

    def test_verify_stops_before_auth_on_environment_failure(self):
        (self.work / "tdx_setup.conf").write_text("TDX_SETUP_MODE=A\nTDX_VERSION=2026.10.10\n")
        target = self.work / "runtime/bin/tdx"
        target.parent.mkdir(parents=True)
        target.write_text('#!/bin/bash\\nprintf called >> "$TD_WORKDIR/auth-called"\\n'.replace('\\n', '\n'))
        target.chmod(0o700)
        for env in [{"MOCK_NODE_VERSION": "v24.22.1"}, {"NODE_TLS_REJECT_UNAUTHORIZED": "0"}]:
            result = self.run_script("setup-tdx.sh", "verify", **env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("VERIFY=FAIL", result.stdout)
            self.assertFalse((self.work / "auth-called").exists())

    def test_api_probe_uses_literal_workdir_not_eval(self):
        special = self.root / 'work"$(touch unexpected-eval)'
        special.mkdir()
        (special / "tdx_key.txt").write_text("0/test-only\nus01\n")
        client = special / "td-api.sh"
        client.write_text('#!/bin/bash\nprintf "allow\\tdata/read\\n"\n')
        client.chmod(0o700)
        result = subprocess.run(
            ["bash", "-c", 'source "$1" >/dev/null; _tdapi_check data read', "test", str(PLUGIN / "setup-tdx.sh")],
            cwd=self.root, env={**self.env, "TD_WORKDIR": str(special)},
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "allow")
        self.assertFalse((self.root / "unexpected-eval").exists())

    def test_build_blocks_old_unknown_and_prerelease_node_before_npm(self):
        for version in ["v22.23.4", "v24.22.1", "v26.12.1", "v27.0.0", "v24.22.3-rc.1"]:
            with self.subTest(version=version):
                result = self.run_script("scripts/build-tdx-bundle.sh", "2026.10.10", str(self.out),
                                         MOCK_NODE_VERSION=version)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.npm_log(), "")

    def test_build_blocks_audit_signature_sbom_and_bypass_failures(self):
        cases = [{"MOCK_AUDIT_STATUS": "1"}, {"MOCK_AUDIT_STATUS": "2"},
                 {"MOCK_SIGNATURE_STATUS": "1"}, {"MOCK_SBOM_STATUS": "1"},
                 {"SKIP_SIGNATURE_CHECK": "1"}, {"NODE_TLS_REJECT_UNAUTHORIZED": "0"},
                 {"NPM_MIN_AGE_DAYS": "invalid"}]
        for env in cases:
            with self.subTest(env=env):
                result = self.run_script("scripts/build-tdx-bundle.sh", "2026.10.10", str(self.out), **env)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertEqual(list(self.out.iterdir()), [])

    def test_build_accepts_patched_lts_and_generates_review_files(self):
        result = self.run_script("scripts/build-tdx-bundle.sh", "2026.10.10", str(self.out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for suffix in ["tgz", "tgz.sha256", "audit.txt", "signatures.txt", "compatibility.txt", "package-lock.json", "sbom.cdx.json"]:
            self.assertTrue((self.out / ("tdx-bundle-2026.10.10." + suffix)).is_file(), suffix)


if __name__ == "__main__":
    unittest.main(verbosity=2)
