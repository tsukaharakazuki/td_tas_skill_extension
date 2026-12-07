#!/usr/bin/env python3
"""Read existing PBP policies into a private snapshot; never modify the account."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from policy_api import create_client, HOSTS, POLICIES, PolicyError, column_list, now, numeric_id, permissions_object

MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024
SECTIONS = ("permissions", "column_permissions", "users")
_READ_PATH = re.compile(r"/v3/(?:user/show|access_control/users/[0-9]+|access_control/policies(?:/[0-9]+/(?:permissions|column_permissions|users))?)\Z")
# XML permits tab, LF and CR; policy descriptions may legitimately be multiline.
_UNSAFE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff￾￿]")
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\Z")


def _require(condition):
    if not condition:
        raise ValueError("Unexpected inventory schema.")


def _keys(value, keys):
    _require(isinstance(value, dict) and set(value) == set(keys))


def _json_safe(value, depth=0):
    """Check JSON/XML-safe scalars without interpreting grant selectors."""
    _require(depth <= 100)
    if isinstance(value, str):
        _require(not _UNSAFE.search(value))
    elif value is None or type(value) in (bool, int):
        pass
    elif type(value) is float:
        _require(math.isfinite(value))
    elif isinstance(value, list):
        for item in value:
            _json_safe(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in value.items():
            _require(isinstance(key, str))
            _json_safe(key, depth + 1)
            _json_safe(item, depth + 1)
    else:
        raise ValueError("Unexpected inventory JSON type.")


def _account(value):
    _require(isinstance(value, str) and re.fullmatch(r"[0-9]+", value) is not None and bool(value.strip("0")))
    return value


class ReadOnlyClient:
    """GET-only boundary even when the underlying API client supports writes."""
    def __init__(self, region, transport=None, auth_mode="studio"):
        _require(region in HOSTS)
        self._transport = create_client(region, auth_mode) if transport is None else transport

    def request(self, method, path, body=None):
        if method != "GET" or body is not None or not isinstance(path, str) or not _READ_PATH.fullmatch(path):
            raise PolicyError("Read-only inventory operation refused.")
        return self._transport.request("GET", path)


def _metadata(value, account):
    _require(isinstance(value, dict))
    result = {key: numeric_id(value.get(key)) for key in ("id", "account_id")}
    _require(result["account_id"] == account)
    _require(isinstance(value.get("name"), str))
    result["name"] = value["name"]
    # Description is optional in the official policy schema.
    description = value.get("description", "")
    _require(isinstance(description, str))
    result["description"] = description
    count = value.get("user_count")
    _require("user_count" not in value or (type(count) is int and count >= 0))
    result["user_count"] = count
    _json_safe(result)
    return result


def _users(value):
    _require(isinstance(value, list))
    result, seen = [], set()
    for user in value:
        _require(isinstance(user, dict))
        user_id = numeric_id(user.get("user_id", user.get("id")))
        _require(user_id not in seen)
        seen.add(user_id)
        result.append({"user_id": user_id})
    return result


def _section(value, section):
    data = {"permissions": permissions_object, "column_permissions": column_list, "users": _users}[section](value)
    _json_safe(data)
    return data


def collect_inventory(client, region, account_id, max_policies=1000):
    """Return the exact snapshot contract; section failures remain unavailable.

    Identity or complete-list validation failures raise before returning anything.
    user_count is list-time metadata, not an assertion about later users reads.
    """
    _account(account_id)
    _require(type(max_policies) is int and max_policies > 0)
    client = ReadOnlyClient(region, client)
    started = now()
    actor = client.request("GET", "/v3/user/show")
    _require(isinstance(actor, dict) and (actor.get("administrator") is True or actor.get("account_owner") is True))
    actor_id = numeric_id(actor.get("id"))
    identity = client.request("GET", "/v3/access_control/users/" + actor_id)
    _require(isinstance(identity, dict) and numeric_id(identity.get("account_id")) == account_id)
    listing = client.request("GET", POLICIES)
    _require(isinstance(listing, list) and len(listing) <= max_policies)
    policies = [_metadata(item, account_id) for item in listing]
    _require(len({item["id"] for item in policies}) == len(policies))
    for policy in policies:
        policy["sections"] = {}
        for section in SECTIONS:
            try:
                raw = client.request("GET", POLICIES + "/" + policy["id"] + "/" + section)
            except Exception:
                result = {"status": "unavailable", "error": "read_failed"}
            else:
                try:
                    result = {"status": "ok", "data": _section(raw, section)}
                except (PolicyError, ValueError, TypeError, RecursionError):
                    result = {"status": "unavailable", "error": "unexpected_schema"}
            policy["sections"][section] = result
    snapshot = {"schema_version": 1, "kind": "pbp_inventory", "source": "td_api",
                "target": {"region": region, "account_id": account_id},
                "collection": {"started_at": started, "finished_at": now(), "inventory_status": "ok", "policies_listed": len(policies)},
                "policies": policies}
    validate_snapshot(snapshot)
    return snapshot


def validate_snapshot(snapshot):
    """Validate the strict envelope; retain unfamiliar grants for manual review."""
    try:
        _json_safe(snapshot)
        _keys(snapshot, ("schema_version", "kind", "source", "target", "collection", "policies"))
        _require(type(snapshot["schema_version"]) is int and snapshot["schema_version"] == 1)
        _require(snapshot["kind"] == "pbp_inventory" and snapshot["source"] in ("studio_session", "td_api", "imported", "sample"))
        target, collection = snapshot["target"], snapshot["collection"]
        _keys(target, ("region", "account_id"))
        _require(isinstance(target["region"], str) and target["region"] in HOSTS)
        account = _account(target["account_id"])
        _keys(collection, ("started_at", "finished_at", "inventory_status", "policies_listed"))
        for key in ("started_at", "finished_at"):
            stamp = collection[key]
            _require(isinstance(stamp, str) and _STAMP.fullmatch(stamp) is not None)
            _require(datetime.fromisoformat(stamp.replace("Z", "+00:00")).utcoffset() is not None)
        _require(datetime.fromisoformat(collection['finished_at'].replace('Z', '+00:00')) >=
                 datetime.fromisoformat(collection['started_at'].replace('Z', '+00:00')))
        policies = snapshot["policies"]
        _require(isinstance(policies, list) and collection["inventory_status"] == "ok")
        _require(type(collection["policies_listed"]) is int and collection["policies_listed"] == len(policies))
        seen = set()
        for policy in policies:
            _keys(policy, ("id", "account_id", "name", "description", "user_count", "sections"))
            for key in ("id", "account_id"):
                _require(isinstance(policy[key], str) and numeric_id(policy[key]) == policy[key])
            _require(policy["id"] not in seen and policy["account_id"] == account)
            seen.add(policy["id"])
            _require(isinstance(policy["name"], str) and isinstance(policy["description"], str))
            count = policy["user_count"]
            _require(count is None or (type(count) is int and count >= 0))
            _keys(policy["sections"], SECTIONS)
            for name, section in policy["sections"].items():
                _require(isinstance(section, dict))
                if section.get("status") == "unavailable":
                    _keys(section, ("status", "error"))
                    _require(section["error"] in ("read_failed", "unexpected_schema"))
                else:
                    _keys(section, ("status", "data"))
                    _require(section["status"] == "ok")
                    data = section["data"]
                    if name == "users":
                        _require(_users(data) == data)
                        for user in data:
                            _keys(user, ("user_id",))
                            _require(isinstance(user["user_id"], str))
                    else:
                        _require(isinstance(data, dict if name == "permissions" else list))
                        _section(data, name)
    except (PolicyError, TypeError, KeyError, RecursionError, OverflowError):
        raise ValueError("Unexpected inventory schema.") from None


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def load_snapshot(path):
    """Read at most 8 MiB, rejecting duplicate keys and non-JSON numbers."""
    try:
        with Path(path).open("rb") as handle:
            raw = handle.read(MAX_SNAPSHOT_BYTES + 1)
        _require(len(raw) <= MAX_SNAPSHOT_BYTES)
        def invalid_constant(value):
            raise ValueError("Non-JSON number refused.")
        snapshot = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=invalid_constant)
        validate_snapshot(snapshot)
        return snapshot
    except (OSError, ValueError, UnicodeError, RecursionError):
        raise ValueError("Snapshot could not be loaded or validated.") from None


def check_output_path(path):
    path = Path(path).absolute()
    _json_safe(str(path))
    _require(not os.path.lexists(path) and path.parent.is_dir() and not path.parent.is_symlink())
    return path


def save_snapshot(path, snapshot):
    validate_snapshot(snapshot)
    payload = (json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    _require(len(payload) <= MAX_SNAPSHOT_BYTES)
    path = check_output_path(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as handle:
        os.fchmod(handle.fileno(), 0o600)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    parent_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    return path


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(1, "Error: Invalid inventory arguments. Use --help; credentials belong only in the secure runtime environment.\n")


def main(argv=None):
    parser = SafeArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", required=True, choices=tuple(HOSTS))
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--max-policies", type=int, default=1000)
    parser.add_argument("--auth", choices=("studio", "api-key"), default="studio",
                        help="Use the existing Studio login by default. api-key is an explicit non-Studio option.")
    args = parser.parse_args(argv)
    try:
        _account(args.account_id)
        _require(args.max_policies > 0)
        output = check_output_path(args.output)  # Before client construction or network.
        snapshot = collect_inventory(ReadOnlyClient(args.region, auth_mode=args.auth), args.region, args.account_id, args.max_policies)
        snapshot['source'] = 'studio_session' if args.auth == 'studio' else 'td_api'
        output = save_snapshot(output, snapshot)
        unavailable = sum(section["status"] == "unavailable" for policy in snapshot["policies"] for section in policy["sections"].values())
        print(json.dumps({"status": "saved_partial" if unavailable else "saved", "policies": len(snapshot["policies"]),
                          "sections_ok": 3 * len(snapshot["policies"]) - unavailable, "sections_unavailable": unavailable, "output": str(output)}))
        return 2 if unavailable else 0
    except PolicyError as error:
        # Transport errors are fixed, sanitized messages; do not hide a tool gap as a login failure.
        print("Error: Inventory blocked. " + str(error), file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt):
        print("Error: Inventory blocked; no credentials or API response bodies are displayed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
