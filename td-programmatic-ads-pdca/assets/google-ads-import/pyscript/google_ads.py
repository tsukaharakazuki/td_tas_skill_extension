"""Opt-in Google Ads search -> append-only TD RAW template (no live configuration).

run() and collect() return counts only; all reports finish before the single sink
call. time is the extraction epoch; row_index is zero-based within each report.
One run_manifest accompanies every complete run, including zero-result runs.
Retries may append duplicates: consumers must deduplicate by run/report/index,
then validate distinct data counts against the manifest before accepting a run.
Reject conflicting duplicate row contents and duplicate manifests for explicit
IDs. TD bulk imports are not promised atomic. GAQL checks are not a full parser.
"""
import datetime as dt
from email.utils import parsedate_to_datetime
import json
import math
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

_ENDPOINTS = {"https://" + host for host in (
    "api.treasuredata.com", "api.treasuredata.co.jp",
    "api.eu01.treasuredata.com", "api.ap02.treasuredata.com")}
_RESOURCES = ("campaign", "shopping_performance_view", "search_term_view",
              "campaign_search_term_view", "campaign_search_term_insight", "customer")
_TOKEN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
_LEX = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|/\*[\s\S]*?\*/|--[^\n]*|\#[^\n]*")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _Unauthorized(Exception):
    pass


class _MissingDependency(RuntimeError):
    pass


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _config(config):
    if not isinstance(config, dict) or config.get("api_read_enabled", False) is not True:
        raise ValueError("api_read_enabled must explicitly be true")
    c = dict(config)
    for key in ("api_read_enabled", "write_enabled"):
        c.setdefault(key, False)
        if type(c[key]) is not bool:
            raise ValueError("enable flags must be booleans")
    c.setdefault("api_version", "v26")
    if not _matches(r"v[1-9][0-9]{0,2}", c["api_version"]):
        raise ValueError("invalid api_version")
    for key in ("customer_id", "login_customer_id"):
        if key == "login_customer_id" and c.get(key) in (None, ""):
            c.pop(key, None)
            continue
        value = c.get(key)
        if not isinstance(value, str) or not _matches(r"[0-9]{10}", value.replace("-", "")):
            raise ValueError("invalid customer identifier")
        c[key] = value.replace("-", "")
    if not _matches(_TOKEN, c.get("run_id")):
        raise ValueError("invalid run_id")
    c.setdefault("query_version", "example-v1")
    if not _matches(_TOKEN, c["query_version"]):
        raise ValueError("invalid query_version")
    for key in ("start_date", "end_date"):
        try:
            if not _matches(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", c.get(key)):
                raise ValueError()
            dt.date.fromisoformat(c[key])
        except ValueError:
            raise ValueError("invalid ISO date") from None
    if c["start_date"] > c["end_date"]:
        raise ValueError("reversed date window")
    for key in ("raw_database", "raw_table"):
        if not _matches(r"[a-z][a-z0-9_]{0,127}", c.get(key)):
            raise ValueError("invalid TD identifier")
    if not isinstance(c.get("td_endpoint"), str) or c["td_endpoint"] not in _ENDPOINTS:
        raise ValueError("explicit standard TD HTTPS endpoint required")
    for key, default, limit in (("max_pages", 100, 1000), ("max_records", 100000, 1000000)):
        c.setdefault(key, default)
        if type(c[key]) is not int or not 1 <= c[key] <= limit:
            raise ValueError("invalid page/record limit")
    if not isinstance(c.get("reports"), dict):
        raise ValueError("reports must be a mapping")
    for name, report in c["reports"].items():
        if not _matches(_TOKEN, name) or not isinstance(report, dict):
            raise ValueError("invalid report")
        if type(report.get("enabled")) is not bool:
            raise ValueError("report enabled must be boolean")
        if not _matches(r"queries/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.gaql", report.get("query_file")):
            raise ValueError("invalid query_file path")
    return c


def _query(root, report, c):
    try:
        root = Path(root).resolve(strict=True)
        path = (root / report["query_file"]).resolve(strict=True)
        path.relative_to(root / "queries")  # also rejects an escaped queries/ symlink
        query = path.read_text(encoding="utf-8")
    except (OSError, ValueError, RuntimeError, UnicodeError):
        raise ValueError("query file unavailable or outside queries/") from None
    for key in ("start_date", "end_date"):
        query = query.replace("{{" + key + "}}", c[key])
    if "{" in query or "}" in query:
        raise ValueError("unresolved query braces")
    query = _LEX.sub(lambda m: " " if m[0].startswith(("/*", "--", "#")) else m[0], query)
    masked = _LEX.sub(" ", query).strip().removesuffix(";").rstrip()
    words = re.findall(r"\b(?:SELECT|FROM)\b", masked, re.I)
    pattern = (r"\s*SELECT\b.+?\bFROM\s+(?:" + "|".join(_RESOURCES)
               + r")(?:\s+(?:WHERE|ORDER\s+BY|LIMIT|PARAMETERS)\b[\s\S]*)?\s*")
    if (len(words) != 2 or ";" in masked
            or re.search(r"\b(?:UPDATE|INSERT|DELETE|CREATE|ALTER|DROP|TRUNCATE|MERGE|MUTATE)\b", masked, re.I)
            or not re.fullmatch(pattern, masked, re.I | re.S)):
        raise ValueError("only a single allowed SELECT report is supported")
    return query.strip().removesuffix(";")


def _secret(env, key):
    value = env.get(key)
    if not isinstance(value, str) or not value.strip() or re.search(r"[\x00-\x1f\x7f]", value):
        raise ValueError("missing or invalid credential: " + key)
    return value


def _reject_constant(value):
    raise ValueError("nonstandard JSON constant")


def _retry_delay(value, attempt):
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError, OverflowError, AttributeError):
            return 2 ** attempt
    return max(0, min(30, seconds)) if math.isfinite(seconds) else 2 ** attempt


