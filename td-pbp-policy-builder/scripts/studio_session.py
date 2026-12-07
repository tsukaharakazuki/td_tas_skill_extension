"""Read-only PBP adapter for an existing Studio-managed tdx session.

No credentials are read or extracted here: structured commands use tdx's existing
session/proxy authentication. No raw API command or authentication setup is used.

Context discovery is intentionally version-specific. The bundled tdx 2026.10.5
commands/status-command.js prints a human header, even with --json, containing
``tdx profile: ... (site: <site>)``. Only that source-confirmed header is parsed
from ``tdx status --no-color``; all other status output is discarded. A changed,
ambiguous, or unknown format fails closed before any user/policy command. The
user and policy command outputs, in contrast, must be strict JSON.
"""
from __future__ import annotations

import copy
import json
import math
import re
import subprocess

from policy_api import HOSTS, POLICIES, PolicyError, column_list, numeric_id, permissions_object

_MAX_RESPONSE = 8 * 1024 * 1024
_READ_PATH = re.compile(
    r"/v3/(?:user/show|access_control/users/[0-9]+|"
    r"access_control/policies(?:/[0-9]+(?:/(?:permissions|column_permissions|users))?)?)\Z"
)
_STATUS_HEADER = re.compile(r"tdx profile: [^\r\n]* \(site: ([a-z0-9.]+)\)\Z")
_CONTEXT_ERROR = "Studio session region could not be verified from the supported tdx status header; no policy reads or subsequent identity commands were performed."
_SCHEMA_ERROR = "Unexpected structured Studio response schema; stopped safely."
_COMMAND_ERROR = "Studio tdx command failed or timed out; it was not retried. No command output is displayed."
# Markers only select the recovery message; the matched output is never displayed.
_AUTH_FAILURE_MARKERS = ("Keychain access denied", "No credential found", "Authentication failed")
_AUTH_RECOVERY = (
    "Studio tdx could not use its stored session (keychain access denied or no credential found). "
    "No account data was read and no command output is displayed. "
    "Recovery: if the mcp__tas__request_connection tool is available in this runtime, call it with "
    "connector_kind='td', then re-run `tdx status --no-color` once manually. "
    "If the tool is unavailable or the check still fails, ask the user to re-authorize the Treasure Data "
    "connection in Studio Settings > Connections and stop. Do not read credential files or environment "
    "values, and do not run `tdx auth setup`. This adapter never retries automatically."
)


def _require(condition):
    if not condition:
        raise PolicyError(_SCHEMA_ERROR)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("Non-JSON number")


def _for_matching(raw):
    """Decode only to recognise a known failure marker; the text is never returned."""
    return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else ""


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite JSON number")
    return number


