"""Offline mocked tests: these tests never contact a Treasure Data account."""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
_SPEC = importlib.util.spec_from_file_location("pbp_policy_api_under_test", ROOT / "scripts" / "policy_api.py")
api = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(api)


def plan_fixture(columns=True):
    role = {
        "key": "marketer", "name": "mkt_policy", "user_type": "restricted",
        "description": "Reviewed marketing query policy", "use_case": "Read reviewed datasets",
        "reviewed_categories": ["database", "workflow", "authentication", "audience", "column", "llm", "additional"],
        "permissions": {"Databases": [{"operation": "query", "ids": "1,2"}]},
        "manual_steps": [], "requirements": [], "risks": [], "risk_acknowledgements": [],
        "assignments": [{"user_id": "88", "email": "never-attached@example.invalid", "existing_policies": [], "notes": "Review only"}],
    }
    if columns:
        role["column_permissions"] = [{"tags": ["pii"], "masking": "hash", "scope": {"type": "db", "names": ["db_name"]}}]
    return {
        "schema_version": 1, "title": "Policy API test", "created_at": "2026-12-07T00:00:00Z",
        "target": {"region": "us01", "account_id": "123", "environment": "production", "evidence": "Account confirmed by human"},
        "status": "reviewed", "open_questions": [], "roles": [role],
        "resources": [
            {"kind": "database", "id": "1", "name": "db_name", "verified": True, "evidence": "Reviewed inventory"},
            {"kind": "database", "id": "2", "name": "other_db", "verified": True, "evidence": "Reviewed inventory"},
            {"kind": "column_tag", "id": "pii", "name": "pii", "verified": True, "evidence": "Reviewed tag inventory"},
        ],
        "tests": [
            {"role": "marketer", "scenario": "Query reviewed database", "expected": "allow", "actual": "not_run", "evidence": ""},
            {"role": "marketer", "scenario": "Cannot manage workflow", "expected": "deny", "actual": "not_run", "evidence": ""},
        ],
    }


class FakeAPI:
    """Stateful modern-contract fake; unknown endpoints fail the test."""
    def __init__(self, plan, receipt_path):
        self.plan = plan
        self.receipt_path = receipt_path
        self.calls = []
        self.existing = []
        self.created = {}
        self.permissions = {}
        self.columns = {}
        self.account = "123"
        self.admin = True
        self.fail_post = False
        self.fail_patch = False
        self.wrong_post_account = False
        self.return_existing_id = False
        self.mismatch_permissions = False
        self.null_columns = False
        self.users_after_patch = False

    @property
    def writes(self):
        return [call for call in self.calls if call[0] != "GET"]

    def request(self, method, path, body=None):
        self.calls.append((method, path, copy.deepcopy(body)))
        if method == "GET" and path == "/v3/user/show":
            return {"id": 9, "administrator": self.admin, "account_owner": False}
        if method == "GET" and path == "/v3/access_control/users/9":
            return {"id": 9, "account_id": self.account}
        if method == "GET" and path == api.POLICIES:
            return copy.deepcopy(self.existing)
        if method == "POST" and path == api.POLICIES:
            checkpoint = json.loads(self.receipt_path.read_text())
            assert checkpoint["operations"][-1]["status"] == "pending", "POST intent must be durable first"
            assert checkpoint["operations"][-1]["method"] == "POST"
            if self.fail_post:
                raise TimeoutError("secret should not be displayed")
            assert set(body) == {"policy"}
            assert set(body["policy"]) == {"name", "description"}
            policy_id = str(self.existing[0]["id"]) if self.return_existing_id else str(901 + len(self.created))
            result = {"id": int(policy_id), "account_id": "999" if self.wrong_post_account else 123, "name": body["policy"]["name"], "user_count": 0}
            self.created[policy_id] = result
            self.permissions[policy_id] = {}
            self.columns[policy_id] = []
            return copy.deepcopy(result)
        if not path.startswith(api.POLICIES + "/"):
            raise AssertionError("Unexpected endpoint")
        suffix = path[len(api.POLICIES) + 1:].split("/")
        policy_id = suffix[0]
        policy = self.created.get(policy_id) or next((item for item in self.existing if str(item["id"]) == policy_id), None)
        if policy is None:
            raise AssertionError("Unknown policy ID")
        if len(suffix) == 1 and method == "GET":
            return copy.deepcopy(policy)
        endpoint = suffix[1]
        if method == "GET" and endpoint == "users":
            return [{"id": 88, "email": "private@example.invalid"}] if self.users_after_patch and self.writes and self.writes[-1][0] == "PATCH" else []
        if method == "GET" and endpoint == "permissions":
            if self.mismatch_permissions and policy_id in self.permissions and self.permissions[policy_id]:
                return {"Databases": [{"operation": "query", "ids": "999"}]}
            return copy.deepcopy(self.permissions.get(policy_id, {}))
        if method == "GET" and endpoint == "column_permissions":
            return {"column_permissions": None if self.null_columns else copy.deepcopy(self.columns.get(policy_id, []))}
        if method == "PATCH" and endpoint in ("permissions", "column_permissions"):
            checkpoint = json.loads(self.receipt_path.read_text())
            assert checkpoint["policies"][-1]["id"] == policy_id, "Created ID must be persisted before PATCH"
            assert checkpoint["operations"][-1]["status"] == "pending", "PATCH intent must be durable first"
            assert self.calls[-2][:2] == ("GET", api.POLICIES + "/" + policy_id + "/users"), "Unassigned check must precede each PATCH"
            if self.fail_patch:
                raise api.PolicyError("Mocked permission write failure.")
            if endpoint == "permissions":
                assert "permissions" not in body, "Modern permissions PATCH is a direct map"
                self.permissions[policy_id] = copy.deepcopy(body)
            else:
                assert set(body) == {"column_permissions"}
                self.columns[policy_id] = copy.deepcopy(body["column_permissions"])
            return {}
        raise AssertionError("Unexpected operation")


class PolicyAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.plan = plan_fixture()
        self.path = self.directory / "plan.json"
        self.receipt = self.directory / "receipt.json"
        self.write_plan()
        # A real non-secret sentinel lets us prove it never enters output/receipts.
        self.env = mock.patch.dict(os.environ, {"TD_API_KEY": "DO_NOT_DISCLOSE_SENTINEL"})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Defense in depth: any accidental unmocked transport fails offline.
        self.network = mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=AssertionError("Network forbidden in tests"))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.fake = FakeAPI(self.plan, self.receipt)

    def write_plan(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")

    def arguments(self, command="apply", **overrides):
        if command != "apply":
            return [command, "--plan", str(self.path), "--auth", "api-key"]
        values = {"approved-sha256": api.plan_digest(self.plan), "confirm-account": self.plan["target"]["account_id"], "receipt": str(self.receipt)}
        values.update(overrides)
        result = ["apply", "--plan", str(self.path), "--auth", "api-key", "--confirm-create-unassigned"]
        for name, value in values.items():
            result.extend(["--" + name, value])
        return result

    def invoke(self, args=None, human=True):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), mock.patch.object(api.APIClient, "request", side_effect=self.fake.request), mock.patch.object(api, "confirm_human", return_value=None) if human else contextlib.nullcontext():
            code = api.main(args or self.arguments())
        text = stdout.getvalue() + stderr.getvalue()
        self.assertNotIn("DO_NOT_DISCLOSE_SENTINEL", text)
        self.assertNotIn("private@example.invalid", text)
        return code, stdout.getvalue(), stderr.getvalue()

    def read_receipt(self):
        text = self.receipt.read_text()
        self.assertNotIn("DO_NOT_DISCLOSE_SENTINEL", text)
        self.assertNotIn("private@example.invalid", text)
        self.assertNotIn("never-attached@example.invalid", text)
        self.assertEqual(stat.S_IMODE(self.receipt.stat().st_mode), 0o600)
        return json.loads(text)

    def test_preview_strictly_offline_without_key_and_exact_bodies(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(api, "APIClient", side_effect=AssertionError("Must stay offline")):
            code, out, _ = self.invoke(self.arguments("preview"))
        self.assertEqual(code, 0)
        output = json.loads(out)
        self.assertEqual(output["plan_sha256"], api.plan_digest(self.plan))
        self.assertIn("NEVER attached", output["warning"])
        self.assertEqual(output["assignments_ignored"], 1)
        self.assertEqual(output["requests"][0]["body"], {"policy": {"name": "mkt_policy", "description": self.plan["roles"][0]["description"]}})
        self.assertEqual(output["requests"][1]["body"], self.plan["roles"][0]["permissions"])
        self.assertEqual(output["requests"][2]["body"], {"column_permissions": self.plan["roles"][0]["column_permissions"]})
        self.assertIn("<NEW_POLICY_ID_FOR_marketer>", output["requests"][1]["path"])
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(self.receipt.exists())

    def test_preview_draft_and_omitted_columns(self):
        self.plan["status"] = "draft"
        del self.plan["roles"][0]["column_permissions"]
        self.write_plan()
        code, out, _ = self.invoke(self.arguments("preview"))
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["requests"]), 2)
        self.assertFalse(self.fake.calls)

    def test_approval_mismatch_zero_network(self):
        code, _, _ = self.invoke(self.arguments(**{"approved-sha256": "0" * 64}))
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(self.receipt.exists())

    def test_confirm_account_mismatch_zero_network(self):
        code, _, _ = self.invoke(self.arguments(**{"confirm-account": "999"}))
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])

    def test_cli_key_value_is_refused_without_echoing_it(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            api.main(["preview", "--plan", str(self.path), "--api-key", "DO_NOT_DISCLOSE_SENTINEL"])
        self.assertEqual(caught.exception.code, 2)
        self.assertNotIn("DO_NOT_DISCLOSE_SENTINEL", err.getvalue())
        self.assertIn("TD_API_KEY runtime environment", err.getvalue())
        self.assertEqual(self.fake.calls, [])

    def test_missing_unassigned_confirmation_flag_is_refused(self):
        args = self.arguments()
        args.remove("--confirm-create-unassigned")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            api.main(args)
        self.assertEqual(self.fake.calls, [])

    def test_ready_validation_before_network(self):
        self.plan["status"] = "draft"
        self.write_plan()
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(self.receipt.exists())

    def test_flags_do_not_replace_interactive_human_confirmation(self):
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            code, _, err = self.invoke(human=False)
        self.assertEqual(code, 1)
        self.assertIn("human confirmation", err)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(self.receipt.exists())

    def write_approval(self, **overrides):
        record = {
            "plan_sha256": api.plan_digest(self.plan), "account_id": self.plan["target"]["account_id"],
            "scope": "create_unassigned", "approved_at": "2026-12-07T10:30:00+09:00",
            "confirmation": "CREATE UNASSIGNED " + self.plan["target"]["account_id"],
        }
        record.update(overrides)
        path = self.directory / "approval.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return path, record

    def test_desktop_approval_record_no_stdin_and_receipt_audit(self):
        path, record = self.write_approval()
        with mock.patch.object(api.sys, "stdin", mock.Mock(isatty=mock.Mock(side_effect=AssertionError("No terminal needed")), readline=mock.Mock(side_effect=AssertionError("Must not read piped stdin")))), mock.patch.object(api, "confirm_human", side_effect=AssertionError("No terminal prompt")):
            code, _, _ = self.invoke(self.arguments(**{"approval-record": str(path)}), human=False)
        self.assertEqual(code, 0)
        approval = self.read_receipt()["approval"]
        self.assertEqual(approval["method"], "local_chat_approval_record")
        self.assertEqual(approval["approved_at"], record["approved_at"])
        self.assertEqual(approval["record_sha256"], api.plan_digest(record))
        self.assertIn("not proof", approval["notice"])

    def test_invalid_desktop_approval_records_zero_network(self):
        invalid = [
            {"plan_sha256": "0" * 64}, {"account_id": "999"}, {"scope": "assign_users"},
            {"confirmation": "CREATE UNASSIGNED 999"}, {"approved_at": "2026-12-07T10:30:00"},
            {"approved_at": "not-a-date"}, {"approved_at": "2026-02-30T10:30:00Z"},
            {"approved_at": "2026-12-07T10:30:00+99:00"}, {"approved_at": "2026-12-07T10:30:00+00:99"},
            {"unexpected": "field"},
        ]
        for changes in invalid:
            with self.subTest(changes=changes):
                path, _ = self.write_approval(**changes)
                code, _, _ = self.invoke(self.arguments(**{"approval-record": str(path)}), human=False)
                self.assertEqual(code, 1)
                self.assertEqual(self.fake.calls, [])
                self.assertFalse(self.receipt.exists())

    def test_missing_approval_record_is_never_fabricated(self):
        path = self.directory / "absent-approval.json"
        with mock.patch.object(api, "confirm_human", side_effect=AssertionError("Must not fall back to stdin")):
            code, _, err = self.invoke(self.arguments(**{"approval-record": str(path)}), human=False)
        self.assertEqual(code, 1)
        self.assertIn("will not create", err)
        self.assertFalse(path.exists())
        self.assertFalse(self.receipt.exists())
        self.assertEqual(self.fake.calls, [])

    def test_duplicate_or_missing_approval_fields_are_rejected(self):
        path, record = self.write_approval()
        del record["confirmation"]
        for raw in (json.dumps(record), '{"account_id":"123","account_id":"123"}'):
            path.write_text(raw)
            code, _, _ = self.invoke(self.arguments(**{"approval-record": str(path)}), human=False)
            self.assertEqual(code, 1)
            self.assertEqual(self.fake.calls, [])

    def test_terminal_prompt_uses_actual_environment(self):
        self.plan["target"]["environment"] = "sandbox"
        err = io.StringIO()
        with mock.patch.object(api.sys, "stdin", io.StringIO("CREATE UNASSIGNED 123\n")), mock.patch.object(api.sys.stdin, "isatty", return_value=True), contextlib.redirect_stderr(err):
            api.confirm_human(self.plan, api.plan_digest(self.plan))
        self.assertIn("sandbox account", err.getvalue())
        self.assertNotIn("production account", err.getvalue())

    def test_human_must_type_exact_phrase(self):
        with mock.patch.object(api.sys, "stdin", io.StringIO("wrong\n")), contextlib.redirect_stderr(io.StringIO()):
            with mock.patch.object(api.sys.stdin, "isatty", return_value=True), self.assertRaises(api.PolicyError):
                api.confirm_human(self.plan, api.plan_digest(self.plan))
        self.assertEqual(self.fake.calls, [])

    def test_wrong_verified_account_zero_writes(self):
        self.fake.account = "999"
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.writes, [])
        self.assertEqual(self.read_receipt()["policies"], [])

    def test_duplicate_existing_name_zero_writes(self):
        self.fake.existing = [{"id": 7, "account_id": 123, "name": "mkt_policy", "user_count": 10}]
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.writes, [])
        self.assertEqual(self.read_receipt()["operations"], [])

    def add_second_role(self, name="analyst_policy"):
        role = copy.deepcopy(self.plan["roles"][0])
        role.update(key="analyst", name=name)
        self.plan["roles"].append(role)
        self.plan["tests"].extend(dict(test, role="analyst") for test in list(self.plan["tests"]))
        self.write_plan()

    def test_collision_for_later_role_stops_entire_batch_before_writes(self):
        self.add_second_role()
        self.fake.existing = [{"id": 7, "account_id": 123, "name": "analyst_policy"}]
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.writes, [])

    def test_case_insensitive_plan_names_stopped_before_network(self):
        self.add_second_role("MKT_POLICY")
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])

    def test_multiple_roles_each_verified_unassigned(self):
        self.add_second_role()
        code, _, _ = self.invoke()
        self.assertEqual(code, 0)
        receipt = self.read_receipt()
        self.assertEqual([record["id"] for record in receipt["policies"]], ["901", "902"])
        self.assertTrue(all(record["status"] == "verified_unassigned" for record in receipt["policies"]))
        self.assertEqual(len(self.fake.writes), 6)
        self.assertEqual(self.fake.calls[-1][:2], ("GET", api.POLICIES + "/902/users"))
        self.assertEqual(self.fake.calls[-5][:2], ("GET", api.POLICIES + "/901/users"))

    def test_case_insensitive_collision_is_conservatively_refused(self):
        self.fake.existing = [{"id": 7, "account_id": 123, "name": "MKT_POLICY"}]
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.writes, [])

    def test_no_administrator_privilege_zero_writes(self):
        self.fake.admin = False
        code, _, err = self.invoke()
        self.assertEqual(code, 1)
        self.assertIn("Work Settings", err)
        self.assertEqual(self.fake.writes, [])
        self.assertEqual(len(self.fake.calls), 1)

    def test_preflight_is_read_only_and_reports_recorded_resource_evidence(self):
        self.fake.existing = [{"id": 7, "account_id": 123, "name": "unrelated"}]
        code, out, _ = self.invoke(self.arguments("preflight"))
        self.assertEqual(code, 0)
        output = json.loads(out)
        self.assertEqual(output["schema_probes"]["permissions"], "verified")
        self.assertEqual(output["schema_probes"]["column_permissions"], "verified")
        self.assertIn("not live-resolved", output["resource_verification"])
        self.assertEqual(self.fake.writes, [])
        self.assertFalse(self.receipt.exists())

    def test_happy_path_post_patch_get_verification_never_assigns(self):
        code, out, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["users_attached"], 0)
        self.assertEqual([call[0] for call in self.fake.writes], ["POST", "PATCH", "PATCH"])
        self.assertEqual(self.fake.writes[1][2], self.plan["roles"][0]["permissions"])
        self.assertEqual(self.fake.writes[2][2], {"column_permissions": self.plan["roles"][0]["column_permissions"]})
        self.assertTrue(all(not call[1].endswith("/users") for call in self.fake.writes))
        self.assertTrue(all(call[0] in ("GET", "POST", "PATCH") for call in self.fake.calls))
        receipt = self.read_receipt()
        self.assertEqual(receipt["status"], "complete_unassigned")
        self.assertEqual(receipt["policies"][0]["status"], "verified_unassigned")
        self.assertEqual(receipt["policies"][0]["id"], "901")
        self.assertTrue(all(entry["status"] == "completed" for entry in receipt["operations"]))
        self.assertFalse(receipt["automatic_resume"])

    def test_omitted_columns_never_patch_columns(self):
        del self.plan["roles"][0]["column_permissions"]
        self.write_plan()
        code, _, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.fake.writes), 2)
        self.assertFalse(any("column_permissions" in call[1] for call in self.fake.calls))

    def test_explicit_empty_columns_patch_empty_wrapper(self):
        self.plan["roles"][0]["column_permissions"] = []
        self.write_plan()
        code, _, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(self.fake.writes[-1][2], {"column_permissions": []})

    def test_partial_failure_receipt_durable_created_id_and_pending_patch(self):
        self.fake.fail_patch = True
        code, _, err = self.invoke()
        self.assertEqual(code, 1)
        self.assertIn(str(self.receipt), err)
        receipt = self.read_receipt()
        self.assertEqual(receipt["status"], "stopped_requires_manual_review")
        self.assertEqual(receipt["policies"][0]["id"], "901")
        self.assertEqual(receipt["operations"][-1]["status"], "pending")
        self.assertEqual(receipt["operations"][-1]["method"], "PATCH")
        self.assertEqual([call[0] for call in self.fake.writes], ["POST", "PATCH"])
        self.assertFalse(any(call[0] == "DELETE" for call in self.fake.calls))

    def test_ambiguous_post_timeout_intent_persisted_no_retry(self):
        self.fake.fail_post = True
        code, _, err = self.invoke()
        self.assertEqual(code, 1)
        self.assertNotIn("secret should not be displayed", err)
        self.assertIn(str(self.receipt), err)
        self.assertEqual(len(self.fake.writes), 1)
        receipt = self.read_receipt()
        self.assertEqual(receipt["policies"], [])
        self.assertEqual(receipt["operations"][0]["method"], "POST")
        self.assertEqual(receipt["operations"][0]["status"], "pending")
        calls = len(self.fake.calls)
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual(len(self.fake.calls), calls)

    def test_post_account_mismatch_id_persisted_no_patch(self):
        self.fake.wrong_post_account = True
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.fake.writes), 1)
        self.assertEqual(self.read_receipt()["policies"][0]["id"], "901")

    def test_post_existing_id_never_patched(self):
        self.fake.existing = [{"id": 7, "account_id": 123, "name": "existing"}]
        self.fake.return_existing_id = True
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual([call[0] for call in self.fake.writes], ["POST"])
        self.assertEqual(self.read_receipt()["policies"][0]["id"], "7")

    def test_permissions_mismatch_stops_before_column_write(self):
        self.fake.mismatch_permissions = True
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.fake.writes), 2)
        self.assertEqual(self.read_receipt()["status"], "stopped_requires_manual_review")

    def test_nullable_column_response_is_conservatively_refused(self):
        self.fake.null_columns = True
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.read_receipt()["status"], "stopped_requires_manual_review")

    def test_assignment_after_patch_stops_without_further_writes(self):
        self.fake.users_after_patch = True
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.fake.writes), 2)
        self.assertEqual(self.read_receipt()["status"], "stopped_requires_manual_review")

    def test_existing_receipt_stops_before_network(self):
        self.receipt.write_text("previous receipt")
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.receipt.read_text(), "previous receipt")

    def test_broken_symlink_receipt_stops_before_network(self):
        self.receipt.symlink_to(self.directory / "nonexistent")
        code, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])

    def test_nonexistent_receipt_parent_stops_before_network(self):
        code, _, _ = self.invoke(self.arguments(receipt=str(self.directory / "missing" / "receipt.json")))
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])

    def test_normalization_order_and_omitted_empty_categories(self):
        left = {"Databases": [{"operation": "query", "ids": "1"}, {"operation": "query", "ids": "2"}], "Workflow": []}
        right = {"Databases": list(reversed(left["Databases"]))}
        self.assertEqual(api.normalized_permissions(left), api.normalized_permissions(right))
        self.assertFalse(api.canonical_equal(True, 1))
        self.assertFalse(api.canonical_equal(None, []))


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"TD_API_KEY": "SECRET_TRANSPORT_SENTINEL"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_fixed_hosts_only_and_arbitrary_paths_refused(self):
        for region, host in api.HOSTS.items():
            self.assertEqual(api.APIClient(region)._base, "https://" + host)
        self.assertEqual(api.APIClient("ap01")._base, api.APIClient("co.jp")._base)
        self.assertEqual(len(set(api.HOSTS.values())), 4)
        with mock.patch.object(urllib.request, "build_opener") as build:
            for invalid in ("https://attacker.invalid", "ap03"):
                with self.assertRaises(api.PolicyError):
                    api.APIClient(invalid)
            build.assert_not_called()
        client = api.APIClient("us01")
        with mock.patch.object(client._opener, "open") as opened:
            for method, path in [("GET", "https://attacker.invalid/"), ("GET", "/v3/access_control/policies/1/../../users"), ("POST", api.POLICIES + "/1/users"), ("DELETE", api.POLICIES + "/1"), ("PATCH", api.POLICIES + "/1")]:
                with self.assertRaises(api.PolicyError):
                    client.request(method, path, {})
            opened.assert_not_called()

    def test_redirect_handler_refuses_same_and_other_host(self):
        handler = api.NoRedirect()
        original = urllib.request.Request("https://api.treasuredata.com/v3/user/show", headers={"Authorization": "TD1 sentinel"})
        for target in ("https://api.treasuredata.com/new", "https://attacker.invalid/"):
            with self.assertRaises(api.PolicyError):
                handler.redirect_request(original, None, 302, "redirect", {}, target)
        client = api.APIClient("us01")
        self.assertTrue(any(isinstance(item, api.NoRedirect) for item in client._opener.handlers))

    def test_redirect_response_is_refused_without_body_or_retry(self):
        client = api.APIClient("us01")
        body = mock.Mock()
        error = urllib.error.HTTPError("https://api.treasuredata.com/v3/user/show", 302, "SECRET_TRANSPORT_SENTINEL", {}, body)
        with mock.patch.object(client._opener, "open", side_effect=error) as opened:
            with self.assertRaises(api.PolicyError) as caught:
                client.request("GET", "/v3/user/show")
        self.assertIn("redirect", str(caught.exception))
        self.assertNotIn("SECRET_TRANSPORT_SENTINEL", str(caught.exception))
        self.assertEqual(opened.call_count, 1)
        body.read.assert_not_called()

    def test_timeout_never_retries_post_or_patch(self):
        for method, path, body in [("POST", api.POLICIES, {"policy": {"name": "new", "description": "test"}}), ("PATCH", api.POLICIES + "/1/permissions", {})]:
            client = api.APIClient("us01")
            with mock.patch.object(client._opener, "open", side_effect=TimeoutError("SECRET_TRANSPORT_SENTINEL")) as opened:
                with self.assertRaises(api.PolicyError) as caught:
                    client.request(method, path, body)
            self.assertEqual(opened.call_count, 1)
            self.assertNotIn("SECRET_TRANSPORT_SENTINEL", str(caught.exception))

    def test_auth_errors_prompt_work_settings_without_body_or_key(self):
        for code in (401, 403, 500):
            client = api.APIClient("us01")
            body = mock.Mock()
            error = urllib.error.HTTPError("https://api.treasuredata.com/v3/user/show", code, "SECRET_TRANSPORT_SENTINEL", {}, body)
            with mock.patch.object(client._opener, "open", side_effect=error), self.assertRaises(api.PolicyError) as caught:
                client.request("GET", "/v3/user/show")
            message = str(caught.exception)
            if code in (401, 403):
                self.assertIn("Work Settings", message)
            self.assertNotIn("SECRET_TRANSPORT_SENTINEL", message)
            body.read.assert_not_called()

    def test_missing_key_does_not_construct_transport(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(urllib.request, "build_opener") as build:
            with self.assertRaises(api.PolicyError):
                api.APIClient("us01")
            build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
