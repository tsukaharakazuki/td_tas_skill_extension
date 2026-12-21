"""Rich menu setup and linking for td-wf-line-creator (py>).

prepare(): guard the audience, create (or reuse) the rich menus, upload their images, create aliases for tab
switching, and store the initial rich_menu_id for the next task. With link_method=api it also links (or unlinks)
the audience with the bulk API. With link_method=connector the dig links through the LINE Messaging connector.
"""
import datetime
import os
import struct
import urllib.request

try:
    from common import lw_common as c
except ImportError:  # pragma: no cover
    import lw_common as c

BULK_MAX = 500
IMAGE_MAX = 1_000_000


def image_size(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        return "image/png", *struct.unpack(">II", data[16:24])
    if data[:3] == b"\xff\xd8\xff":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                break
            marker = data[i + 1]
            length = int.from_bytes(data[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2) and length >= 7:
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return "image/jpeg", w, h
            i += 2 + length
    raise c.SendAbort("リッチメニュー画像はJPEG / PNGにしてください")


def fetch_image(url, width, height):
    if not url.startswith("https://"):
        raise c.SendAbort("リッチメニュー画像のURLはhttpsにしてください")
    req = urllib.request.Request(url, headers={"User-Agent": "td-wf-line-creator"})
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - https enforced above
        data = resp.read(IMAGE_MAX + 1)
    if len(data) > IMAGE_MAX:
        raise c.SendAbort("リッチメニュー画像は1MB以下にしてください")
    ctype, w, h = image_size(data)
    if (w, h) != (width, height):
        raise c.SendAbort(f"画像の寸法 {w}x{h} がメニュー定義 {width}x{height} と一致しません")
    return data, ctype


def prepare(run_mode, creative_id, lw, creative_dir, link_method="connector", action="link", session_id=""):
    db = c.safe_ident(lw["main_db"], "main_db")
    store = c.safe_ident(lw.get("store_table", "store_messaging_api"), "store_table")
    registry = c.safe_ident(lw.get("registry_table", "store_richmenu_registry"), "registry_table")
    audience_table = c.safe_ident(f"lw_aud_{creative_id}_{run_mode}", "audience table")
    spec = c.load_json(os.path.join(creative_dir, "richmenu.json"))
    settings = c.load_json(os.path.join(creative_dir, "creative.json"))
    test_uids = c.load_json(os.path.join(creative_dir, "test_recipients.json")).get("line_uids", []) if run_mode == "test" else []
    if spec.get("creativeId") != creative_id or settings.get("creative_id") != creative_id:
        raise c.SendAbort("creative_id がファイルと一致しません")
    if action not in ("link", "unlink"):
        raise c.SendAbort("action は link か unlink です")
    token = c.env("LINE_CHANNEL_ACCESS_TOKEN")
    client = c.td_client(db)

    rows, invalid = c.load_audience(client, db, audience_table)
    print(f"対象: {len(rows)} 件（不正・重複のline_uidを除外: {invalid} 件） mode={run_mode} action={action}")
    c.guard_audience(rows, run_mode, settings, test_uids)

    now = datetime.datetime.now(datetime.timezone.utc)
    jst = now.astimezone(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S")
    menu_ids = {}
    if action == "link":
        try:
            known = c.query_rows(client, f"SELECT symbolic_id, rich_menu_id FROM {db}.{registry} WHERE creative_id = {c.sql_str(creative_id)} AND design_sha = {c.sql_str(spec.get('designSha', ''))} ORDER BY time DESC")
        except Exception as e:  # noqa: BLE001 - first run
            print("登録済みメニューの確認をスキップしました（初回の可能性）:", type(e).__name__)
            known = []
        for row in known:
            sid, rid = row.get("symbolic_id"), row.get("rich_menu_id")
            if sid in menu_ids or not rid:
                continue
            if c.ok(c.line_request("GET", f"{c.LINE_API}/v2/bot/richmenu/{rid}", token)):
                menu_ids[sid] = rid
        created = []
        for menu in spec["menus"]:
            sid = menu["symbolicId"]
            if sid in menu_ids:
                print(f"{sid}: 既存のリッチメニューを再利用します")
                continue
            res = c.line_request("POST", c.LINE_API + "/v2/bot/richmenu/validate", token, menu["create"])
            if not c.ok(res):
                raise c.SendAbort(f"{sid}: リッチメニュー定義の検証で停止しました: " + c.error_text(res))
            data, ctype = fetch_image(menu["imageUrl"], menu["create"]["size"]["width"], menu["create"]["size"]["height"])
            res = c.line_request("POST", c.LINE_API + "/v2/bot/richmenu", token, menu["create"])
            if not c.ok(res):
                raise c.SendAbort(f"{sid}: リッチメニューの作成に失敗しました: " + c.error_text(res))
            rid = res["body"]["richMenuId"]
            res = c.line_request("POST", f"{c.LINE_DATA_API}/v2/bot/richmenu/{rid}/content", token, raw=data, content_type=ctype)
            if not c.ok(res):
                raise c.SendAbort(f"{sid}: 画像のアップロードに失敗しました（作成済みID {rid}）: " + c.error_text(res))
            menu_ids[sid] = rid
            created.append({"time": int(now.timestamp()), "created_at": jst, "creative_id": creative_id, "design_sha": spec.get("designSha", ""), "plan_id": spec.get("planId", ""), "symbolic_id": sid, "alias": menu.get("alias", ""), "rich_menu_id": rid, "run_mode": run_mode})
        c.write_rows(client, db, registry, created)
        own = set(menu_ids.values()) | {r.get("rich_menu_id") for r in known}
        if len(spec["menus"]) > 1:
            for menu in spec["menus"]:
                alias, rid = menu["alias"], menu_ids[menu["symbolicId"]]
                cur = c.line_request("GET", f"{c.LINE_API}/v2/bot/richmenu/alias/{alias}", token)
                if cur and cur["status"] == 404:
                    res = c.line_request("POST", c.LINE_API + "/v2/bot/richmenu/alias", token, {"richMenuAliasId": alias, "richMenuId": rid})
                elif c.ok(cur) and cur["body"].get("richMenuId") == rid:
                    continue
                elif c.ok(cur) and cur["body"].get("richMenuId") in own:
                    res = c.line_request("POST", f"{c.LINE_API}/v2/bot/richmenu/alias/{alias}", token, {"richMenuId": rid})
                else:
                    raise c.SendAbort(f"エイリアス {alias} は別のリッチメニューで使われています。別名にしてください")
                if not c.ok(res):
                    raise c.SendAbort(f"エイリアス {alias} の作成に失敗しました: " + c.error_text(res))
        initial = menu_ids[spec["menus"][0]["symbolicId"]]
    else:
        initial = ""

    try:
        import digdag  # noqa: WPS433

        digdag.env.store({"rich_menu_id": initial, "lw_richmenu_targets": len(rows)})
    except ImportError:
        pass
    print("初期表示のリッチメニューID:", initial or "（unlink）")
    if link_method != "api" or not rows:
        return
    results = []
    uids = [r["line_uid"] for r in rows]
    for i in range(0, len(uids), BULK_MAX):
        batch = uids[i:i + BULK_MAX]
        if action == "link":
            res = c.line_request("POST", c.LINE_API + "/v2/bot/richmenu/bulk/link", token, {"richMenuId": initial, "userIds": batch})
        else:
            res = c.line_request("POST", c.LINE_API + "/v2/bot/richmenu/bulk/unlink", token, {"userIds": batch})
        for uid in batch:
            results.append({"time": int(now.timestamp()), "sent_at": jst, "send_id": str(session_id), "creative_id": creative_id, "creative_name": spec.get("name", ""), "plan_id": spec.get("planId", ""), "design_sha": spec.get("designSha", ""), "run_mode": run_mode, "send_key": settings.get("send_key") or creative_id, "method": "richmenu_bulk_" + action, "line_uid": uid, "richmenu_id": initial, "status": "accepted" if c.ok(res) else "error", "http_status": res["status"] if res else 0, "line_request_id": (res or {}).get("request_id", ""), "error_message": "" if c.ok(res) else c.error_text(res)})
    c.write_rows(client, db, store, results)
    failed = sum(1 for r in results if r["status"] == "error")
    print(f"リッチメニュー {action}: 受付 {len(results) - failed} 件 / 失敗 {failed} 件（bulk APIは非同期で反映されます）")
    if failed:
        raise c.SendAbort(f"リッチメニューの {action} に失敗した宛先があります（{failed} 件）")
