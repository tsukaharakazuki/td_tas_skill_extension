"""LINE message sender for td-wf-line-creator (py>). Sends with the Messaging API directly (no TD connector).

Flow: load audience -> guard (test list / approved max) -> dedupe (prod) -> render per recipient
(variables, UTM, hashed click key) -> validate with LINE (no delivery) -> push or multicast -> store results.
"""
import copy
import datetime
import json
import os
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

try:  # Package import inside the Workflow, plain import in local tests.
    from common import lw_common as c
except ImportError:  # pragma: no cover
    import lw_common as c

VAR_RE = re.compile(r"\{\{\s*profile\.([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*default:\s*\"((?:[^\"\\]|\\.)*)\"\s*)?\}\}")
URL_KEYS = {"uri", "linkUri", "originalContentUrl", "previewImageUrl", "thumbnailImageUrl", "imageUrl", "baseUrl", "iconUrl", "url", "previewUrl", "desktop"}
LINK_KEYS = {"uri", "linkUri", "desktop"}
IMAGE_KEYS = URL_KEYS - LINK_KEYS
MULTICAST_MAX = 500


def _value(row, col, default):
    v = row.get(col)
    if v is None or (isinstance(v, float) and v != v) or v == "":
        return default.replace('\\"', '"').replace("\\\\", "\\") if default else ""
    return str(v)


def render_string(s, row, key=None, text_v2=False):
    if not isinstance(s, str) or "{{" not in s:
        return s
    whole = VAR_RE.fullmatch(s.strip())
    if key in URL_KEYS and whole:
        value = _value(row, whole.group(1), whole.group(2) or "").strip()
        scheme_ok = value.startswith("https://") or (key in LINK_KEYS and re.match(r"^(http|line|tel):", value))
        if not scheme_ok:
            raise ValueError(f"列 {whole.group(1)} のURLがhttpsではありません")
        return value

    def sub(m):
        value = _value(row, m.group(1), m.group(2) or "")
        if key in URL_KEYS:
            return urllib.parse.quote(value, safe="")
        if text_v2:
            return value.replace("{", "{{").replace("}", "}}")
        return value

    return VAR_RE.sub(sub, s)


def _host_allowed(host, domains):
    if not domains:
        return True
    host = (host or "").lower()
    for d in domains:
        if d.startswith("*.") and (host == d[2:] or host.endswith(d[1:])):
            return True
        if host == d:
            return True
    return False


def add_tracking(url, row, tracking, trk_id):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not _host_allowed(parts.hostname, tracking.get("domains") or []):
        return url
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    present = {k for k, _ in query}
    extra = []
    utm = tracking.get("utm") or {}
    if utm.get("enabled"):
        for k in ("source", "medium", "campaign", "content", "term"):
            v = render_string(utm.get(k) or "", row)
            if v and "utm_" + k not in present:
                extra.append(("utm_" + k, v))
    mapping = tracking.get("mapping") or {}
    if mapping.get("enabled") and trk_id and mapping.get("param", "trk_id") not in present:
        extra.append((mapping.get("param", "trk_id"), trk_id))
    if tracking.get("openExternalBrowser") and "openExternalBrowser" not in present:
        extra.append(("openExternalBrowser", "1"))
    if not extra:
        return url
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query + extra), parts.fragment))


def render_messages(messages, row, tracking, trk_id):
    def walk(node, key=None, text_v2=False):
        if isinstance(node, dict):
            is_v2 = node.get("type") == "textV2"
            return {k: walk(v, k, text_v2 or (is_v2 and k == "text")) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v, key, text_v2) for v in node]
        if isinstance(node, str):
            out = render_string(node, row, key, text_v2)
            if key in LINK_KEYS:
                out = add_tracking(out, row, tracking, trk_id)
            return out
        return node

    rendered = walk(copy.deepcopy(messages))
    for i, m in enumerate(rendered):
        if m.get("type") in ("text", "textV2") and len(m.get("text", "")) > 5000:
            raise ValueError(f"メッセージ{i + 1}: 差し込み後のテキストが5,000文字を超えました")
        limit = 400 if m.get("type") == "template" else 1500
        if "altText" in m and len(m["altText"]) > limit:
            raise ValueError(f"メッセージ{i + 1}: 代替テキストが{limit}文字を超えました")
        if "altText" in m and not m["altText"].strip():
            raise ValueError(f"メッセージ{i + 1}: 代替テキストが空になりました")
    return rendered


def tracking_columns(tracking):
    utm = (tracking or {}).get("utm") or {}
    return {k: (utm.get(k) or "") for k in ("source", "medium", "campaign", "content", "term")} if utm.get("enabled") else {k: "" for k in ("source", "medium", "campaign", "content", "term")}