def _post(opener, url, body, headers, sleep, ads=False):
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with opener.open(request, timeout=60) as response:
                payload = response.read()
        except urllib.error.HTTPError as error:
            status, retry_after = error.code, error.headers.get("Retry-After", "") if error.headers else ""
            error.close()  # never read or propagate error bodies
            if ads and status == 401:
                raise _Unauthorized() from None
            if status not in (429, 500, 502, 503, 504) or attempt == 3:
                raise RuntimeError("HTTP request failed (status %d)" % status) from None
            sleep(_retry_delay(retry_after, attempt))
            continue
        except Exception:
            raise RuntimeError("HTTPS request failed") from None
        try:
            result = json.loads(payload, parse_constant=_reject_constant)
            if not isinstance(result, dict) or "error" in result:
                raise ValueError()
            return result
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise RuntimeError("invalid API response") from None


def _refresh(env, opener, sleep):
    fields = {"grant_type": "refresh_token", "client_id": _secret(env, "GADS_CLIENT_ID"),
              "client_secret": _secret(env, "GADS_CLIENT_SECRET"),
              "refresh_token": _secret(env, "GADS_REFRESH_TOKEN")}
    response = _post(opener, "https://oauth2.googleapis.com/token",
                     urllib.parse.urlencode(fields).encode("utf-8"),
                     {"Content-Type": "application/x-www-form-urlencoded"}, sleep)
    token = response.get("access_token")
    if not _matches(r"[^\s\x00-\x1f\x7f]+", token):
        raise RuntimeError("invalid OAuth response")
    return token


def write_raw(rows, config, env):
    """Append only. Dependencies must already exist in the Custom Script image."""
    config = _config(config)
    if config.get("write_enabled") is not True:
        raise ValueError("write_enabled must explicitly be true")
    key = _secret(env, "TD_API_KEY")
    try:
        import pandas
        import pytd
    except ImportError:
        raise _MissingDependency("TD write requires preinstalled pandas and pytd") from None
    try:
        client = pytd.Client(apikey=key, endpoint=config["td_endpoint"], database=config["raw_database"])
        client.load_table_from_dataframe(
            pandas.DataFrame(rows), config["raw_database"] + "." + config["raw_table"],
            writer="bulk_import", if_exists="append", fmt="msgpack")
    except Exception:
        raise RuntimeError("TD RAW append failed") from None


