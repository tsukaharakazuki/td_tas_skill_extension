"""Shared helpers for the td-wf-line-creator Workflow (Treasure Workflow Custom Script, py>).

Secrets come only from environment variables set by `_env: ... ${secret:...}` in the dig files.
Nothing here prints tokens, salts, or full recipient lists.
"""
import hashlib
import hmac
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

LINE_API = "https://api.line.me"
LINE_DATA_API = "https://api-data.line.me"
UID_RE = re.compile(r"^U[0-9a-f]{32}$")
RETRYABLE = {429, 500, 502, 503, 504}


class SendAbort(RuntimeError):
    """Raised before any delivery when a safety guard fails."""


def ensure_packages(*names):
    missing = []
    for name in names:
        try:
            __import__(name)
        except ImportError:
            missing.append(name)
    if missing:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", *missing])


def env(name, required=True):
    value = os.environ.get(name, "")
    if required and not value:
        raise SendAbort(f"環境変数 {name} がありません。TDコンソールのWorkflowシークレットを確認してください（値は表示しません）")
    return value


def td_client(database):
    ensure_packages("pytd", "pandas")
    import pytd  # noqa: WPS433

    endpoint = os.environ.get("TD_ENDPOINT", "api.treasuredata.com")
    if not endpoint.startswith("http"):
        endpoint = "https://" + endpoint
    return pytd.Client(apikey=env("TD_API_KEY"), endpoint=endpoint, database=database, default_engine="presto")


def query_rows(client, sql):
    res = client.query(sql)
    cols = res.get("columns", [])
    return [dict(zip(cols, row)) for row in res.get("data", [])]


def write_rows(client, database, table, rows):
    if not rows:
        return 0
    import pandas as pd  # noqa: WPS433

    df = pd.DataFrame(rows)
    client.load_table_from_dataframe(df, f"{database}.{table}", writer="bulk_import", if_exists="append")
    return len(rows)


def sql_str(value):
    return "'" + str(value).replace("'", "''") + "'"


def safe_ident(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9_]{1,128}", value):
        raise SendAbort(f"{label} は英小文字・数字・_ だけにしてください: {value!r}")
    return value


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def mapping_key(line_uid, salt, length=32):
    """Pseudonymous, deterministic click key. Not reversible without the salt (kept in TD secrets)."""
    return hmac.new(salt.encode("utf-8"), line_uid.encode("utf-8"), hashlib.sha256).hexdigest()[:length]


def line_request(method, url, token, body=None, retry_key=None, raw=None, content_type="application/json", attempts=5):
    """Call the LINE API with retries on 429/5xx. The same X-Line-Retry-Key is reused across retries."""
    headers = {"Authorization": "Bearer " + token}
    data = None
    if raw is not None:
        data, headers["Content-Type"] = raw, content_type
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json"
    if retry_key:
        headers["X-Line-Retry-Key"] = retry_key
    last = None
    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                text = resp.read().decode("utf-8") or "{}"
                return {"status": resp.status, "body": _json(text), "request_id": resp.headers.get("x-line-request-id", ""), "accepted_request_id": ""}
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            last = {"status": e.code, "body": _json(text), "request_id": e.headers.get("x-line-request-id", ""), "accepted_request_id": e.headers.get("x-line-accepted-request-id", "")}
            if e.code == 409 and retry_key:
                # Already accepted with this retry key: treat as delivered, never resend.
                last["duplicate_retry"] = True
                return last
            if e.code not in RETRYABLE:
                return last
        except (urllib.error.URLError, TimeoutError) as e:
            last = {"status": 0, "body": {"message": str(e)}, "request_id": "", "accepted_request_id": ""}
        time.sleep(min(60, (2 ** attempt) + random.random()))
    return last


def _json(text):
    try:
        return json.loads(text) if text else {}
    except ValueError:
        return {"raw": text[:500]}


def ok(res):
    return res is not None and (200 <= res["status"] < 300 or res.get("duplicate_retry"))


def error_text(res):
    if res is None:
        return "no response"
    body = res.get("body") or {}
    msg = body.get("message", "") if isinstance(body, dict) else str(body)
    details = body.get("details") if isinstance(body, dict) else None
    if details:
        msg += " " + json.dumps(details, ensure_ascii=False)[:800]
    return f"HTTP {res['status']} {msg}".strip()


def new_retry_key():
    return str(uuid.uuid4())


def load_audience(client, database, table, line_uid_column="line_uid"):
    rows = query_rows(client, f"SELECT * FROM {safe_ident(database, 'database')}.{safe_ident(table, 'audience table')}")
    seen, out, invalid = set(), [], 0
    for row in rows:
        uid = row.get(line_uid_column)
        if not isinstance(uid, str) or not UID_RE.match(uid):
            invalid += 1
            continue
        if uid in seen:
            continue
        seen.add(uid)
        out.append(row)
    return out, invalid


def guard_audience(rows, run_mode, settings, test_uids):
    """Abort before any delivery when the audience does not match the approved scope."""
    count = len(rows)
    if run_mode == "test":
        allowed = set(test_uids)
        if not allowed:
            raise SendAbort("テスト送信先（test_recipients.json）が空です")
        outside = [r["line_uid"] for r in rows if r["line_uid"] not in allowed]
        if outside:
            raise SendAbort(f"テストモードの送信対象に、テスト送信先以外が {len(outside)} 件含まれています。送信を中止しました")
        limit = int(settings.get("test_max_recipients", 20))
        if count > limit:
            raise SendAbort(f"テスト送信は {limit} 件までです（対象 {count} 件）")
    elif run_mode == "prod":
        if settings.get("prod_send_enabled") is not True:
            raise SendAbort("本番送信が有効化されていません（creative.json の prod_send_enabled）。承認後に wf_project.py enable-prod で有効化してください")
        limit = settings.get("max_recipients")
        if not isinstance(limit, int) or limit < 1:
            raise SendAbort("creative.json の max_recipients（承認した上限人数）がありません")
        if count > limit:
            raise SendAbort(f"送信対象 {count} 件が、承認した上限 {limit} 件を超えています。セグメントを確認してください")
    else:
        raise SendAbort("run_mode は test か prod です")
    if count == 0:
        print("送信対象が0件です。何も送信しません。")
    return count