class StudioSessionClient:
    """GET-only, fixed-command bridge; caches live data only for this instance.

    Construct a fresh instance for each inventory/preflight invocation. Caches
    contain only endpoint whitelists, never raw status/current-user output.
    Policy-assignment users may contain private fields; the inventory caller
    strips those fields before persistence. No files are written by this client.
    """

    supports_writes = False
    # Structured policy show is not guaranteed to include column permissions.
    supports_columns = False

    def __init__(self, region):
        if not isinstance(region, str) or region not in HOSTS:
            raise PolicyError("Unsupported region; stopped before any Studio command.")
        self._host = HOSTS[region]
        self._base = "https://" + self._host
        self._cache = {}
        self._failures = {}

    def _once(self, key, load):
        if key in self._failures:
            raise PolicyError(self._failures[key])
        if key not in self._cache:
            try:
                value = load()
            except PolicyError as error:
                # Cache fixed messages, not exceptions/tracebacks or raw output.
                message = str(error)
                self._failures[key] = message
                raise PolicyError(message) from None
            self._cache[key] = value
        return self._cache[key]

    def _run(self, args):
        try:
            result = subprocess.run(
                ["tdx", *args], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                shell=False, check=False, timeout=30,
            )
        except FileNotFoundError:
            raise PolicyError("Studio tdx is unavailable. Use available native Studio PBP tools or an approved offline snapshot; no command was retried.") from None
        except (OSError, subprocess.SubprocessError):
            raise PolicyError(_COMMAND_ERROR) from None
        if result.returncode != 0:
            combined = _for_matching(result.stdout) + _for_matching(result.stderr)
            if any(marker in combined for marker in _AUTH_FAILURE_MARKERS):
                raise PolicyError(_AUTH_RECOVERY)
            raise PolicyError(_COMMAND_ERROR)
        raw = result.stdout
        if not isinstance(raw, bytes) or len(raw) > _MAX_RESPONSE:
            raise PolicyError("Studio command output exceeded the supported format or safe size limit.")
        try:
            return raw.decode("utf-8")
        except UnicodeError:
            raise PolicyError("Studio command output was not valid UTF-8; stopped safely.") from None

    def _json(self, args):
        text = self._run(args)
        try:
            return json.loads(text, object_pairs_hook=_unique_object,
                              parse_constant=_invalid_constant, parse_float=_finite_float)
        except (ValueError, RecursionError):
            raise PolicyError("Studio command returned invalid strict JSON; stopped safely.") from None

    def _context(self):
        def load():
            text = self._run(("status", "--no-color"))
            # tdx can exit 0 while reporting a missing credential; fail closed on that too.
            if any(marker in text for marker in _AUTH_FAILURE_MARKERS):
                raise PolicyError(_AUTH_RECOVERY)
            # Do not parse identity, paths, credential types, or context sources.
            # Exactly one marker prevents accepting an ambiguous second header.
            if text.count("(site:") != 1:
                raise PolicyError(_CONTEXT_ERROR)
            headers = [_STATUS_HEADER.fullmatch(line) for line in text.splitlines()]
            headers = [match for match in headers if match is not None]
            if len(headers) != 1 or headers[0][1] not in HOSTS:
                raise PolicyError(_CONTEXT_ERROR)
            if HOSTS[headers[0][1]] != self._host:
                raise PolicyError("Studio session region does not match the requested region; no policy reads or subsequent identity commands were performed.")
            return self._host
        return self._once("context", load)

    def _user(self):
        self._context()

        def load():
            raw = self._json(("user", "--json"))
            _require(isinstance(raw, dict))
            result = {"id": numeric_id(raw.get("id"))}
            for key in ("account_owner", "administrator"):
                if key in raw:
                    _require(type(raw[key]) is bool)
                    result[key] = raw[key]
            if "account_id" in raw:
                result["account_id"] = numeric_id(raw["account_id"])
            return result
        return self._once("user", load)

    def _identity(self):
        user = self._user()
        _require(user.get("administrator") is True or user.get("account_owner") is True)

        def load():
            raw = self._json(("policy", "--json"))
            _require(isinstance(raw, dict))
            user_id = numeric_id(raw.get("user_id"))
            account = numeric_id(raw.get("account_id"))
            _require(user_id == user["id"])
            _require("account_id" not in user or user["account_id"] == account)
            # Effective grants/assigned policies are not needed for identity.
            return {"user_id": user_id, "account_id": account}
        return self._once("current", load)

    def _metadata(self, raw, account):
        _require(isinstance(raw, dict))
        result = {"id": numeric_id(raw.get("id")), "account_id": numeric_id(raw.get("account_id"))}
        _require(result["account_id"] == account and isinstance(raw.get("name"), str))
        result["name"] = raw["name"]
        if "description" in raw:
            _require(isinstance(raw["description"], str))
            result["description"] = raw["description"]
        if "user_count" in raw:
            _require(type(raw["user_count"]) is int and raw["user_count"] >= 0)
            result["user_count"] = raw["user_count"]
        return result

    def _policies(self):
        account = self._identity()["account_id"]

        def load():
            raw = self._json(("policy", "list", "--json"))
            _require(isinstance(raw, list))
            result = [self._metadata(item, account) for item in raw]
            _require(len({item["id"] for item in result}) == len(result))
            return result
        return self._once("list", load)

    def _show(self, policy_id):
        listing = self._policies()
        item = next((item for item in listing if item["id"] == policy_id), None)
        if item is None:
            raise PolicyError("Policy identifier was not present in the verified inventory; no policy show command was run.")

        def load():
            raw = self._json(("policy", "show", policy_id, "--json"))
            metadata = self._metadata(raw, self._identity()["account_id"])
            _require(metadata["id"] == item["id"] and metadata["account_id"] == item["account_id"]
                     and metadata["name"] == item["name"])
            # Keep sections separate so one unavailable section cannot invent an
            # empty result or prevent the caller reading another valid section.
            return {"metadata": metadata, **{key: raw[key] for key in
                    ("permissions", "users", "column_permissions") if key in raw}}
        return self._once(("show", policy_id), load)

    def request(self, method, path, body=None):
        if method != "GET" or body is not None or not isinstance(path, str) or not _READ_PATH.fullmatch(path):
            raise PolicyError("Read-only Studio operation refused before any command.")
        if path == "/v3/user/show":
            result = self._user()
        elif path.startswith("/v3/access_control/users/"):
            requested_id = path.rsplit("/", 1)[1]
            user = self._user()
            if requested_id != user["id"]:
                raise PolicyError("Only the existing Studio session user may be read.")
            result = self._identity()
        elif path == POLICIES:
            result = self._policies()
        else:
            parts = path[len(POLICIES) + 1:].split("/")
            shown = self._show(parts[0])
            section = parts[1] if len(parts) == 2 else "metadata"
            if section == "column_permissions" and section not in shown:
                raise PolicyError("Column permissions are unavailable from this structured CLI response; no empty result was inferred.")
            _require(section in shown)
            result = shown[section]
            if section == "permissions":
                permissions_object(result)
            elif section == "column_permissions":
                result = column_list(result)
            elif section == "users":
                _require(isinstance(result, list))
                seen = set()
                for user in result:
                    _require(isinstance(user, dict))
                    user_id = numeric_id(user.get("user_id", user.get("id")))
                    _require(user_id not in seen)
                    seen.add(user_id)
        # Callers cannot mutate cached identity, inventory, or grants.
        return copy.deepcopy(result)
