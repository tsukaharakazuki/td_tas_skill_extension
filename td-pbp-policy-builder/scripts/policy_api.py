#!/usr/bin/env python3
"""Preview, inspect, or create NEW, UNASSIGNED Treasure Data PBP policies.

Only the standard library is used.  There is deliberately no assignment,
update-existing, rollback, retry-write, or resume command.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from datetime import datetime, timezone
import urllib.error
import urllib.request

# Required for execution with `python3 -I /absolute/path/policy_api.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent))
# The lazy Studio adapter imports these types; keep one PolicyError class in CLI mode.
if __name__ == '__main__':
    sys.modules.setdefault('policy_api', sys.modules[__name__])
from pbp_model import load_plan, plan_digest, validate_plan


HOSTS = {
    "us01": "api.treasuredata.com",
    "ap01": "api.treasuredata.co.jp",  # canonical Japan region
    "co.jp": "api.treasuredata.co.jp",  # official Japan alias; never an arbitrary host
    "eu01": "api.eu01.treasuredata.com",
    "ap02": "api.ap02.treasuredata.com",
}
POLICIES = "/v3/access_control/policies"
_ALLOWED_PATH = re.compile(
    r"/v3/(?:user/show|access_control/users/[0-9]+|"
    r"access_control/policies(?:/[0-9]+(?:/(?:permissions|column_permissions|users))?)?)\Z"
)
_MAX_RESPONSE = 8 * 1024 * 1024


class PolicyError(Exception):
    """A fixed, credential-free message suitable for display."""


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def numeric_id(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise PolicyError("The API returned an invalid identifier; stopped safely.")
    result = str(value)
    if not re.fullmatch(r"[0-9]+", result):
        raise PolicyError("The API returned an invalid identifier; stopped safely.")
    return result


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward a credential, even to another path on the same host.
        raise PolicyError("API redirects are refused; no redirect was followed.")


def create_client(region, auth_mode="studio"):
    """Use the existing Studio session by default; never fall back to a real key."""
    if auth_mode == "studio":
        from studio_session import StudioSessionClient
        return StudioSessionClient(region)
    if auth_mode == "api-key":
        return APIClient(region)
    raise PolicyError("Unsupported authentication mode; no credential discovery was attempted.")


class APIClient:
    """Explicit opt-in REST transport for non-Studio environments only."""
    supports_writes = True
    supports_columns = True

    def __init__(self, region):
        if region not in HOSTS:
            raise PolicyError("Unsupported region; stopped before network access.")
        key = os.environ.get("TD_API_KEY", "")
        if not key or any(char.isspace() for char in key):
            raise PolicyError("Configure TD_API_KEY in a secure runtime environment with approved administrator credentials; never paste keys in chat or CLI. Work connector re-authentication in Work Settings may not populate this process environment.")
        self._key = key
        self._base = "https://" + HOSTS[region]
        self._opener = urllib.request.build_opener(NoRedirect())

    def request(self, method, path, body=None):
        if not _ALLOWED_PATH.fullmatch(path):
            raise PolicyError("Non-allowlisted API path refused.")
        allowed_write = (
            method == "POST" and path == POLICIES
        ) or (
            method == "PATCH"
            and re.fullmatch(POLICIES + r"/[0-9]+/(?:permissions|column_permissions)", path)
        )
        if method != "GET" and not allowed_write:
            raise PolicyError("Non-allowlisted API operation refused.")
        if method == "GET" and body is not None:
            raise PolicyError("GET request bodies are refused.")
        data = None if body is None else json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        request = urllib.request.Request(
            self._base + path,
            data=data,
            method=method,
            headers={"Authorization": "TD1 " + self._key, "Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            # There are intentionally no retries, including for POST timeouts.
            with self._opener.open(request, timeout=30) as response:
                status = response.getcode()
                if 300 <= status < 400:
                    raise PolicyError("API redirects are refused; no redirect was followed.")
                if not 200 <= status < 300:
                    raise PolicyError("The API returned an unsuccessful response; stopped safely.")
                raw = response.read(_MAX_RESPONSE + 1)
                if len(raw) > _MAX_RESPONSE:
                    raise PolicyError("The API response exceeded the safe size limit.")
                if not raw and method != "GET":
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as error:
            # Never read or print error bodies, headers, URLs, or the exception.
            if error.code in (401, 403):
                raise PolicyError("API authorization failed. Verify secure runtime TD_API_KEY and administrator privileges by approved means; never paste keys in chat. For a Work connector, re-authenticate in Work Settings; this may not populate the process environment.") from None
            if 300 <= error.code < 400:
                raise PolicyError("API redirects are refused; no redirect was followed.") from None
            raise PolicyError("The API returned an unsuccessful response; stopped safely.") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise PolicyError("The API request failed or timed out; it was not retried. A write may have succeeded.") from None
        except (ValueError, UnicodeError):
            raise PolicyError("The API returned invalid JSON; stopped safely.") from None


def canonical(value):
    """Order-insensitive lists, but no coercion of strings, nulls, or objects."""
    if isinstance(value, dict):
        return {key: canonical(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        items = [canonical(item) for item in value]
        return sorted(items, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, allow_nan=False))
    return value


def canonical_equal(left, right):
    # Serialized comparison keeps JSON true distinct from 1, and null exact.
    return json.dumps(canonical(left), sort_keys=True, ensure_ascii=False, allow_nan=False) == json.dumps(canonical(right), sort_keys=True, ensure_ascii=False, allow_nan=False)


def permissions_object(value):
    if not isinstance(value, dict) or any(
        not isinstance(key, str) or not isinstance(entries, list)
        or any(not isinstance(entry, dict) for entry in entries)
        for key, entries in value.items()
    ):
        raise PolicyError("Unexpected permissions response schema; stopped safely.")
    return value


def normalized_permissions(value):
    # The API may omit empty categories. Non-empty categories remain exact.
    return canonical({key: entries for key, entries in permissions_object(value).items() if entries})


def column_list(value):
    if isinstance(value, dict) and set(value) == {"column_permissions"}:
        value = value["column_permissions"]
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise PolicyError("Unexpected column permissions response schema; stopped safely.")
    return value


def verify_metadata(value, role, account, policy_id=None):
    if not isinstance(value, dict):
        raise PolicyError("Unexpected policy metadata schema; stopped safely.")
    found_id = numeric_id(value.get("id"))
    if (policy_id is not None and found_id != policy_id) or numeric_id(value.get("account_id")) != account or value.get("name") != role["name"]:
        raise PolicyError("Policy identity did not match the approved target; stopped safely.")
    if "user_count" in value and (type(value["user_count"]) is not int or value["user_count"] != 0):
        raise PolicyError("The new policy is not confirmed unassigned; stopped safely.")
    return found_id


def ensure_unassigned(client, policy_id):
    users = client.request("GET", POLICIES + "/" + policy_id + "/users")
    if not isinstance(users, list) or users:
        raise PolicyError("The new policy is not confirmed unassigned; stopped safely. No users will be changed.")


def inspect_account(client, plan):
    """Read-only identity, account, collision, and available schema checks."""
    account = plan["target"]["account_id"]
    actor = client.request("GET", "/v3/user/show")
    if not isinstance(actor, dict) or not (actor.get("administrator") is True or actor.get("account_owner") is True):
        raise PolicyError("Administrator or account-owner access is required. Verify secure runtime credentials by approved means; for a Work connector, check Work Settings.")
    actor_id = numeric_id(actor.get("id"))
    access_user = client.request("GET", "/v3/access_control/users/" + actor_id)
    if not isinstance(access_user, dict) or numeric_id(access_user.get("account_id")) != account:
        raise PolicyError("Verified account does not match the approved target account; no policies were written.")
    policies = client.request("GET", POLICIES)
    if not isinstance(policies, list):
        raise PolicyError("Unexpected policy inventory schema; stopped safely.")
    names = []
    for policy in policies:
        if not isinstance(policy, dict) or not isinstance(policy.get("name"), str):
            raise PolicyError("Unexpected policy inventory schema; stopped safely.")
        numeric_id(policy.get("id"))
        if numeric_id(policy.get("account_id")) != account:
            raise PolicyError("Policy inventory account mismatch; stopped safely.")
        names.append(policy["name"])
    if {name.casefold() for name in names}.intersection(role["name"].casefold() for role in plan["roles"]):
        raise PolicyError("A requested policy name already exists; no policies were written. Choose NEW names and review a new digest.")
    # Probe only documented endpoints, and only when an existing policy provides
    # a genuine ID. An empty account does not justify inventing an identifier.
    probes = {"inventory": "verified", "permissions": "not_probed_no_existing_policy"}
    if policies:
        sample = numeric_id(policies[0]["id"])
        metadata = client.request("GET", POLICIES + "/" + sample)
        if not isinstance(metadata, dict) or numeric_id(metadata.get("id")) != sample or numeric_id(metadata.get("account_id")) != account or metadata.get("name") != policies[0]["name"]:
            raise PolicyError("Policy schema probe identity mismatch; stopped safely.")
        permissions_object(client.request("GET", POLICIES + "/" + sample + "/permissions"))
        probes["permissions"] = "verified"
        if any("column_permissions" in role for role in plan["roles"]):
            if getattr(client, "supports_columns", True):
                column_list(client.request("GET", POLICIES + "/" + sample + "/column_permissions"))
                probes["column_permissions"] = "verified"
            else:
                probes["column_permissions"] = "unavailable_from_structured_session_cli"
    elif any("column_permissions" in role for role in plan["roles"]):
        probes["column_permissions"] = "not_probed_no_existing_policy"
    return {
        "account_id": account, "existing_policy_names": sorted(names), "schema_probes": probes,
        "resource_verification": "Recorded plan.resources evidence validated locally; resources are not live-resolved by this command.",
        "existing_policy_ids": [numeric_id(policy["id"]) for policy in policies],
    }


def check_receipt_path(path):
    path = Path(path).absolute()
    if os.path.lexists(path):
        raise PolicyError("Receipt path already exists. Automatic rerun or resume is refused; inspect the existing receipt manually.")
    if not path.parent.is_dir():
        raise PolicyError("Receipt parent directory must already exist.")
    return path


class Receipt:
    """Exclusive creation; atomic, fsynced checkpoints before each remote write."""
    def __init__(self, path, plan, digest, approval):
        self.path = check_receipt_path(path)
        self.data = {
            "schema_version": 1, "plan_sha256": digest, "created_at": now(),
            "target": {key: plan["target"][key] for key in ("region", "account_id", "environment")}, "status": "preflight",
            "assignment_mode": "never_assign_users", "automatic_resume": False, "approval": approval,
            "existing_policy_names": [], "policies": [], "operations": [],
        }
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise PolicyError("Receipt path already exists. Automatic rerun or resume is refused.") from None
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(self.data, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        self._sync_parent()

    def _sync_parent(self):
        fd = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def checkpoint(self):
        self.data["updated_at"] = now()
        fd, temporary = tempfile.mkstemp(prefix="." + self.path.name + ".", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                os.fchmod(handle.fileno(), 0o600)
                json.dump(self.data, handle, ensure_ascii=False, sort_keys=True, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
            self._sync_parent()
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def intent(self, method, path, role_key):
        entry = {"method": method, "path": path, "role_key": role_key, "status": "pending", "started_at": now()}
        self.data["operations"].append(entry)
        self.data["status"] = "in_progress"
        self.checkpoint()
        return entry

    def complete(self, entry):
        entry["status"] = "completed"
        entry["completed_at"] = now()
        self.checkpoint()


def preview(plan):
    requests = []
    for role in plan["roles"]:
        placeholder = "<NEW_POLICY_ID_FOR_" + role["key"] + ">"
        requests.append({"method": "POST", "path": POLICIES, "body": {"policy": {"name": role["name"], "description": role["description"]}}})
        requests.append({"method": "PATCH", "path": POLICIES + "/" + placeholder + "/permissions", "body": role["permissions"]})
        if "column_permissions" in role:
            requests.append({"method": "PATCH", "path": POLICIES + "/" + placeholder + "/column_permissions", "body": {"column_permissions": role["column_permissions"]}})
    return {
        "mode": "offline_preview", "plan_sha256": plan_digest(plan),
        "api_base": "https://" + HOSTS[plan["target"]["region"]], "target": plan["target"],
        "warning": "NEW UNASSIGNED policies only. Users are NEVER attached, even when assignments are present. Flags do not replace explicit human confirmation.",
        "assignments_ignored": sum(len(role.get("assignments", [])) for role in plan["roles"]),
        "requests": requests,
    }


def approval_record(path, plan, digest):
    """Validate a desktop chat-approval audit record, NOT a security signature.

    The caller/skill must create this file ONLY AFTER actual explicit chat
    approval of this digest/account/scope. This tool never creates an approval
    record and cannot authenticate who wrote a local file.
    """
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate approval field")
            result[key] = value
        return result

    try:
        with Path(path).open("rb") as handle:
            raw = handle.read(16_385)
        if len(raw) > 16_384:
            raise ValueError("Oversized approval record")
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        fields = {"plan_sha256", "account_id", "scope", "approved_at", "confirmation"}
        if not isinstance(record, dict) or set(record) != fields or any(not isinstance(value, str) for value in record.values()):
            raise ValueError("Unexpected approval fields")
        account = plan["target"]["account_id"]
        if record["plan_sha256"] != digest or record["account_id"] != account or record["scope"] != "create_unassigned" or record["confirmation"] != "CREATE UNASSIGNED " + account:
            raise ValueError("Approval does not match")
        stamp = record["approved_at"]
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", stamp):
            raise ValueError("Timezone-aware ISO timestamp required")
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError("Timezone required")
    except (OSError, ValueError, UnicodeError, TypeError):
        raise PolicyError("Approval record is missing, invalid, or does not exactly match the approved plan/account/scope. Obtain real chat approval first; this tool will not create or repair approval records. No network requests were made.") from None
    encoded = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {
        "method": "local_chat_approval_record", "record_sha256": hashlib.sha256(encoded).hexdigest(),
        "approved_at": stamp,
        "notice": "Local audit record only, not proof of human authenticity or a security signature; must follow actual explicit chat approval.",
    }


def confirm_human(plan, digest):
    if not sys.stdin.isatty():
        raise PolicyError("Apply requires explicit human confirmation: use an interactive terminal, or --approval-record with a local audit record created only after real chat approval. Command flags alone do not replace approval.")
    account = plan["target"]["account_id"]
    print("Create NEW UNASSIGNED policies in " + plan["target"]["environment"] + " account " + account + ". No users will be attached.", file=sys.stderr)
    print("Reviewed plan SHA-256: " + digest, file=sys.stderr)
    phrase = "CREATE UNASSIGNED " + account
    print("Type '" + phrase + "' to confirm: ", end="", file=sys.stderr, flush=True)
    if sys.stdin.readline().rstrip("\r\n") != phrase:
        raise PolicyError("Human confirmation did not match; no network requests were made.")


def verify_configuration(client, role, policy_id):
    path = POLICIES + "/" + policy_id
    if not canonical_equal(normalized_permissions(client.request("GET", path + "/permissions")), normalized_permissions(role["permissions"])):
        raise PolicyError("Ordinary permissions verification failed; stopped without assigning users.")
    if "column_permissions" in role:
        actual = column_list(client.request("GET", path + "/column_permissions"))
        if not canonical_equal(actual, role["column_permissions"]):
            raise PolicyError("Column permissions verification failed; stopped without assigning users.")


def apply(plan, digest, receipt_path, approval, auth_mode="studio"):
    client = create_client(plan["target"]["region"], auth_mode)
    if not getattr(client, "supports_writes", False):
        raise PolicyError("The current Studio structured CLI has no policy-create operation. Use an available authorized native PBP tool after approval, or keep the reviewed design; no API key setup or raw API enablement is requested.")
    receipt = Receipt(receipt_path, plan, digest, approval)
    try:
        inventory = inspect_account(client, plan)
        receipt.data["existing_policy_names"] = inventory["existing_policy_names"]
        receipt.data["schema_probes"] = inventory["schema_probes"]
        receipt.data["resource_verification"] = inventory["resource_verification"]
        receipt.data["status"] = "preflight_verified"
        receipt.checkpoint()
        account = plan["target"]["account_id"]
        for role in plan["roles"]:
            operation = receipt.intent("POST", POLICIES, role["key"])
            result = client.request("POST", POLICIES, {"policy": {"name": role["name"], "description": role["description"]}})
            # Persist the ID BEFORE identity validation, GETs, or any PATCH.
            if not isinstance(result, dict):
                raise PolicyError("Unexpected policy creation response schema; inspect the pending receipt manually.")
            policy_id = numeric_id(result.get("id"))
            record = {"role_key": role["key"], "name": role["name"], "id": policy_id, "status": "created_unverified"}
            receipt.data["policies"].append(record)
            operation["policy_id"] = policy_id
            receipt.complete(operation)
            verify_metadata(result, role, account, policy_id)
            if policy_id in inventory["existing_policy_ids"] or any(item["id"] == policy_id for item in receipt.data["policies"][:-1]):
                raise PolicyError("Creation returned an existing policy identifier; no PATCH will be attempted.")
            base = POLICIES + "/" + policy_id
            verify_metadata(client.request("GET", base), role, account, policy_id)
            ensure_unassigned(client, policy_id)
            operation = receipt.intent("PATCH", base + "/permissions", role["key"])
            client.request("PATCH", base + "/permissions", role["permissions"])
            receipt.complete(operation)
            ensure_unassigned(client, policy_id)
            if not canonical_equal(normalized_permissions(client.request("GET", base + "/permissions")), normalized_permissions(role["permissions"])):
                raise PolicyError("Ordinary permissions verification failed; stopped without assigning users.")
            if "column_permissions" in role:
                ensure_unassigned(client, policy_id)
                operation = receipt.intent("PATCH", base + "/column_permissions", role["key"])
                client.request("PATCH", base + "/column_permissions", {"column_permissions": role["column_permissions"]})
                receipt.complete(operation)
                ensure_unassigned(client, policy_id)
            verify_configuration(client, role, policy_id)
            verify_metadata(client.request("GET", base), role, account, policy_id)
            ensure_unassigned(client, policy_id)
            record["status"] = "verified_unassigned"
            receipt.checkpoint()
        # Recheck every created policy, not just the final policy in a batch.
        for role, record in zip(plan["roles"], receipt.data["policies"]):
            verify_configuration(client, role, record["id"])
            verify_metadata(client.request("GET", POLICIES + "/" + record["id"]), role, account, record["id"])
            ensure_unassigned(client, record["id"])
        receipt.data["status"] = "complete_unassigned"
        receipt.checkpoint()
    except BaseException:
        # Preserve pending intents and IDs. Never roll back or automatically resume.
        receipt.data["status"] = "stopped_requires_manual_review"
        try:
            receipt.checkpoint()
        except Exception:
            pass  # The previous fsynced checkpoint is the recovery record.
        print("Apply stopped. Inspect the receipt manually; do not rerun automatically: " + str(receipt.path), file=sys.stderr)
        raise
    return {"status": "complete_unassigned", "receipt": str(receipt.path), "plan_sha256": digest, "created_policy_ids": [record["id"] for record in receipt.data["policies"]], "users_attached": 0}


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes unknown argument values, which could include
        # a mistakenly supplied API key. Never interpolate its diagnostic.
        self.print_usage(sys.stderr)
        self.exit(2, "Error: Invalid command arguments. Default mode uses the existing Studio session, with no API-key setup. Secrets are never accepted as arguments; optional api-key mode reads only a secure TD_API_KEY runtime environment.\n")


def parser():
    result = SafeArgumentParser(description=__doc__, allow_abbrev=False)
    commands = result.add_subparsers(dest="command", required=True)
    for name in ("preview", "preflight", "apply"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--plan", required=True)
        command.add_argument("--auth", choices=("studio", "api-key"), default="studio",
                             help="Default studio uses the existing login. api-key is an explicit non-Studio alternative; never auto-selected.")
        if name == "apply":
            command.add_argument("--approved-sha256", required=True)
            command.add_argument("--confirm-account", required=True)
            command.add_argument("--confirm-create-unassigned", required=True, action="store_true")
            command.add_argument("--receipt", required=True)
            command.add_argument("--approval-record", help="Desktop local audit record created only after real explicit chat approval; not proof of authenticity. Otherwise an interactive terminal confirmation is required.")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        plan = load_plan(args.plan)
        validate_plan(plan, ready=args.command != "preview")
        if args.command != "preview" and len({role["name"].casefold() for role in plan["roles"]}) != len(plan["roles"]):
            raise PolicyError("Requested policy names collide case-insensitively; review distinct NEW names before network access.")
        digest = plan_digest(plan)
        if args.command == "preview":
            output = preview(plan)
        elif args.command == "preflight":
            output = inspect_account(create_client(plan["target"]["region"], args.auth), plan)
            partial = any(str(v).startswith('unavailable') for v in output['schema_probes'].values())
            output.update({"status": "read_only_preflight_partial" if partial else "read_only_preflight_passed",
                           "auth_mode": args.auth, "plan_sha256": digest, "users_attached": 0})
        else:
            if args.approved_sha256 != digest:
                raise PolicyError("Approved SHA-256 does not exactly match this plan; no network requests were made.")
            if args.confirm_account != plan["target"]["account_id"]:
                raise PolicyError("Confirmed account does not exactly match this plan; no network requests were made.")
            check_receipt_path(args.receipt)
            if args.approval_record:
                approval = approval_record(args.approval_record, plan, digest)
            else:
                confirm_human(plan, digest)
                approval = {"method": "interactive_terminal", "confirmed_at": now()}
            output = apply(plan, digest, args.receipt, approval, auth_mode=args.auth)
        print(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False))
        return 0
    except PolicyError as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1
    except ValueError:
        print("Error: Local plan validation failed; review the plan with the plan validator. No API error bodies are displayed.", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("Error: Cancelled; inspect any receipt before taking further action.", file=sys.stderr)
        return 1
    except Exception:
        print("Error: Operation stopped safely. No credentials or API response bodies are displayed; inspect any receipt manually.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