def _raw(c, epoch, name, index, record, kind="data"):
    return {"time": epoch, "record_type": kind, "report_name": name, "report_run_id": c["run_id"],
            "customer_id": c["customer_id"], "api_version": c["api_version"],
            "window_start_date": c["start_date"], "window_end_date": c["end_date"],
            "row_index": index, "raw_json": json.dumps(record, ensure_ascii=False, allow_nan=False)}


def collect(config, env=None, opener=None, sleep=None, now=None, sink=None, workflow_root=None):
    """Inject opener.open, sleep/now callables, sink(rows, config, env), and root for tests.

    In Digdag, relative query paths resolve from the workflow working directory.
    max_pages is per report; max_records caps the entire run's buffered rows.
    """
    c = _config(config)  # opt-in before secrets, dependencies, or network access
    reports = [(name, _query(workflow_root or Path.cwd(), report, c))
               for name, report in c["reports"].items() if report["enabled"]]
    counts, rows = {}, []
    env = os.environ if env is None else env
    sleep = time.sleep if sleep is None else sleep
    if c["write_enabled"]:
        _secret(env, "TD_API_KEY")
    if reports:
        developer = _secret(env, "GADS_DEVELOPER_TOKEN")
        opener = urllib.request.build_opener(_NoRedirect()) if opener is None else opener
        token = _refresh(env, opener, sleep)
    refreshed, extracted_at = False, int((time.time if now is None else now)())
    url = "https://googleads.googleapis.com/%s/customers/%s/googleAds:search" % (c["api_version"], c["customer_id"])
    for name, query in reports:
        page_token, seen, count = "", set(), 0
        for page in range(c["max_pages"]):
            body = {"query": query}
            if page_token:
                body["pageToken"] = page_token
            headers = {"Content-Type": "application/json", "developer-token": developer}
            if c.get("login_customer_id"):
                headers["login-customer-id"] = c["login_customer_id"]
            while True:
                headers["Authorization"] = "Bearer " + token
                try:
                    data = _post(opener, url, json.dumps(body).encode("utf-8"), headers, sleep, ads=True)
                    break
                except _Unauthorized:
                    if refreshed:
                        raise RuntimeError("Ads authorization failed after refresh") from None
                    refreshed, token = True, _refresh(env, opener, sleep)
            results, next_token = data.get("results", []), data.get("nextPageToken", "")
            if (not isinstance(results, list) or any(not isinstance(r, dict) for r in results)
                    or not isinstance(next_token, str)):
                raise RuntimeError("invalid Ads response structure")
            if len(rows) + len(results) > c["max_records"]:
                raise RuntimeError("record limit exceeded")
            for record in results:
                rows.append(_raw(c, extracted_at, name, count, record))
                count += 1
            if not next_token:
                break
            if next_token in seen:
                raise RuntimeError("repeated page token")
            if page + 1 == c["max_pages"]:
                raise RuntimeError("page limit exceeded")
            seen.add(next_token)
            page_token = next_token
        counts[name] = count
    total = len(rows)
    rows.append(_raw(c, extracted_at, "__run_manifest__", -1,
                     {"reports": counts, "window_start_date": c["start_date"],
                      "window_end_date": c["end_date"], "query_version": c["query_version"],
                      "report_queries": dict(reports)}, "run_manifest"))
    if c["write_enabled"]:
        try:
            (write_raw if sink is None else sink)(rows, c, env)
        except _MissingDependency:
            raise RuntimeError("TD write requires preinstalled pandas and pytd") from None
        except Exception:
            raise RuntimeError("TD RAW append failed") from None
    return {"reports": counts, "total_records": total, "manifest_count": 1,
            "written_records": total if c["write_enabled"] else 0}


def run(config=None, **ignored):
    """Digdag entry point: run_id=auto creates a fresh ID on every task invocation."""
    if isinstance(config, dict) and config.get("run_id") == "auto":
        config = dict(config, run_id=uuid.uuid4().hex)
    return collect(config)
