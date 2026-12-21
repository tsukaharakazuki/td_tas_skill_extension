#!/usr/bin/env python3
"""Offline tests for the Workflow sender (no network, no TD). Run: python3 -I tests/test_wf.py"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "wf-template"))
from common import line_richmenu as rmod  # noqa: E402
from common import line_send as ls  # noqa: E402
from common import lw_common as c  # noqa: E402

UID1, UID2, UID3 = "U" + "a" * 32, "U" + "b" * 32, "U" + "c" * 32


class FakeClient:
    def __init__(self, rows, sent=()):
        self.rows, self.sent, self.written = rows, list(sent), []

    def query(self, sql):
        if "store_messaging_api" in sql:
            return {"columns": ["line_uid"], "data": [[u] for u in self.sent]}
        if "registry" in sql:
            return {"columns": ["symbolic_id", "rich_menu_id"], "data": []}
        cols = sorted({k for r in self.rows for k in r})
        return {"columns": cols, "data": [[r.get(k) for k in cols] for r in self.rows]}


class Base(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.dir = tempfile.TemporaryDirectory()
        self.cdir = Path(self.dir.name)
        self.orig = (c.td_client, c.line_request, c.write_rows, c.env)
        c.env = lambda name, required=True: {"LINE_CHANNEL_ACCESS_TOKEN": "tok", "LINE_MAPPING_SALT": "salt"}.get(name, "")
        self.written = []
        c.write_rows = lambda client, db, table, rows: self.written.append((table, rows)) or len(rows)
        self.status = 200

        def fake_request(method, url, token, body=None, retry_key=None, raw=None, content_type="application/json", attempts=5):
            self.calls.append((method, url, body, retry_key))
            if url.endswith("/v2/bot/richmenu"):
                return {"status": 200, "body": {"richMenuId": "richmenu-" + "1" * 32}, "request_id": "r"}
            if "/alias/" in url and method == "GET":
                return {"status": 404, "body": {}, "request_id": ""}
            st = self.status if "validate" not in url else 200
            return {"status": st, "body": {} if st == 200 else {"message": "bad"}, "request_id": "req"}
        c.line_request = fake_request

    def tearDown(self):
        c.td_client, c.line_request, c.write_rows, c.env = self.orig
        self.dir.cleanup()

    def files(self, messages, tracking=None, settings=None, uids=(UID1, UID2), personalized=True):
        (self.cdir / "messages.json").write_text(json.dumps({"creativeId": "sale", "name": "n", "planId": "P-1", "personalized": personalized, "tracking": tracking or {}, "messages": messages}))
        (self.cdir / "creative.json").write_text(json.dumps({"creative_id": "sale", "send_key": "k", "prod_send_enabled": False, "max_recipients": None, **(settings or {})}))
        (self.cdir / "test_recipients.json").write_text(json.dumps({"line_uids": list(uids)}))

    def run_send(self, rows, mode="test", sent=()):
        client = FakeClient(rows, sent)
        c.td_client = lambda db: client
        ls.send(mode, "sale", {"main_db": "line_crm"}, str(self.cdir), "s1", "a1")
        return client


class RenderTest(unittest.TestCase):
    def test_variables_default_and_url_encoding(self):
        msgs = [{"type": "text", "text": '{{ profile.name | default: "お客" }}様'}, {"type": "template", "altText": "a", "template": {"type": "buttons", "text": "t", "actions": [{"type": "uri", "label": "x", "uri": "https://shop.test.jp/p?q={{ profile.name }}"}]}}]
        out = ls.render_messages(msgs, {"name": "山田 太"}, {}, "")
        self.assertEqual(out[0]["text"], "山田 太様")
        self.assertIn("q=%E5%B1%B1%E7%94%B0%20%E5%A4%AA", out[1]["template"]["actions"][0]["uri"])
        self.assertEqual(ls.render_messages(msgs, {}, {}, "")[0]["text"], "お客様")

    def test_whole_url_column_must_be_https(self):
        msgs = [{"type": "image", "originalContentUrl": "{{ profile.img }}", "previewImageUrl": "{{ profile.img }}"}]
        self.assertEqual(ls.render_messages(msgs, {"img": "https://cdn.test.jp/a.jpg"}, {}, "")[0]["originalContentUrl"], "https://cdn.test.jp/a.jpg")
        with self.assertRaises(ValueError):
            ls.render_messages(msgs, {"img": "javascript:alert(1)"}, {}, "")

    def test_utm_mapping_domains_and_existing_params(self):
        tr = {"utm": {"enabled": True, "source": "line", "medium": "message", "campaign": "sale"}, "mapping": {"enabled": True, "param": "trk_id"}, "domains": ["*.test.jp"], "openExternalBrowser": True}
        msgs = [{"type": "imagemap", "baseUrl": "https://cdn.test.jp/im", "altText": "a", "baseSize": {"width": 1040, "height": 1040}, "actions": [{"type": "uri", "linkUri": "https://shop.test.jp/x?utm_source=keep#top", "area": {}}, {"type": "uri", "linkUri": "https://other.example.net/", "area": {}}, {"type": "uri", "linkUri": "tel:0312345678", "area": {}}]}]
        out = ls.render_messages(msgs, {}, tr, "abc123")[0]
        first = out["actions"][0]["linkUri"]
        self.assertIn("utm_source=keep", first); self.assertNotIn("utm_source=line", first)
        self.assertIn("utm_campaign=sale", first); self.assertIn("trk_id=abc123", first); self.assertIn("openExternalBrowser=1", first); self.assertTrue(first.endswith("#top"))
        self.assertEqual(out["actions"][1]["linkUri"], "https://other.example.net/")
        self.assertEqual(out["actions"][2]["linkUri"], "tel:0312345678")
        self.assertEqual(out["baseUrl"], "https://cdn.test.jp/im")

    def test_text_v2_escapes_braces_in_values(self):
        msgs = [{"type": "textV2", "text": "{e1} {{ profile.n }}", "substitution": {"e1": {"type": "emoji", "productId": "x", "emojiId": "001"}}}]
        self.assertEqual(ls.render_messages(msgs, {"n": "a{b}"}, {}, "")[0]["text"], "{e1} a{{b}}")

    def test_mapping_key_is_stable_and_not_uid(self):
        k = c.mapping_key(UID1, "salt")
        self.assertEqual(k, c.mapping_key(UID1, "salt")); self.assertNotIn(UID1, k); self.assertEqual(len(k), 32)
        self.assertNotEqual(k, c.mapping_key(UID1, "other"))


class SendTest(Base):
    def test_test_mode_validates_then_pushes_and_records(self):
        self.files([{"type": "text", "text": "hi {{ profile.n }}"}])
        self.run_send([{"line_uid": UID1, "n": "A"}, {"line_uid": UID2, "n": "B"}, {"line_uid": "bad"}])
        urls = [u for _, u, _, _ in self.calls]
        self.assertTrue(urls[0].endswith("/validate/push"))
        self.assertEqual(sum(u.endswith("/message/push") for u in urls), 2)
        self.assertTrue(all(k for _, u, _, k in self.calls if u.endswith("/message/push")))
        table, rows = self.written[0]
        self.assertEqual(table, "store_messaging_api"); self.assertEqual({r["status"] for r in rows}, {"success"}); self.assertEqual(rows[0]["run_mode"], "test")

    def test_test_mode_refuses_non_test_recipient(self):
        self.files([{"type": "text", "text": "hi"}], uids=(UID1,))
        with self.assertRaises(c.SendAbort):
            self.run_send([{"line_uid": UID1}, {"line_uid": UID3}])
        self.assertEqual(self.calls, [])

    def test_prod_requires_enable_and_cap(self):
        self.files([{"type": "text", "text": "hi"}])
        with self.assertRaises(c.SendAbort):
            self.run_send([{"line_uid": UID1}], mode="prod")
        self.files([{"type": "text", "text": "hi"}], settings={"prod_send_enabled": True, "max_recipients": 1})
        with self.assertRaises(c.SendAbort):
            self.run_send([{"line_uid": UID1}, {"line_uid": UID2}], mode="prod")
        self.assertEqual(self.calls, [])

    def test_prod_multicast_with_dedupe(self):
        self.files([{"type": "text", "text": "hi"}], settings={"prod_send_enabled": True, "max_recipients": 10}, personalized=False)
        self.run_send([{"line_uid": UID1}, {"line_uid": UID2}, {"line_uid": UID3}], mode="prod", sent=[UID1])
        multicast = [b for _, u, b, _ in self.calls if u.endswith("/multicast")]
        self.assertEqual(len(multicast), 1); self.assertEqual(sorted(multicast[0]["to"]), [UID2, UID3])

    def test_validate_failure_stops_before_delivery(self):
        self.files([{"type": "text", "text": "hi"}])
        orig = c.line_request
        c.line_request = lambda *a, **k: {"status": 400, "body": {"message": "invalid"}, "request_id": ""}
        try:
            with self.assertRaises(c.SendAbort):
                self.run_send([{"line_uid": UID1}])
        finally:
            c.line_request = orig
        self.assertEqual(self.written, [])

    def test_failed_push_fails_test_run(self):
        self.files([{"type": "text", "text": "hi"}])
        self.status = 400
        with self.assertRaises(c.SendAbort):
            self.run_send([{"line_uid": UID1}])
        self.assertEqual(self.written[0][1][0]["status"], "error")


class RichMenuTest(Base):
    def test_prepare_creates_menus_aliases_and_bulk_links(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (2500).to_bytes(4, "big") + (1686).to_bytes(4, "big") + b"\x00" * 20
        rmod.fetch_image = lambda url, w, h: (png, "image/png")
        menu = {"size": {"width": 2500, "height": 1686}, "selected": False, "name": "m", "chatBarText": "メニュー", "areas": []}
        (self.cdir / "richmenu.json").write_text(json.dumps({"creativeId": "sale", "designSha": "d", "menus": [{"symbolicId": "richmenu-1", "alias": "a", "imageUrl": "https://x/a.png", "create": menu}, {"symbolicId": "richmenu-2", "alias": "b", "imageUrl": "https://x/b.png", "create": menu}]}))
        (self.cdir / "creative.json").write_text(json.dumps({"creative_id": "sale"}))
        (self.cdir / "test_recipients.json").write_text(json.dumps({"line_uids": [UID1]}))
        client = FakeClient([{"line_uid": UID1}])
        c.td_client = lambda db: client
        rmod.prepare("test", "sale", {"main_db": "line_crm"}, str(self.cdir), "api", "link")
        urls = [u for _, u, _, _ in self.calls]
        self.assertEqual(sum(u.endswith("/v2/bot/richmenu") for u in urls), 2)
        self.assertEqual(sum(u.endswith("/richmenu/alias") for u in urls), 2)
        self.assertTrue(any(u.endswith("/bulk/link") for u in urls))
        self.assertEqual([t for t, _ in self.written], ["store_richmenu_registry", "store_messaging_api"])

    def test_image_size_check(self):
        with self.assertRaises(c.SendAbort):
            rmod.image_size(b"GIF89a....")


if __name__ == "__main__":
    unittest.main(verbosity=1)