def send(run_mode, creative_id, lw, creative_dir, session_id="", attempt_id="", session_time=""):
    """Entry point called from creatives/<id>/lw_entry.py."""
    db = c.safe_ident(lw["main_db"], "main_db")
    store = c.safe_ident(lw.get("store_table", "store_messaging_api"), "store_table")
    mapping_table = c.safe_ident(lw.get("mapping_table", "line_uid_mapping"), "mapping_table")
    audience_table = c.safe_ident(f"lw_aud_{creative_id}_{run_mode}", "audience table")
    payload = c.load_json(os.path.join(creative_dir, "messages.json"))
    settings = c.load_json(os.path.join(creative_dir, "creative.json"))
    test_uids = c.load_json(os.path.join(creative_dir, "test_recipients.json")).get("line_uids", []) if run_mode == "test" else []
    if payload.get("creativeId") != creative_id or settings.get("creative_id") != creative_id:
        raise c.SendAbort("creative_id がファイルと一致しません")
    token = c.env("LINE_CHANNEL_ACCESS_TOKEN")
    tracking = payload.get("tracking") or {}
    mapping_on = (tracking.get("mapping") or {}).get("enabled") is True
    salt = c.env("LINE_MAPPING_SALT") if mapping_on else ""
    send_key = settings.get("send_key") or creative_id

    client = c.td_client(db)
    rows, invalid = c.load_audience(client, db, audience_table)
    print(f"対象: {len(rows)} 件（不正・重複のline_uidを除外: {invalid} 件） mode={run_mode}")
    c.guard_audience(rows, run_mode, settings, test_uids)
    if not rows:
        return
    if run_mode == "prod" and settings.get("dedupe", True):
        try:
            done = {r["line_uid"] for r in c.query_rows(client, f"SELECT DISTINCT line_uid FROM {db}.{store} WHERE creative_id = {c.sql_str(creative_id)} AND send_key = {c.sql_str(send_key)} AND run_mode = 'prod' AND status = 'success'")}
        except Exception as e:  # noqa: BLE001 - first run: table has no rows/columns yet
            print("送信済みの確認をスキップしました（初回の可能性）:", type(e).__name__)
            done = set()
        if done:
            rows = [r for r in rows if r["line_uid"] not in done]
            print(f"送信済みのため除外: {len(done)} 件 / 残り {len(rows)} 件")
        if not rows:
            return

    messages = payload["messages"]
    personalized = payload.get("personalized", True) or mapping_on
    trk = {r["line_uid"]: c.mapping_key(r["line_uid"], salt) for r in rows} if mapping_on else {}

    # 1) Validate with LINE before any delivery (validate endpoints never send).
    samples = rows[:3] if personalized else rows[:1]
    for r in samples:
        try:
            rendered = render_messages(messages, r, tracking, trk.get(r["line_uid"], ""))
        except ValueError as e:
            raise c.SendAbort(f"差し込み後の検査で停止しました: {e}")
        res = c.line_request("POST", c.LINE_API + "/v2/bot/message/validate/push", token, {"messages": rendered})
        if not c.ok(res):
            raise c.SendAbort("LINEのメッセージ検証で停止しました（送信していません）: " + c.error_text(res))
    print("LINEのメッセージ検証: OK")
    if settings.get("validate_only"):
        print("validate_only=true のため、送信せずに終了します")
        return

    now = datetime.datetime.now(datetime.timezone.utc)
    base = {"time": int(now.timestamp()), "sent_at": now.astimezone(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S"), "send_id": str(session_id), "attempt_id": str(attempt_id), "creative_id": creative_id, "creative_name": payload.get("name", ""), "plan_id": payload.get("planId", ""), "design_sha": payload.get("designSha", ""), "run_mode": run_mode, "send_key": send_key, "message_types": ",".join(m["type"] for m in messages), "message_count": len(messages), "richmenu_id": ""}
    utm_cols = {"utm_" + k: v for k, v in tracking_columns(tracking).items()}
    results = []

    def record(uid, method, res, retry_key, rendered=None, err=""):
        status = "success" if c.ok(res) else "error"
        results.append({**base, **utm_cols, "method": method, "line_uid": uid, "trk_id": trk.get(uid, ""), "status": status, "http_status": res["status"] if res else 0, "line_request_id": (res or {}).get("request_id") or (res or {}).get("accepted_request_id", ""), "retry_key": retry_key, "error_message": err or ("" if status == "success" else c.error_text(res)), "messages_json": json.dumps(rendered, ensure_ascii=False)[:60000] if rendered is not None else ""})

    notify_off = payload.get("notificationDisabled", False) is True
    if personalized:
        def push(row):
            uid = row["line_uid"]
            key = c.new_retry_key()
            try:
                rendered = render_messages(messages, row, tracking, trk.get(uid, ""))
            except ValueError as e:
                return uid, None, key, None, str(e)
            res = c.line_request("POST", c.LINE_API + "/v2/bot/message/push", token, {"to": uid, "messages": rendered, "notificationDisabled": notify_off}, retry_key=key)
            return uid, res, key, rendered, ""

        with ThreadPoolExecutor(max_workers=int(settings.get("max_workers", 10))) as pool:
            for uid, res, key, rendered, err in pool.map(push, rows):
                record(uid, "push", res, key, rendered, err)
    else:
        rendered = render_messages(messages, {}, tracking, "")
        uids = [r["line_uid"] for r in rows]
        for i in range(0, len(uids), MULTICAST_MAX):
            batch, key = uids[i:i + MULTICAST_MAX], c.new_retry_key()
            res = c.line_request("POST", c.LINE_API + "/v2/bot/message/multicast", token, {"to": batch, "messages": rendered, "notificationDisabled": notify_off}, retry_key=key)
            for uid in batch:
                record(uid, "multicast", res, key, rendered if uid == batch[0] else None)

    c.write_rows(client, db, store, results)
    if mapping_on:
        c.write_rows(client, db, mapping_table, [{"time": base["time"], "line_uid": uid, "trk_id": key, "creative_id": creative_id, "first_seen_at": base["sent_at"]} for uid, key in trk.items()])
    sent = sum(1 for r in results if r["status"] == "success")
    failed = len(results) - sent
    print(f"送信完了: 成功 {sent} 件 / 失敗 {failed} 件 → {db}.{store}")
    try:
        import digdag  # noqa: WPS433

        digdag.env.store({"lw_sent": sent, "lw_failed": failed})
    except ImportError:
        pass
    if failed and (run_mode == "test" or sent == 0):
        raise c.SendAbort(f"送信に失敗した宛先があります（{failed} 件）。{store} の error_message を確認してください")
