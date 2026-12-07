"""Offline inventory contract tests; all transport is mocked or prohibited."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import inventory_fetch as inventory

SENTINEL = "DO_NOT_DISCLOSE_API_KEY"


class FakeAPI:
    def __init__(self):
        self.calls = []
        self.responses = {
            "/v3/user/show": {"id": 9, "administrator": True, "email": "actor@example.invalid"},
            "/v3/access_control/users/9": {"account_id": 123},
            inventory.POLICIES: [{"id": 7, "account_id": 123, "name": "Existing", "description": "Read-only inventory", "user_count": 2,
                                  "email": "metadata@example.invalid", "ignored": SENTINEL}],
            inventory.POLICIES + "/7/permissions": {"UnknownResource": [{"operation": "future-operation", "ids": {"unexpected": [False, None, 1.5]}, "future": ["retain"]}]},
            inventory.POLICIES + "/7/column_permissions": {"column_permissions": [{"future": {"selector": False}, "masking": "unknown"}]},
            inventory.POLICIES + "/7/users": [{"id": 80, "email": "private@example.invalid", "name": "Private", "permissions": {"secret": SENTINEL}},
                                               {"user_id": "81", "email": "other@example.invalid", "direct_permissions": {"ignored": SENTINEL}}],
        }

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method != "GET" or body is not None or path not in self.responses:
            raise AssertionError("Unexpected transport request")
        result = self.responses[path]
        if isinstance(result, Exception):
            raise result
        return copy.deepcopy(result)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / "inventory.json"
        self.fake = FakeAPI()
        self.network = mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=AssertionError("Network forbidden"))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.env = mock.patch.dict(os.environ, {"TD_API_KEY": SENTINEL})
        self.env.start()
        self.addCleanup(self.env.stop)

    def collect(self):
        return inventory.collect_inventory(self.fake, "us01", "123")

    def run_main(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(inventory, "create_client", return_value=self.fake) as factory, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = inventory.main(["--region", "us01", "--account-id", "123", "--output", str(self.output), *extra])
        self.assertNotIn(SENTINEL, out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue(), factory

    def test_exact_snapshot_and_privacy(self):
        result = self.collect()
        inventory.validate_snapshot(result)
        self.assertEqual(set(result), {"schema_version", "kind", "source", "target", "collection", "policies"})
        self.assertEqual(result["target"], {"region": "us01", "account_id": "123"})
        self.assertEqual(result["collection"]["inventory_status"], "ok")
        self.assertEqual(result["collection"]["policies_listed"], 1)
        policy = result["policies"][0]
        self.assertEqual(set(policy), {"id", "account_id", "name", "description", "user_count", "sections"})
        self.assertEqual((policy["id"], policy["account_id"]), ("7", "123"))
        self.assertEqual(policy["sections"]["users"], {"status": "ok", "data": [{"user_id": "80"}, {"user_id": "81"}]})
        text = json.dumps(result)
        self.assertNotIn("@example.invalid", text)
        self.assertNotIn(SENTINEL, text)
        self.assertNotIn("direct_permissions", text)
        self.assertEqual([call[1] for call in self.fake.calls], ["/v3/user/show", "/v3/access_control/users/9", inventory.POLICIES,
                                                              *[inventory.POLICIES + "/7/" + name for name in inventory.SECTIONS]])
        self.assertTrue(all(call[0] == "GET" and call[2] is None for call in self.fake.calls))

    def test_optional_description_and_multiline_text_are_supported(self):
        policy = self.fake.responses[inventory.POLICIES][0]
        del policy['description']
        self.assertEqual(self.collect()['policies'][0]['description'], '')
        policy['description'] = '担当範囲\n分析用\tDB\r\n用途を確認'
        snapshot = self.collect()
        self.assertEqual(snapshot['policies'][0]['description'], policy['description'])
        inventory.save_snapshot(self.output, snapshot)
        self.assertEqual(inventory.load_snapshot(self.output), snapshot)

    def test_snapshot_time_order_must_be_honest(self):
        snapshot = self.collect()
        snapshot['collection']['finished_at'] = '2000-01-01T00:00:00Z'
        with self.assertRaises(ValueError):
            inventory.validate_snapshot(snapshot)

    def test_unknown_grants_and_malformed_selector_values_retained(self):
        result = self.collect()["policies"][0]["sections"]
        self.assertEqual(result["permissions"]["data"], self.fake.responses[inventory.POLICIES + "/7/permissions"])
        self.assertEqual(result["column_permissions"]["data"], self.fake.responses[inventory.POLICIES + "/7/column_permissions"]["column_permissions"])

    def test_transport_refuses_writes_bodies_and_unknown_paths(self):
        client = inventory.ReadOnlyClient("us01", self.fake)
        for method, path, body in [("POST", inventory.POLICIES, {}), ("PATCH", inventory.POLICIES + "/7/permissions", {}),
                                   ("DELETE", inventory.POLICIES + "/7", None), ("get", inventory.POLICIES, None),
                                   ("GET", inventory.POLICIES, {}), ("GET", inventory.POLICIES + "/7", None),
                                   ("GET", inventory.POLICIES + "/7/users?include_identity=1", None),
                                   ("GET", "https://example.invalid/", None)]:
            with self.subTest(method=method, path=path), self.assertRaises(inventory.PolicyError):
                client.request(method, path, body)
        self.assertEqual(self.fake.calls, [])

    def test_identity_and_listing_fail_closed_before_output(self):
        cases = [("/v3/user/show", {"id": 9, "administrator": 1}),
                 ("/v3/user/show", {"id": True, "account_owner": True}),
                 ("/v3/user/show", RuntimeError(SENTINEL)),
                 ("/v3/access_control/users/9", {"account_id": "999"}),
                 (inventory.POLICIES, RuntimeError(SENTINEL)),
                 (inventory.POLICIES, {"policies": []}),
                 (inventory.POLICIES, [{"id": 7, "account_id": 999, "name": "Wrong", "description": "Wrong"}]),
                 (inventory.POLICIES, [{"id": 7, "account_id": 123, "name": 9, "description": "Invalid"}])]
        for path, response in cases:
            with self.subTest(path=path, response_type=type(response)):
                self.fake = FakeAPI()
                self.fake.responses[path] = response
                code, stdout, stderr, _ = self.run_main()
                self.assertEqual(code, 1)
                self.assertFalse(self.output.exists())
                self.assertFalse(any(call[1].endswith("/permissions") for call in self.fake.calls))
                self.assertEqual(stdout, "")
                self.assertIn("blocked", stderr)

    def test_owner_is_accepted_and_empty_inventory_is_not_probed(self):
        self.fake.responses["/v3/user/show"] = {"id": "9", "account_owner": True}
        self.fake.responses[inventory.POLICIES] = []
        self.assertEqual(self.collect()["policies"], [])
        self.assertEqual(len(self.fake.calls), 3)

    def test_duplicate_ids_and_cap_abort_without_truncation(self):
        for duplicate in (True, False):
            with self.subTest(duplicate=duplicate):
                self.fake = FakeAPI()
                item = copy.deepcopy(self.fake.responses[inventory.POLICIES][0])
                item["id"] = "7" if duplicate else 8
                self.fake.responses[inventory.POLICIES].append(item)
                code, _, _, _ = self.run_main(*([] if duplicate else ["--max-policies", "1"]))
                self.assertEqual(code, 1)
                self.assertFalse(self.output.exists())
                self.assertEqual(len(self.fake.calls), 3)

    def test_default_cap_blocks_all_details_without_truncating(self):
        base = self.fake.responses[inventory.POLICIES][0]
        self.fake.responses[inventory.POLICIES] = [dict(base, id=str(index)) for index in range(1001)]
        code, _, _, _ = self.run_main()
        self.assertEqual(code, 1)
        self.assertFalse(self.output.exists())
        self.assertEqual(len(self.fake.calls), 3)

    def test_complete_listing_validated_before_any_details(self):
        self.fake.responses[inventory.POLICIES].append({"id": "8", "account_id": "999", "name": "Other", "description": "Wrong account"})
        with self.assertRaises(ValueError):
            self.collect()
        self.assertEqual(len(self.fake.calls), 3)

    def test_partial_snapshot_is_persisted_with_fixed_errors(self):
        self.fake.responses[inventory.POLICIES + "/7/permissions"] = RuntimeError("API body " + SENTINEL)
        self.fake.responses[inventory.POLICIES + "/7/column_permissions"] = None
        code, stdout, stderr, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertEqual(stderr, "")
        self.assertEqual(json.loads(stdout)["sections_unavailable"], 2)
        snapshot = inventory.load_snapshot(self.output)
        self.assertEqual(snapshot["collection"]["inventory_status"], "ok")
        sections = snapshot["policies"][0]["sections"]
        self.assertEqual(sections["permissions"], {"status": "unavailable", "error": "read_failed"})
        self.assertEqual(sections["column_permissions"], {"status": "unavailable", "error": "unexpected_schema"})
        self.assertEqual(sections["users"]["status"], "ok")
        self.assertNotIn(SENTINEL, self.output.read_text())

    def test_bad_sections_never_become_fabricated_empty_arrays(self):
        for name, invalid in [("permissions", {"Databases": ["bad"]}), ("column_permissions", [None]), ("users", {"users": []}),
                              ("users", [{"id": "80"}, {"user_id": 80}]), ("users", [{"id": True}]),
                              ("permissions", {"Future": [{"value": float("nan")}]}),
                              ("permissions", {"Future": [{"value": "unsafe\x00"}]})]:
            with self.subTest(name=name, invalid=type(invalid)):
                self.fake = FakeAPI()
                self.fake.responses[inventory.POLICIES + "/7/" + name] = invalid
                section = self.collect()["policies"][0]["sections"][name]
                self.assertEqual(section, {"status": "unavailable", "error": "unexpected_schema"})

    def test_user_count_is_metadata_not_a_detail_consistency_claim(self):
        self.fake.responses[inventory.POLICIES][0]["user_count"] = 999
        self.assertEqual(self.collect()["policies"][0]["user_count"], 999)
        del self.fake.responses[inventory.POLICIES][0]["user_count"]
        self.assertIsNone(self.collect()["policies"][0]["user_count"])
        for count in (None, True, -1, "2"):
            self.fake.responses[inventory.POLICIES][0]["user_count"] = count
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.collect()

    def test_success_is_private_exclusive_and_fsynced(self):
        with mock.patch.object(inventory.os, "fsync", wraps=os.fsync) as sync:
            code, stdout, stderr, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertEqual(json.loads(stdout)["sections_ok"], 3)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o600)
        self.assertEqual(sync.call_count, 2)
        before = self.output.read_bytes()
        code, _, _, factory = self.run_main()
        self.assertEqual(code, 1)
        factory.assert_not_called()
        self.assertEqual(self.output.read_bytes(), before)

    def test_symlink_missing_parent_and_bad_target_block_before_client(self):
        for kind in ("symlink", "missing_parent", "account", "zero", "cap"):
            with self.subTest(kind=kind):
                self.output = Path(self.temp.name) / kind
                extra = []
                if kind == "symlink":
                    self.output.symlink_to(Path(self.temp.name) / "absent")
                elif kind == "missing_parent":
                    self.output = self.output / "output.json"
                elif kind == "account":
                    extra = ["--account-id", "123x"]
                elif kind == "zero":
                    extra = ["--account-id", "000"]
                else:
                    extra = ["--max-policies", "0"]
                code, _, _, factory = self.run_main(*extra)
                self.assertEqual(code, 1)
                factory.assert_not_called()
        self.assertEqual(self.fake.calls, [])

    def test_snapshot_strict_validation(self):
        original = self.collect()
        def change(path, value):
            result = copy.deepcopy(original)
            node = result
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            return result
        invalid = [( ["schema_version"], True), (["source"], "other"), (["target", "region"], "jp01"),
                   (["target", "account_id"], 123), (["target", "account_id"], "0"),
                   (["collection", "policies_listed"], True), (["collection", "policies_listed"], 2),
                   (["collection", "inventory_status"], "partial"), (["collection", "started_at"], "2026-12-07T00:00:00"),
                   (["collection", "finished_at"], "2026-02-30T00:00:00Z"),
                   (["policies", 0, "id"], 7), (["policies", 0, "account_id"], "999"),
                   (["policies", 0, "name"], "bad\x1b"), (["policies", 0, "description"], None),
                   (["policies", 0, "user_count"], True), (["policies", 0, "user_count"], -1),
                   (["policies", 0, "sections", "permissions"], {"status": "unavailable", "error": "raw body"}),
                   (["policies", 0, "sections", "permissions"], {"status": "unavailable", "error": "read_failed", "data": {}}),
                   (["policies", 0, "sections", "users"], {"status": "ok", "data": [{"user_id": "80", "email": "private"}]}),
                   (["policies", 0, "sections", "users"], {"status": "ok", "data": [{"user_id": "80"}, {"user_id": "80"}]}),
                   (["policies", 0, "sections", "column_permissions"], {"status": "ok", "data": {"column_permissions": []}})]
        for path, value in invalid:
            with self.subTest(path=path), self.assertRaises(ValueError):
                inventory.validate_snapshot(change(path, value))
        for extra in (dict(original, include_identity=True), dict(original, target=dict(original["target"], environment="production")),
                      dict(original, policies=original["policies"] * 2, collection=dict(original["collection"], policies_listed=2))):
            with self.assertRaises(ValueError):
                inventory.validate_snapshot(extra)
        for source in ("sample", "imported"):
            inventory.validate_snapshot(dict(original, source=source))

    def test_loader_duplicate_keys_nan_and_size_limit(self):
        snapshot = self.collect()
        valid = json.dumps(snapshot)
        for content in ('{"schema_version":1,"schema_version":1}',
                        valid.replace('"schema_version": 1', '"schema_version": NaN'),
                        valid.replace('"schema_version": 1', '"schema_version": Infinity'),
                        valid.replace('"ids": {', '"ids": {"same":1,"same":2,'),
                        valid.replace('"user_count": 2', '"user_count": 1e999'), "[]", "not-json"):
            self.output.write_text(content)
            with self.subTest(prefix=content[:20]), self.assertRaises(ValueError):
                inventory.load_snapshot(self.output)
        self.output.write_text(valid)
        self.assertEqual(inventory.load_snapshot(self.output), snapshot)
        with mock.patch.object(inventory, "MAX_SNAPSHOT_BYTES", 20), self.assertRaises(ValueError):
            inventory.load_snapshot(self.output)

    def test_absolute_isolated_cli_and_safe_argparse_diagnostics(self):
        script = str(ROOT / "scripts" / "inventory_fetch.py")
        for args, expected in [(["--help"], 0), (["--api-key", SENTINEL], 1),
                               (["--region", SENTINEL, "--account-id", "123", "--output", str(self.output)], 1),
                               (["--region", "us01", "--account-id", "123", "--output", str(self.output), "--yes"], 1)]:
            result = subprocess.run([sys.executable, "-I", "-B", script, *args], capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, expected)
            self.assertNotIn(SENTINEL, result.stdout + result.stderr)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
