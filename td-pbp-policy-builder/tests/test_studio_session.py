"""Offline Studio-session adapter tests: every tdx subprocess is mocked."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback
import unittest
from unittest import mock
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import inventory_fetch as inventory
import studio_session as studio

SECRET = "PRIVATE_OUTPUT_NEVER_DISPLAY"
USER = ("tdx", "user", "--json")
CURRENT = ("tdx", "policy", "--json")
LIST = ("tdx", "policy", "list", "--json")
SHOW = ("tdx", "policy", "show", "7", "--json")
STATUS = ("tdx", "status", "--no-color")
POLICY = studio.POLICIES + "/7"


class StudioSessionTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.responses = {
            STATUS: b"tdx profile: N/A (site: us01)\nCredential type: private\nUser: private@example.invalid\nName: Private Actor\nAccount ID: 123\n[context]\nsite: us01 (default)\n",
            USER: {"id": 9, "account_id": 123, "administrator": True, "account_owner": False,
                   "name": "Private Actor", "email": "private@example.invalid", "token": SECRET},
            CURRENT: {"user_id": 9, "account_id": 123, "permissions": {"Secret": [{"value": SECRET}]},
                      "policies": [{"name": "Not needed", "secret": SECRET}], "email": "private@example.invalid"},
            LIST: [{"id": 7, "account_id": 123, "name": "Existing", "description": "Policy metadata", "user_count": 1,
                    "token": SECRET, "email": "metadata@example.invalid"}],
            SHOW: {"id": 7, "account_id": 123, "name": "Existing", "description": "Policy metadata", "user_count": 1,
                   "permissions": {"Databases": [{"operation": "query", "ids": "1"}]},
                   "users": [{"id": 80, "email": "assigned@example.invalid", "name": "Private Assignee"}],
                   "unexpected": SECRET},
        }
        for patch in (
            mock.patch.dict(os.environ, {}, clear=True),
            mock.patch.object(subprocess, "run", side_effect=self.run_tdx),
            mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=AssertionError("Network forbidden")),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = studio.StudioSessionClient("us01")

    def run_tdx(self, args, **kwargs):
        command = tuple(args)
        self.calls.append((command, kwargs))
        if command not in self.responses:
            raise AssertionError("Unexpected subprocess command")
        value = self.responses[command]
        if isinstance(value, BaseException):
            raise value
        if isinstance(value, subprocess.CompletedProcess):
            return value
        raw = value if isinstance(value, bytes) else json.dumps(value, allow_nan=True).encode("utf-8")
        return subprocess.CompletedProcess(args, 0, stdout=raw, stderr=("Found\n" + SECRET).encode())

    def commands(self):
        return [command for command, _ in self.calls]

    def request(self, suffix="/permissions"):
        return self.client.request("GET", POLICY + suffix)

    def assert_safe_error(self, operation):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with self.assertRaises(studio.PolicyError) as raised:
                operation()
        self.assertEqual(stdout.getvalue() + stderr.getvalue(), "")
        self.assertNotIn(SECRET, str(raised.exception))
        self.assertNotIn(SECRET, "".join(traceback.format_exception(type(raised.exception), raised.exception, raised.exception.__traceback__)))
        self.assertIsNone(raised.exception.__context__ if raised.exception.__suppress_context__ is False else None)
        return str(raised.exception)

    def test_existing_session_works_without_api_key_or_credential_files(self):
        self.assertNotIn("TD_API_KEY", os.environ)
        with mock.patch("builtins.open", side_effect=AssertionError("Credential file read forbidden")), \
             mock.patch.object(Path, "open", side_effect=AssertionError("Credential file read forbidden")):
            actor = self.client.request("GET", "/v3/user/show")
            identity = self.client.request("GET", "/v3/access_control/users/9")
            listing = self.client.request("GET", studio.POLICIES)
            grants = self.request()
        self.assertEqual(actor, {"id": "9", "account_id": "123", "administrator": True, "account_owner": False})
        self.assertEqual(identity, {"user_id": "9", "account_id": "123"})
        self.assertEqual(listing, [{"id": "7", "account_id": "123", "name": "Existing", "description": "Policy metadata", "user_count": 1}])
        self.assertEqual(grants, self.responses[SHOW]["permissions"])
        for key in ("context", "user", "current", "list"):
            text = json.dumps(self.client._cache[key])
            self.assertNotIn("@example.invalid", text)
            self.assertNotIn(SECRET, text)
            self.assertNotIn("Private Actor", text)
        self.assertEqual(self.commands(), [STATUS, USER, CURRENT, LIST, SHOW])
        self.assertEqual(self.client._base, "https://api.treasuredata.com")
        self.assertIs(self.client.supports_writes, False)
        self.assertIs(self.client.supports_columns, False)

    def test_keychain_denied_on_status_gives_recovery_and_reads_nothing_else(self):
        self.responses[STATUS] = subprocess.CompletedProcess(STATUS, 1, stdout=b"",
                                                            stderr=("Warning: Keychain access denied. " + SECRET).encode())
        message = self.assert_safe_error(lambda: self.client.request("GET", "/v3/user/show"))
        self.assertIn("keychain", message.lower())
        self.assertIn("connector_kind='td'", message)
        self.assertIn("Settings > Connections", message)
        self.assertIn("do not run `tdx auth setup`", message)
        self.assertEqual(self.commands(), [STATUS])

    def test_keychain_denied_on_identity_command_is_recognised(self):
        self.responses[USER] = subprocess.CompletedProcess(USER, 1, stdout=b"", stderr=b"Keychain access denied")
        message = self.assert_safe_error(lambda: self.client.request("GET", "/v3/user/show"))
        self.assertIn("connector_kind='td'", message)
        self.assertEqual(self.commands(), [STATUS, USER])

    def test_no_credential_header_with_exit_zero_fails_closed_before_account_reads(self):
        self.responses[STATUS] = b"tdx profile: N/A (site: us01)\nNo credential found\nAuthentication failed\n"
        message = self.assert_safe_error(lambda: self.client.request("GET", "/v3/user/show"))
        self.assertIn("connector_kind='td'", message)
        self.assertEqual(self.commands(), [STATUS])

    def test_other_command_failures_keep_the_generic_message(self):
        self.responses[USER] = subprocess.CompletedProcess(USER, 1, stdout=b"", stderr=("boom " + SECRET).encode())
        message = self.assert_safe_error(lambda: self.client.request("GET", "/v3/user/show"))
        self.assertNotIn("connector_kind", message)
        self.assertIn("failed or timed out", message)

    def test_subprocess_options_and_exact_commands(self):
        self.request()
        for command, kwargs in self.calls:
            self.assertNotIn("api", command)
            self.assertNotIn("auth", command)
            self.assertFalse(any(arg.startswith(("--profile", "--site")) for arg in command))
            self.assertEqual(kwargs, {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
                                      "stderr": subprocess.PIPE, "shell": False, "check": False, "timeout": 30})

    def test_lazily_cached_commands_and_defensive_copies(self):
        self.assertEqual(self.calls, [])
        actor = self.client.request("GET", "/v3/user/show")
        actor["id"] = "999"
        self.assertEqual(self.client.request("GET", "/v3/user/show")["id"], "9")
        listing = self.client.request("GET", studio.POLICIES)
        listing[0]["id"] = "999"
        grants = self.request()
        grants.clear()
        self.assertTrue(self.request())
        metadata = self.request("")
        self.assertEqual(set(metadata), {"id", "account_id", "name", "description", "user_count"})
        users = self.request("/users")
        self.assertEqual(users, self.responses[SHOW]["users"])
        users[0]["id"] = "999"
        self.assertEqual(self.request("/users")[0]["id"], 80)
        self.assertEqual(self.commands(), [STATUS, USER, CURRENT, LIST, SHOW])

    def test_fixed_hosts_and_japan_alias_compare_canonically(self):
        for requested, actual in (("us01", "us01"), ("ap01", "co.jp"), ("co.jp", "ap01"),
                                  ("eu01", "eu01"), ("ap02", "ap02")):
            with self.subTest(requested=requested, actual=actual):
                self.responses[STATUS] = ("tdx profile: existing (from session) (site: " + actual + ")\n").encode()
                client = studio.StudioSessionClient(requested)
                self.assertEqual(client._base, "https://" + studio.HOSTS[requested])
                client.request("GET", "/v3/user/show")
        self.calls.clear()
        for invalid in ("jp01", "https://example.invalid", "us01/", "US01", None, [], {}):
            with self.subTest(invalid=invalid):
                self.assert_safe_error(lambda: studio.StudioSessionClient(invalid))
        self.assertEqual(self.calls, [])

    def test_context_mismatch_unknown_unparseable_duplicate_stop_all_account_reads(self):
        for raw in (b"tdx profile: N/A (site: ap01)\n", b"tdx profile: N/A (site: unknown)\n",
                    b"site: us01\n", b'{"site":"us01"}', b"(site: us01)\n",
                    b"tdx profile: N/A (site: us01)\ntdx profile: other (site: us01)\n",
                    b"tdx profile: N/A (site: us01)\nother (site: ap02)\n",
                    b"tdx profile: N/A (site: us01) trailing\n", b"\x1b[1mtdx profile: N/A (site: us01)\n"):
            with self.subTest(raw=raw):
                self.calls.clear()
                self.client = studio.StudioSessionClient("us01")
                self.responses[STATUS] = raw
                self.assert_safe_error(lambda: self.client.request("GET", "/v3/user/show"))
                self.assert_safe_error(lambda: self.client.request("GET", studio.POLICIES))
                self.assertEqual(self.commands(), [STATUS])
                self.assertEqual(self.client._cache, {})

    def test_writes_bodies_unknown_paths_and_nondigit_ids_rejected_before_subprocess(self):
        cases = [("POST", studio.POLICIES, {}), ("PATCH", POLICY + "/permissions", {}),
                 ("DELETE", POLICY, None), ("get", studio.POLICIES, None), ("GET", studio.POLICIES, {}),
                 ("GET", "https://example.invalid/", None), ("GET", POLICY + "/users?all=1", None),
                 ("GET", studio.POLICIES + "/--help/permissions", None), ("GET", studio.POLICIES + "/name", None),
                 ("GET", POLICY + "/", None), ("GET", "/v3/access_control/users/9/", None),
                 ("GET", "/v3/access_control/users/٩", None), ("GET", None, None)]
        for method, path, body in cases:
            with self.subTest(method=method, path=path):
                self.assert_safe_error(lambda: self.client.request(method, path, body))
        self.assertEqual(self.calls, [])

    def test_other_users_and_unknown_numeric_policies_are_not_probed(self):
        self.assert_safe_error(lambda: self.client.request("GET", "/v3/access_control/users/80"))
        self.assertEqual(self.commands(), [STATUS, USER])
        self.assert_safe_error(lambda: self.client.request("GET", studio.POLICIES + "/800/permissions"))
        self.assertEqual(self.commands(), [STATUS, USER, CURRENT, LIST])

    def test_parent_inventory_strips_assignee_identity_and_marks_columns_unavailable(self):
        snapshot = inventory.collect_inventory(self.client, "us01", "123")
        sections = snapshot["policies"][0]["sections"]
        self.assertEqual(sections["permissions"]["status"], "ok")
        self.assertEqual(sections["users"], {"status": "ok", "data": [{"user_id": "80"}]})
        self.assertEqual(sections["column_permissions"], {"status": "unavailable", "error": "read_failed"})
        self.assertNotIn("@example.invalid", json.dumps(snapshot))
        self.assertNotIn(SECRET, json.dumps(snapshot))
        self.assertEqual(self.commands(), [STATUS, USER, CURRENT, LIST, SHOW])

    def test_parent_must_verify_approved_account_before_policy_listing(self):
        with self.assertRaises(ValueError):
            inventory.collect_inventory(self.client, "us01", "999")
        self.assertEqual(self.commands(), [STATUS, USER, CURRENT])

    def test_missing_column_is_unknown_but_explicit_empty_future_field_is_empty(self):
        message = self.assert_safe_error(lambda: self.request("/column_permissions"))
        self.assertIn("unavailable", message)
        self.assertNotIn("column_permissions", self.client._cache[("show", "7")])
        self.responses[SHOW]["column_permissions"] = []
        self.client = studio.StudioSessionClient("us01")
        self.assertEqual(self.request("/column_permissions"), [])
        self.assertIs(self.client.supports_columns, False)
        self.responses[SHOW]["column_permissions"] = [{"tags": ["pii"], "masking": "future"}]
        self.client = studio.StudioSessionClient("us01")
        self.assertEqual(self.request("/column_permissions"), self.responses[SHOW]["column_permissions"])

    def test_optional_metadata_and_empty_inventory_need_no_show(self):
        for key in ("description", "user_count"):
            del self.responses[LIST][0][key]
            del self.responses[SHOW][key]
        self.assertEqual(self.request(""), {"id": "7", "account_id": "123", "name": "Existing"})
        self.responses[LIST] = []
        self.calls.clear()
        self.client = studio.StudioSessionClient("us01")
        self.assertEqual(inventory.collect_inventory(self.client, "us01", "123")["policies"], [])
        self.assertEqual(self.commands(), [STATUS, USER, CURRENT, LIST])

    def test_account_owner_without_admin_flag_is_supported(self):
        self.responses[USER] = {"id": "9", "account_owner": True, "email": "private@example.invalid"}
        self.assertEqual(self.request(), self.responses[SHOW]["permissions"])

    def test_user_and_current_identity_wrong_shapes_and_mismatches_fail_closed(self):
        cases = [(USER, []), (USER, {"id": True, "administrator": True}),
                 (USER, {"id": 9, "administrator": 1}), (USER, {"id": 9, "administrator": False}),
                 (CURRENT, []), (CURRENT, {"user_id": 80, "account_id": 123}),
                 (CURRENT, {"user_id": 9}), (CURRENT, {"user_id": 9, "account_id": 999}),
                 (CURRENT, {"user_id": 9, "account_id": True})]
        original = copy.deepcopy(self.responses)
        for command, response in cases:
            with self.subTest(command=command, response=response):
                self.responses = copy.deepcopy(original)
                self.responses[command] = response
                self.client = studio.StudioSessionClient("us01")
                self.calls.clear()
                self.assert_safe_error(lambda: self.client.request("GET", studio.POLICIES))
                self.assertNotIn(LIST, self.commands())
                self.assertNotIn(SHOW, self.commands())

    def test_list_wrong_shapes_duplicate_ids_and_account_mismatch_fail_before_show(self):
        cases = [{"policies": []}, [None], [{"id": 7, "account_id": 999, "name": "Existing"}],
                 [{"id": True, "account_id": 123, "name": "Existing"}],
                 [{"id": 7, "account_id": 123, "name": None}],
                 [{"id": 7, "account_id": 123, "name": "Existing", "description": None}],
                 [{"id": 7, "account_id": 123, "name": "Existing", "user_count": True}],
                 [{"id": 7, "account_id": 123, "name": "Existing", "user_count": -1}],
                 self.responses[LIST] * 2,
                 self.responses[LIST] + [{"id": 8, "account_id": 999, "name": "Other"}]]
        for response in cases:
            with self.subTest(response=response):
                self.responses[LIST] = response
                self.client = studio.StudioSessionClient("us01")
                self.calls.clear()
                self.assert_safe_error(self.request)
                self.assertNotIn(SHOW, self.commands())

    def test_show_wrong_identity_or_metadata_never_returns_any_section(self):
        original = copy.deepcopy(self.responses[SHOW])
        for response in ([], None, dict(original, id=8), dict(original, account_id=999),
                         dict(original, name="Changed"), dict(original, id="7/permissions")):
            with self.subTest(response_type=type(response)):
                self.responses[SHOW] = response
                self.client = studio.StudioSessionClient("us01")
                self.calls.clear()
                self.assert_safe_error(self.request)
                self.assert_safe_error(lambda: self.request("/users"))
                self.assertEqual(self.commands().count(SHOW), 1)

    def test_section_wrong_shapes_are_not_fabricated_empty(self):
        original = copy.deepcopy(self.responses[SHOW])
        for section, bad in (("permissions", None), ("permissions", {"Databases": [False]}),
                             ("users", {}), ("users", [None]), ("users", [{"id": True}]),
                             ("users", [{"id": 80}, {"user_id": "80"}]),
                             ("column_permissions", None), ("column_permissions", [False])):
            with self.subTest(section=section, shape=type(bad)):
                self.responses[SHOW] = dict(original, **{section: bad})
                self.client = studio.StudioSessionClient("us01")
                self.assert_safe_error(lambda: self.request("/" + section))
                self.assertEqual(self.request("")["id"], "7")
        self.responses[SHOW] = {key: value for key, value in original.items() if key != "permissions"}
        self.client = studio.StudioSessionClient("us01")
        self.assert_safe_error(self.request)
        self.assertEqual(self.request("/users"), original["users"])

    def test_strict_json_rejects_duplicate_nonfinite_banners_invalid_utf8_and_size(self):
        invalid = [b'{"id":9,"id":9,"administrator":true}', b'{"id":9,"secret":NaN}',
                   b'{"id":9,"secret":Infinity}', b'{"id":9,"secret":-Infinity}',
                   b'{"id":9,"secret":1e999}', b"Found\n{}", b"{}{}", b"", b"\xff",
                   b" " * (studio._MAX_RESPONSE + 1), b"[" * 2000 + b"]" * 2000]
        for raw in invalid:
            with self.subTest(size=len(raw), prefix=raw[:30]):
                self.responses[USER] = raw
                self.client = studio.StudioSessionClient("us01")
                self.calls.clear()
                self.assert_safe_error(lambda: self.client.request("GET", "/v3/user/show"))
                self.assertEqual(self.commands(), [STATUS, USER])

    def test_failed_subprocess_is_sanitized_and_never_automatically_retried(self):
        failures = [FileNotFoundError(SECRET), OSError(SECRET),
                    subprocess.TimeoutExpired([SECRET], 30, output=SECRET, stderr=SECRET),
                    subprocess.CalledProcessError(1, [SECRET], output=SECRET, stderr=SECRET),
                    subprocess.CompletedProcess([SECRET], 1, stdout=SECRET.encode(), stderr=SECRET.encode())]
        original = copy.deepcopy(self.responses)
        for command in (STATUS, USER, CURRENT, LIST, SHOW):
            for failure in failures:
                with self.subTest(command=command, failure=type(failure)):
                    self.responses = copy.deepcopy(original)
                    self.responses[command] = failure
                    self.client = studio.StudioSessionClient("us01")
                    self.calls.clear()
                    self.assert_safe_error(self.request)
                    self.assert_safe_error(lambda: self.request("/users"))
                    self.assertEqual(self.commands().count(command), 1)
                    self.assertEqual(self.client._failures.get("context") is not None, command == STATUS)


if __name__ == "__main__":
    unittest.main()
