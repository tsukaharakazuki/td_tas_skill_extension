"""Synthetic, offline regression coverage for the Beefree inspection/converter CLI."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "beefree_to_design.py"


def mod(kind, descriptor):
    return {"type": "mailup-bee-newsletter-modules-" + kind, "descriptor": descriptor}


def txt(source, color="#555555"):
    return mod("text", {"text": {"html": source, "style": {"color": color}}})


def img(src, alt="", href=""):
    return mod("image", {"image": {"src": src, "alt": alt, "href": href}, "style": {"padding-top": "0px"}})


def row(*columns, bg="transparent"):
    return {"columns": [{"grid-columns": 12 / len(columns), "modules": list(c)} for c in columns],
            "content": {"style": {"background-color": bg}}}


def response(rows, plaintext="Original TXT"):
    return [{"data": {"id": "synthetic-template", "type": "emailTemplates", "attributes": {
        "name": "synthetic-source", "editorType": "beefree", "subjectTemplate": "件名", "preheaderTemplate": None,
        "htmlTemplate": "<html><body>Completed source</body></html>", "plaintextTemplate": plaintext,
        "beefreeJson": {"page": {"body": {"container": {"style": {"background-color": "#FFFFFF"}},
                                            "content": {"computedStyle": {"linkColor": "#0068A5", "messageBackgroundColor": "transparent"}}},
                                   "rows": rows}}}}}]


def attributes(payload):
    return (payload[0] if isinstance(payload, list) else payload)["data"]["attributes"]


class BeefreeToDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("beefree_converter_under_test", SCRIPT)
        cls.converter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.converter)

    def invoke(self, source, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), str(source), *map(str, args)], capture_output=True, text=True)

    def run_payload(self, payload):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory, "source.json"), Path(directory, "design.json")
            source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            before = source.read_bytes()
            result = self.invoke(source, "--output", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(source.read_bytes(), before)
            return json.loads(result.stdout), json.loads(out.read_text(encoding="utf-8"))

    def run_conv(self, rows, **kwargs):
        return self.run_payload(response(rows, **kwargs))

    def inspect_payload(self, payload):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source.json")
            source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            before = {p.name: p.read_bytes() for p in Path(directory).iterdir()}
            result = self.invoke(source, "--inspect")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({p.name: p.read_bytes() for p in Path(directory).iterdir()}, before)
            return json.loads(result.stdout)

    def assert_rejected(self, payload, message=None):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory, "source.json"), Path(directory, "design.json")
            source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            for args in [("--inspect",), ("--output", str(out))]:
                result = self.invoke(source, *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Traceback", result.stderr)
                if message:
                    self.assertIn(message, result.stderr)
            self.assertFalse(out.exists())

    def test_maps_modules_to_blocks(self):
        rows = [
            row([mod("html", {"html": {"html": '<div class="preheader" style="display:none">プレ</div>'}})]),
            row([img("https://assets.test/logo.png", "LOGO")], [txt("<p>右の文</p>")]),
            row([txt('<p><strong>太字</strong><br/>次の行 <a href="https://shop.test/a">リンク</a></p>')]),
            row([img("https://assets.test/1.png", href="https://shop.test/1")], [img("https://assets.test/2.png", href="https://shop.test/2")]),
            row([mod("button", {"button": {"href": "https://shop.test/b", "label": "<p>押す　　</p>", "style": {"background-color": "#847b7b", "color": "#ffffff", "border-radius": "4px"}}})]),
            row([mod("divider", {"divider": {"style": {"border-top": "1px solid #BBBBBB"}}})]),
            row([txt('<p><span style="font-size:20px;color:#0068a5">見出し</span></p>')]),
            row([txt('<p>注意</p><p>配信停止は<a href="https://shop.test/unsub">こちら</a><br/><br/>COMPANY</p>')], bg="#ece8e8"),
        ]
        report, design = self.run_conv(rows)
        blocks = design["blocks"]
        self.assertEqual([b["type"] for b in blocks], ["header", "text", "text", "products", "button", "divider", "heading", "footer"])
        self.assertEqual(report["preheader"], "プレ")
        self.assertEqual(blocks[2]["text"], "**太字**\n次の行 [リンク](https://shop.test/a)")
        self.assertEqual(blocks[4]["label"], "押す")
        self.assertEqual(blocks[6]["color"], "#0068a5")
        self.assertEqual(blocks[7]["unsubscribeUrl"], "https://shop.test/unsub")
        self.assertEqual(blocks[7]["bg"], "#ece8e8")
        self.assertEqual(blocks[7]["company"], "COMPANY")
        self.assertEqual(design["settings"]["plaintext"], "Original TXT")
        self.assertEqual(len({b["id"] for b in blocks}), len(blocks))
        self.assertTrue(report["plaintext_kept"])
        self.assertEqual(design["settings"]["contentBg"], "#ffffff")
        self.assertEqual(design["settings"]["accent"], "#0068a5")

    def test_warns_on_broken_social_and_missing_footer(self):
        social = mod("social", {"iconsList": {"icons": [{"name": "Social", "image": {"alt": "Social", "href": "httphttps://social.test/a", "src": "https://assets.test/placeholder.png"}}]}})
        report, design = self.run_conv([row([social])])
        self.assertEqual(design["blocks"][0]["type"], "html")
        self.assertIn("httphttps://social.test/a", design["blocks"][0]["html"])
        self.assertTrue(any("SNS" in w for w in report["warnings"]))
        self.assertTrue(any("フッター" in w for w in report["warnings"]))

    def test_rejects_empty_beefree_json(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory, "source.json"), Path(directory, "design.json")
            source.write_text(json.dumps(response([])), encoding="utf-8")
            result = self.invoke(source, "--output", out)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("reuse-html", result.stderr)
            self.assertFalse(out.exists())

    def test_inspect_uses_template_field_names_and_counts_rows(self):
        payload = response([row([txt("<p>a</p>")]), row([img("https://assets.test/1.png")])])
        attrs = attributes(payload)
        attrs.update({"subject": "wrong", "preheader": "wrong", "html": "wrong", "preheaderTemplate": "Correct preview"})
        info = self.inspect_payload(payload)
        self.assertEqual(info["subjectTemplate"], "件名")
        self.assertEqual(info["preheaderTemplate"], "Correct preview")
        self.assertEqual(info["htmlTemplate_chars"], len(attrs["htmlTemplate"]))
        self.assertEqual(info["plaintextTemplate_chars"], len(attrs["plaintextTemplate"]))
        self.assertEqual(info["beefreeJson"]["type"], "dict")
        self.assertEqual(info["beefreeJson"]["rows"], 2)
        self.assertEqual(info["beefreeJson"]["modules"], 2)
        self.assertEqual(info["beefreeJson"]["module_types"], {"text": 1, "image": 1})
        self.assertGreater(info["beefreeJson"]["json_chars"], 100)
        self.assertEqual(info["decision"], "blocks")

    def test_inspect_accepts_string_beefree_json(self):
        payload = response([row([txt("<p>a</p>")])])
        attrs = attributes(payload)
        attrs["beefreeJson"] = json.dumps(attrs["beefreeJson"])
        info = self.inspect_payload(payload)
        self.assertEqual(info["beefreeJson"]["type"], "str")
        self.assertEqual(info["beefreeJson"]["rows"], 1)
        self.assertEqual(info["decision"], "blocks")
        report, design = self.run_payload(payload)
        self.assertEqual(report["source"]["beefreeJson"]["type"], "str")
        self.assertEqual(design["blocks"][0]["text"], "a")

    def test_inspect_falls_back_to_html_or_stop(self):
        payload = response([])
        self.assertEqual(self.inspect_payload(payload)["decision"], "reuse-html")
        for value in ("", " \n\t ", None):
            attributes(payload)["htmlTemplate"] = value
            self.assertEqual(self.inspect_payload(payload)["decision"], "stop")

    def test_standalone_response_matches_one_element_array(self):
        payload = response([row([txt("<p>Standalone</p>")])])
        self.assertEqual(self.inspect_payload(payload), self.inspect_payload(payload[0]))
        array_report, array_design = self.run_payload(payload)
        single_report, single_design = self.run_payload(payload[0])
        array_report.pop("output")
        single_report.pop("output")
        self.assertEqual(array_report, single_report)
        self.assertEqual(array_design, single_design)

    def test_blocks_without_completed_html(self):
        payload = response([row([txt("<p>Structured content only</p>")])])
        attributes(payload).pop("htmlTemplate")
        info = self.inspect_payload(payload)
        self.assertEqual(info["decision"], "blocks")
        self.assertEqual(info["htmlTemplate_chars"], 0)
        report, design = self.run_payload(payload)
        self.assertEqual(report["source"], info)
        self.assertEqual(design["blocks"][0]["text"], "Structured content only")

    def test_unsupported_only_and_all_empty_never_fake_success(self):
        cases = [
            [row([mod("unknown", {"secret": "unconverted"})])],
            [row([txt("<p> \n<br> </p>"), mod("html", {"html": {"html": "<div></div>"}}), img("")])],
            [row([mod("html", {"html": {"html": '<div style="display:none">Only preheader</div>'}})])],
            [{"columns": []}],
            [row([])],
        ]
        for rows in cases:
            with self.subTest(rows=rows):
                payload = response(rows)
                info = self.inspect_payload(payload)
                self.assertEqual(info["decision"], "reuse-html")
                self.assertEqual(info["beefreeJson"]["usable_modules"], 0)
                self.assertTrue(info["warnings"])
                attributes(payload)["htmlTemplate"] = None
                self.assertEqual(self.inspect_payload(payload)["decision"], "stop")
                with tempfile.TemporaryDirectory() as directory:
                    source, out = Path(directory, "r.json"), Path(directory, "d.json")
                    source.write_text(json.dumps(payload), encoding="utf-8")
                    self.assertNotEqual(self.invoke(source, "--output", out).returncode, 0)
                    self.assertFalse(out.exists())

    def test_rejects_campaigns_wrappers_and_wrong_resource_shapes(self):
        payload = response([row([txt("<p>content</p>")])])
        campaign = copy.deepcopy(payload)
        campaign[0]["data"]["type"] = "emailCampaigns"
        for value in (campaign, {"result": payload[0]}, [], payload * 2, [None], {"data": []}, {"data": None},
                      {"data": {"type": "emailTemplates", "attributes": None}},
                      {"data": {"type": "emailTemplates", "attributes": []}}):
            with self.subTest(value=value):
                self.assert_rejected(value)

    def test_malformed_nested_types_fail_clearly(self):
        def mutate(path, value):
            payload = response([row([txt("<p>content</p>")])])
            target = attributes(payload)
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            return payload
        cases = [
            (["subjectTemplate"], {}), (["htmlTemplate"], []), (["plaintextTemplate"], 12),
            (["beefreeJson"], []), (["beefreeJson", "page"], []), (["beefreeJson", "page"], None),
            (["beefreeJson", "page", "rows"], {}), (["beefreeJson", "page", "rows"], None),
            (["beefreeJson", "page", "rows", 0], None),
            (["beefreeJson", "page", "rows", 0, "columns"], {}),
            (["beefreeJson", "page", "rows", 0, "columns"], None),
            (["beefreeJson", "page", "rows", 0, "columns", 0], "bad"),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "grid-columns"], "6"),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "modules"], {}),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "modules"], None),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "modules", 0], []),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "modules", 0, "type"], {}),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "modules", 0, "descriptor"], []),
            (["beefreeJson", "page", "rows", 0, "columns", 0, "modules", 0, "descriptor", "text", "html"], {}),
        ]
        for path, value in cases:
            with self.subTest(path=path):
                self.assert_rejected(mutate(path, value), "must be")
        self.assert_rejected(response([row([mod("social", {"iconsList": {"icons": [None]}})])]), "must be")

    def test_invalid_json_never_echoes_private_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source.json")
            source.write_text('{"PRIVATE_SYNTHETIC_MARKER":', encoding="utf-8")
            result = self.invoke(source, "--inspect")
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("PRIVATE_SYNTHETIC_MARKER", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            payload = response([])
            attributes(payload)["beefreeJson"] = '{"PRIVATE_SYNTHETIC_MARKER":'
            source.write_text(json.dumps(payload), encoding="utf-8")
            result = self.invoke(source, "--inspect")
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("PRIVATE_SYNTHETIC_MARKER", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_refuses_existing_output_and_source_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory, "source.json"), Path(directory, "design.json")
            source.write_text(json.dumps(response([row([txt("<p>content</p>")])])), encoding="utf-8")
            out.write_text("DO NOT CHANGE", encoding="utf-8")
            for target in (out, source):
                before = target.read_bytes()
                result = self.invoke(source, "--output", target)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("never overwritten", result.stderr)
                self.assertEqual(target.read_bytes(), before)
            linked = Path(directory, "linked.json")
            linked.symlink_to(out)
            self.assertNotEqual(self.invoke(source, "--output", linked).returncode, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), "DO NOT CHANGE")

    def test_refuses_output_inside_work_folder(self):
        # Regression: writing to mail-edit/<draft>/work/design.json made the editor show the blank starter.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source.json")
            source.write_text(json.dumps(response([row([txt("<p>content</p>")])])), encoding="utf-8")
            work = Path(directory, "mail-edit", "draft", "work")
            work.mkdir(parents=True)
            result = self.invoke(source, "--output", work / "design.json")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("work/", result.stderr)
            self.assertIn("reuse", result.stderr)
            self.assertEqual(list(work.iterdir()), [])
            ok = self.invoke(source, "--output", work.parent / "design.json")
            self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_inspect_is_write_free_and_modes_are_exclusive(self):
        payload = response([row([txt("<p>content</p>")])])
        self.inspect_payload(payload)
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory, "r.json"), Path(directory, "design.json")
            source.write_text(json.dumps(payload), encoding="utf-8")
            self.assertNotEqual(self.invoke(source).returncode, 0)
            self.assertNotEqual(self.invoke(source, "--inspect", "--output", out).returncode, 0)
            self.assertFalse(out.exists())

    def test_invalid_links_and_placeholders_are_preserved_not_repaired(self):
        bad = "javascript:alert(1)"
        placeholder = "https://"
        rows = [row([mod("button", {"button": {"label": "Danger", "href": bad}}),
                     img("https://assets.test/one.png", href="httphttps://shop.test/item"),
                     txt('<p><a href="broken:target">Bad link</a></p>'),
                     mod("button", {"button": {"label": "Placeholder", "href": placeholder}}),
                     mod("button", {"button": {"label": "Missing"}})])]
        report, design = self.run_conv(rows)
        self.assertEqual(design["blocks"][0]["href"], bad)
        self.assertEqual(design["blocks"][1]["href"], "httphttps://shop.test/item")
        self.assertIn("broken:target", design["blocks"][2]["text"])
        self.assertEqual(design["blocks"][3]["href"], placeholder)
        self.assertEqual(design["blocks"][4]["href"], "")
        self.assertGreaterEqual(sum("URL" in warning for warning in report["warnings"]), 5)

    def test_social_liquid_link_expressions_are_not_entity_encoded(self):
        href = '{{profile.social_url | default: "https://social.test/profile"}}'
        social = mod("social", {"iconsList": {"icons": [{"name": "Social", "image": {"href": href, "src": "https://assets.test/social.png"}}]}})
        _, design = self.run_conv([row([social])])
        source = design["blocks"][0]["html"]
        self.assertIn(href, source)
        self.assertNotIn("&quot;https://social.test", source)
        self.assertEqual(self.converter.probe(source).links, [href])

    def test_approximation_and_ignored_content_are_reported(self):
        rows = [row([txt('<p><span style="font-size:12px;color:#ff0000">Red</span> Body</p>'), mod("unknown", {})]),
                row([txt("<p>Column one</p>")], [txt("<p>Column two</p>")])]
        report, _ = self.run_conv(rows)
        self.assertTrue(any("近似変換" in w and "600px" in w for w in report["warnings"]))
        self.assertTrue(any("文字色" in w for w in report["warnings"]))
        self.assertTrue(any("縦" in w for w in report["warnings"]))
        self.assertTrue(any("未対応" in item["note"] and item["block"] == "(ignored)" for item in report["map"]))
        self.assertTrue(all(set(item) == {"source", "block", "id", "note"} for item in report["map"]))

    def test_hidden_preheader_does_not_swallow_visible_custom_html(self):
        source = '<div>Visible before <span style="display:none">Hidden nested</span><br>Visible after</div>'
        report, design = self.run_conv([row([mod("html", {"html": {"html": source}})])])
        self.assertIsNone(report["preheader"])
        self.assertEqual(design["blocks"][0]["html"], source)
        for hidden in ('<div class="preheader">Preview one</div>',
                       '<div style="display:none"><span>Preview two</span></div>',
                       '<div style="display: NONE !important"><span>Preview three</span></div>'):
            report, design = self.run_conv([row([mod("html", {"html": {"html": hidden}}), txt("<p>Visible</p>")])])
            self.assertIn("Preview", report["preheader"])
            self.assertEqual([b["type"] for b in design["blocks"]], ["text"])

    def test_preheader_template_takes_precedence_and_reports_omission(self):
        payload = response([row([mod("html", {"html": {"html": '<div style="display:none">Different preview</div>'}}), txt("<p>Visible</p>")])])
        attributes(payload)["preheaderTemplate"] = "Exact source preview"
        report, _ = self.run_payload(payload)
        self.assertEqual(report["preheader"], "Exact source preview")
        self.assertTrue(any("preheaderTemplate" in w for w in report["warnings"]))

    def test_rich_text_void_elements_do_not_leak_styles(self):
        rich = self.converter.RichText()
        rich.feed('<p>A<br style="color:#ff0000">B<wbr style="font-size:30px">C<br/>D</p><p>E</p>')
        runs = [run for paragraph in rich.paras for run in paragraph]
        self.assertTrue(all(not state["color"] and not state["size"] for _, state in runs))
        self.assertEqual(self.converter.paras_to_markdown([p for p in rich.paras if p]), "A\nBC\nD\n\nE")
        _, design = self.run_conv([row([txt('<p><strong>A<br>B</strong> C</p>')])])
        self.assertEqual(design["blocks"][0]["text"], "**A**\n**B** C")

    def test_product_grouping_never_drops_extra_text_or_links(self):
        cases = [
            '<p>Title</p><p>Extra paragraph</p>',
            '<p>Title <a href="https://shop.test/extra">Extra linked text</a></p>',
        ]
        for source in cases:
            with self.subTest(source=source):
                report, design = self.run_conv([row([img("https://assets.test/1.png"), txt(source)], [img("https://assets.test/2.png"), txt("<p>Other title</p>")])])
                encoded = json.dumps(design, ensure_ascii=False)
                self.assertIn("Title", encoded)
                self.assertIn("Extra", encoded)
                if "href" in source:
                    self.assertIn("https://shop.test/extra", encoded)
                    self.assertNotIn("products", [b["type"] for b in design["blocks"]])
                    self.assertTrue(any("縦" in w for w in report["warnings"]))
                else:
                    self.assertEqual(design["blocks"][0]["type"], "products")
                    self.assertIn("Extra paragraph", design["blocks"][0]["items"][0]["title"])
        # Image alt is meaningful too and cannot be overwritten by an unrelated product title.
        _, design = self.run_conv([row([img("https://assets.test/a.png", "Distinct ALT"), txt("<p>Distinct title</p>")], [img("https://assets.test/b.png")])])
        self.assertIn("Distinct ALT", json.dumps(design))
        self.assertIn("Distinct title", json.dumps(design))

    def test_products_over_nine_split_without_loss(self):
        columns = [[img(f"https://assets.test/{n}.png", href=f"https://shop.test/{n}"), txt(f"<p>Product {n}</p>")] for n in range(11)]
        report, design = self.run_conv([row(*columns)])
        blocks = design["blocks"]
        self.assertEqual([b["type"] for b in blocks], ["products", "products"])
        self.assertEqual([len(b["items"]) for b in blocks], [9, 2])
        self.assertEqual([it["title"] for b in blocks for it in b["items"]], [f"Product {n}" for n in range(11)])
        self.assertTrue(any("3 列" in w for w in report["warnings"]))
        self.assertTrue(any("分割" in w for w in report["warnings"]))

    def test_plaintext_nonempty_is_exact_static_and_empty_allows_generation(self):
        for plaintext in ("  Original\r\nTXT with spaces  ", "", " \n\t", None):
            with self.subTest(plaintext=plaintext):
                report, design = self.run_conv([row([txt("<p>Body</p>")])], plaintext=plaintext)
                kept = bool(plaintext and plaintext.strip())
                self.assertEqual(report["plaintext_kept"], kept)
                self.assertEqual(design["settings"]["plaintext"], plaintext if kept else None)
                self.assertEqual(any("自動更新されません" in w for w in report["warnings"]), kept)

    def test_footer_keeps_other_links_and_trailing_text(self):
        source = '<p>Information</p><p>配信停止は<a href="https://shop.test/unsub">こ<strong>ちら</strong></a>。<a href="https://shop.test/privacy">Privacy</a><br>Address</p>'
        report, design = self.run_conv([row([txt(source)])])
        footer = design["blocks"][0]
        self.assertEqual(footer["type"], "footer")
        self.assertEqual(footer["unsubscribeLabel"], "こちら")
        self.assertIn("Privacy", footer["company"])
        self.assertIn("https://shop.test/privacy", footer["company"])
        self.assertIn("Address", footer["company"])
        self.assertEqual(report["blocks"], 1)

    def test_unrepresentable_rich_links_and_embedded_media_keep_html(self):
        for source in ('<p><a href="javascript:alert(1)">Keep target</a></p>',
                       '<p><a href="https://shop.test/a b">Keep spaces</a></p>',
                       '<p><a href="https://shop.test/a">[Keep label]</a></p>',
                       '<p>Before<img src="https://assets.test/inline.png" alt="inline">After</p>',
                       '<p>A **literal** marker &lt; text</p>',
                       '<p>A literal [label](https://shop.test) in HTML text</p>'):
            with self.subTest(source=source):
                _, design = self.run_conv([row([txt(source)])])
                self.assertEqual(design["blocks"][0]["type"], "html")
                self.assertEqual(design["blocks"][0]["html"], source)

    def test_null_optional_styles_and_nonstring_colors_are_safe(self):
        payload = response([row([txt("<p>Body</p>", {"unexpected": "color"}), mod("button", {"button": {"label": "Button", "href": "https://shop.test/", "style": None}, "style": None})], bg={"unexpected": "background"})])
        body = attributes(payload)["beefreeJson"]["page"]["body"]
        body["container"]["style"]["background-color"] = ["#112233"]
        body["content"]["computedStyle"]["messageBackgroundColor"] = {"unexpected": "color"}
        report, design = self.run_payload(payload)
        self.assertEqual(report["blocks"], 2)
        self.assertEqual(design["settings"]["bg"], "#ffffff")
        self.assertEqual(design["blocks"][0]["color"], "")
        self.assertEqual(self.converter.color_of({"color": "#123456"}), "")

    def test_import_and_direct_functions_do_not_mutate_source_or_write(self):
        attrs = attributes(response([row([txt("<p>Body</p>")])]))
        before = copy.deepcopy(attrs)
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, "-I", "-c",
                                     "import importlib.util,sys; s=importlib.util.spec_from_file_location('converter',sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)", str(SCRIPT)],
                                    cwd=directory, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.assertEqual(result.stdout, "")
        self.converter.inspect(attrs)
        self.converter.convert(attrs)
        self.assertEqual(attrs, before)

    def test_generated_design_conforms_to_real_block_schema(self):
        # Exercise the actual JS lint instead of duplicating its supported keys/limits.
        rows = [row([txt("<p>Body</p>"), img("https://assets.test/a.png"),
                     mod("button", {"button": {"label": "Action", "href": "https://shop.test/action"}}),
                     mod("divider", {"divider": {}}), mod("spacer", {"spacer": {"style": {"height": "24px"}}}),
                     mod("html", {"html": {"html": "<p>Custom</p>"}}),
                     txt('<p>配信停止は<a href="https://shop.test/unsub">こちら</a></p>')]),
                row([img("https://assets.test/1.png")], [img("https://assets.test/2.png")])]
        _, design = self.run_conv(rows)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "design.json")
            path.write_text(json.dumps(design), encoding="utf-8")
            code = ("import fs from 'node:fs'; import {lintDesign,BLOCKS,contentFromDesign} from " + json.dumps((ROOT / "scripts/lib/blocks.mjs").as_uri()) + ";"
                    "const d=JSON.parse(fs.readFileSync(process.argv[1],'utf8'));"
                    "const extra=d.blocks.flatMap(b=>Object.keys(b).filter(k=>!['id','type',...BLOCKS[b.type].fields.map(f=>f[0])].includes(k)));"
                    "console.log(JSON.stringify({lint:lintDesign(d),extra,plaintext:contentFromDesign(d,'Subject').plaintext}));")
            result = subprocess.run(["node", "--input-type=module", "-e", code, str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            actual = json.loads(result.stdout)
            self.assertEqual(actual["lint"], [])
            self.assertEqual(actual["extra"], [])
            self.assertEqual(actual["plaintext"], "Original TXT")


    def test_row_and_column_background_reach_text_and_heading(self):
        # 行の背景が無くても全幅（container）の色を、列だけに色があるときは列の色を帯として引き継ぐ
        rows = [
            {"columns": [{"grid-columns": 12, "modules": [txt('<p style="font-size:22px"><strong>TOPICS</strong></p>')]}],
             "content": {"style": {"background-color": "transparent"}},
             "container": {"style": {"background-color": "#9b9b9b"}}},
            {"columns": [{"grid-columns": 6, "modules": [txt("<p>左の文章</p>")], "style": {"background-color": "#dddddd"}},
                         {"grid-columns": 6, "modules": [txt("<p>右の文章</p>")], "style": {"background-color": "transparent"}}],
             "content": {"style": {"background-color": "transparent"}}},
        ]
        _, design = self.run_conv(rows)
        heading = next(b for b in design["blocks"] if "TOPICS" in b.get("text", ""))
        self.assertEqual(heading["type"], "heading")
        self.assertEqual(heading["bg"], "#9b9b9b")
        left = next(b for b in design["blocks"] if "左の文章" in b.get("text", ""))
        self.assertEqual(left["bg"], "#dddddd")
        right = next(b for b in design["blocks"] if "右の文章" in b.get("text", ""))
        self.assertEqual(right["bg"], "")

    def test_real_unsubscribe_url_is_kept_without_confirmation_warning(self):
        # 元テンプレートの実 URL はそのまま引き継ぐ。利用者に毎回確認を求める警告は出さない
        report, design = self.run_conv([row([txt('<p>Information</p><p>配信停止は<a href="https://shop.test/mail/optout?id=1">こちら</a></p>')])])
        footer = design["blocks"][0]
        self.assertEqual(footer["type"], "footer")
        self.assertEqual(footer["unsubscribeUrl"], "https://shop.test/mail/optout?id=1")
        self.assertFalse(any("サンプル" in w for w in report["warnings"]), report["warnings"])
        self.assertFalse(any("配信停止" in w and "確認" in w for w in report["warnings"]), report["warnings"])

    def test_footer_trims_url_without_losing_link_label(self):
        # 前後に空白がある href は通常の変換では安全のため HTML として保持する。
        # footer 自体の strip 処理でもリンク範囲がずれないことを独立に確認する。
        converter = self.converter.Converter()
        paras, align = self.converter.parse_rich('<p>配信停止は<a href="  https://mail.test/off  ">こちら</a>。発行元</p>', {})
        converter.footer('フッター', paras, paras[0], align, '', '')
        footer = converter.blocks[0]
        self.assertEqual(footer['unsubscribeUrl'], 'https://mail.test/off')
        self.assertEqual(footer['unsubscribeLabel'], 'こちら')
        self.assertIn('発行元', footer['company'])

    def test_sample_unsubscribe_url_is_warned(self):
        report, design = self.run_conv([row([txt('<p>Information</p><p>配信停止は<a href="https://example.com/unsub">こちら</a></p>')])])
        self.assertEqual(design["blocks"][0]["type"], "footer")
        self.assertTrue(any("サンプルか不正な形です" in w for w in report["warnings"]), report["warnings"])


if __name__ == "__main__":
    unittest.main()
