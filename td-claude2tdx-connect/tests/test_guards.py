#!/usr/bin/env python3
"""Offline guard regressions; all network and tdx calls are replaced by local mocks."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1]
FAKE_KEY = "0/" + "a" * 40


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tdx-guard-tests-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("TDX_", "TD_", "NODE_", "PYTHON"))}
        self.env.update(PATH=str(self.bin) + ":" + os.environ["PATH"], TD_WORKDIR=str(self.work),
                        TDX_API_KEY=FAKE_KEY, TDX_SITE="us01", MOCK_NODE_VERSION="v24.24.0",
                        MOCK_NODE_LOG=str(self.root / "node.log"), MOCK_CURL_LOG=str(self.root / "curl.log"))
        entry = self.work / "runtime/node_modules/@treasuredata/tdx/dist/bin.js"
        entry.parent.mkdir(parents=True)
        entry.write_text("// test-only placeholder, never executed\n")
        self.tool("node", '''#!/bin/bash
if [ "$1" = -v ]; then printf '%s\\n' "$MOCK_NODE_VERSION"
else printf '%s\\n' "$*" >> "$MOCK_NODE_LOG"; fi
''')
        self.tool("curl", '''#!/bin/bash
printf '%s\\n' "$*" >> "$MOCK_CURL_LOG"
[ -z "${TDX_API_KEY:-}" ] || exit 98
args=("$@")
for ((i=0; i<${#args[@]}; i++)); do
  [ "${args[i]}" != -o ] || printf '{"databases":[]}\\n' > "${args[i+1]}"
done
printf 200
''')
        self.policy()

    def tool(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o700)

    def policy(self, data="read", workflow="read"):
        (self.work / "tdx_policy.conf").write_text(
            f"data={data}\nworkflow={workflow}\ncdp=read\njourney=read\nengage=read\nai=none\nadmin=none\n")

    def run_guard(self, args, api=False, check=True, **env):
        script = PLUGIN / ("td-api.sh" if api else "tdx-guard.sh")
        return subprocess.run(["bash", str(script), *(["--check"] if check else []), *args],
                              cwd=self.root, env={**self.env, **env}, capture_output=True,
                              text=True, timeout=15)

    def test_sql_read_and_write_classification(self):
        for api in [False, True]:
            for sql in ["select 1", "select 1;", "WITH t AS (SELECT 1) SELECT * FROM t"]:
                with self.subTest(api=api, sql=sql):
                    args = ["query", "db", sql] if api else ["query", sql]
                    result = self.run_guard(args, api=api)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("data/read", result.stdout)
            for sql in ["INSERT INTO t SELECT 1", "SELECT 1; DELETE FROM t", "/* comment */ SELECT 1",
                        "WITH src AS (SELECT '--' AS val) INSERT OVERWRITE TABLE target SELECT * FROM src",
                        "SELECT '/*' AS val; DROP TABLE target"]:
                with self.subTest(api=api, sql=sql):
                    args = ["query", "db", sql] if api else ["query", sql]
                    result = self.run_guard(args, api=api)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn("data/write", result.stdout)

    def test_help_after_end_of_options_does_not_bypass_policy(self):
        (self.work / "tdx_policy.conf").unlink()
        for args in [["wf", "push", "--", "--help"], ["wf", "push", "--", "--dry-run"]]:
            result = self.run_guard(args)
            self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.run_guard(["wf", "--help"]).returncode, 0)

    def test_api_get_only_allows_known_read_routes(self):
        for service, route in [("api", "/v3/database/list"), ("api", "/v3/job/show/123"),
                               ("workflow", "/api/projects"), ("cdp", "/audiences")]:
            result = self.run_guard(["get", service, route], api=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for service, route in [("api", "/v3/user/list"), ("workflow", "/api/secrets"),
                               ("api", "/v3/job/show/123/../../user/list"),
                               ("api", "/v3/%75ser/list"), ("api", "/v3/{database,user}/list")]:
            result = self.run_guard(["get", service, route], api=True)
            self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_api_dedicated_commands_reject_path_syntax(self):
        for args in [["tables", "../user"], ["describe", "db", "../../user/list"],
                     ["job-status", "1/../../user/list"], ["segments", "%2e%2e"],
                     ["wf-attempts", "20&includeSecrets=true"], ["unknown-command"]]:
            with self.subTest(command=args[0]):
                self.assertNotEqual(self.run_guard(args, api=True).returncode, 0)
                self.assertFalse((self.root / "curl.log").exists())

    def test_audit_failure_prevents_execution(self):
        (self.work / "tdx_audit.log").mkdir()
        for api in [False, True]:
            result = self.run_guard(["databases"], api=api, check=False)
            self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "node.log").exists())
        self.assertFalse((self.root / "curl.log").exists())

    def test_node_floor_blocks_execution(self):
        accepted = ["v22.24.0", "v24.24.0", "v24.24.1", "v26.15.0"]
        rejected = ["v22.23.5", "v22.23.4", "v24.23.0", "v24.22.3", "v24.22.1", "v26.14.0", "v26.13.1",
                    "v26.12.1", "v25.99.0", "v27.0.0", "v24.24.0-rc.1"]
        for version in accepted + rejected:
            with self.subTest(version=version):
                result = self.run_guard(["databases"], check=False, MOCK_NODE_VERSION=version)
                self.assertEqual(result.returncode == 0, version in accepted, result.stderr)

    def test_tls_disabled_blocks_tdx_before_execution(self):
        result = self.run_guard(["databases"], check=False, NODE_TLS_REJECT_UNAUTHORIZED="0")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "node.log").exists())

    def test_api_python_does_not_import_from_cwd(self):
        marker = self.root / "untrusted-import"
        (self.root / "json.py").write_text(f"open({str(marker)!r}, 'w').write('unexpected import')\n")
        result = self.run_guard(["databases"], api=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(marker.exists())
        args = (self.root / "curl.log").read_text()
        self.assertNotIn(FAKE_KEY, args)
        self.assertIn("--globoff", args)
        self.assertIn("--proto =https", args)

    def test_api_rejects_credential_config_metacharacters_before_curl(self):
        for key in [FAKE_KEY + '"', FAKE_KEY + "\\", FAKE_KEY + "\n", "not-a-key"]:
            with self.subTest(key_type="invalid fixture"):
                result = self.run_guard(["databases"], api=True, check=False, TDX_API_KEY=key)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(key, result.stdout + result.stderr)
                self.assertFalse((self.root / "curl.log").exists())

    def test_write_requires_both_policy_and_confirmation(self):
        self.policy(data="write", workflow="write")
        for api in [False, True]:
            args = ["query", "db", "INSERT INTO t SELECT 1"] if api else ["query", "INSERT INTO t SELECT 1"]
            self.assertNotEqual(self.run_guard(args, api=api).returncode, 0)
            self.assertEqual(self.run_guard(args, api=api, TD_ALLOW_WRITE="1").returncode, 0)
        self.assertEqual(self.run_guard(["wf", "push", ".", "--dry-run"]).returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
