#!/usr/bin/env python3
"""Synthetic-only unit and CLI tests; no network or customer data."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extract = load("extract_email")
check = load("check_email")
HTML = '<html><head><meta charset="UTF-8"></head><body><p>こんにちは 🎉 {{profile.first_name}} &amp; お知らせ</p></body></html>'
OPT = 'https://mail.example.test/optout'
GOOD = '<html><head><meta charset="UTF-8"></head><body><p>お知らせ</p><a href="' + OPT + '">配信停止</a></body></html>'


def template(html=HTML):
    return {"data": {"id": "synthetic-id", "type": "email-template", "attributes": {"editorType": "beefree", "htmlTemplate": html}}}


def campaign(html=HTML):
    return {"data": {"type": "campaign", "attributes": {"emailContent": {"htmlTemplate": html}}}}


class ExtractionTests(unittest.TestCase):
    def test_template(self):
        html, meta = extract.extract_html(template())
        self.assertEqual(html, HTML)
        self.assertEqual(meta["source_kind"], "template")
        self.assertEqual(meta["source_editor_type"], "beefree")
        self.assertEqual(len(meta["sha256"]), 64)

    def test_campaign(self):
        html, meta = extract.extract_html(campaign())
        self.assertEqual(html, HTML)
        self.assertEqual(meta["html_path"], ".data.attributes.emailContent.htmlTemplate")

    def test_json_decodes_newlines_quotes_unicode_once(self):
        html = HTML.replace('<body>', '<body>\n').replace('</p>', '</p>\n')
        payload = json.loads(json.dumps(template(html), ensure_ascii=True))
        self.assertEqual(extract.extract_html(payload)[0], html)

    def test_crlf(self):
        self.assertEqual(extract.extract_html(template('<p>あ</p>\r\n<p>い</p>\r'))[0], '<p>あ</p>\n<p>い</p>\n')

    def test_auto_ambiguous(self):
        payload = template()
        payload['data']['attributes']['emailContent'] = {'htmlTemplate': HTML}
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(payload)
        self.assertEqual(extract.extract_html(payload, 'campaign')[1]['source_kind'], 'campaign')

    def test_wrong_kind_does_not_fallback(self):
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(template(), 'campaign')

    def test_missing_empty_nonstring(self):
        for value in [None, '', '  ', {}, 3]:
            with self.subTest(value=value), self.assertRaises(extract.ExtractionError):
                extract.extract_html(template(value), 'template')

    def test_beefree_json_not_html(self):
        payload = {'data': {'attributes': {'beefreeJson': {'page': {}}}}}
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(payload)

    def test_wrong_envelope(self):
        for payload in [[], {'data': []}, {'data': {}}, {'htmlTemplate': HTML}]:
            with self.subTest(payload=payload), self.assertRaises(extract.ExtractionError):
                extract.extract_html(payload)

    def test_extra_encoding_explicit_only(self):
        encoded = json.dumps(HTML, ensure_ascii=True)
        # Default decoding refuses an extra layer instead of emitting broken quoted HTML.
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(template(encoded))
        self.assertEqual(extract.extract_html(template(encoded), unwrap_html_json=True)[0], HTML)
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(template(), unwrap_html_json=True)

    def test_escaped_entity_document_not_unescaped(self):
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(template('&lt;html&gt;&lt;body&gt;本文&lt;/body&gt;&lt;/html&gt;'))

    def test_formatting_opt_in(self):
        html = r'<html>\n<body>\r\n<p>本文</p>\n</body>\n</html>'
        self.assertEqual(extract.extract_html(template(html))[0], html)
        new, meta = extract.extract_html(template(html), formatting_newlines=True)
        self.assertEqual(new, '<html>\n<body>\n<p>本文</p>\n</body>\n</html>')
        self.assertEqual(meta['remaining_literal_newlines'], 0)
        self.assertEqual(meta['formatting_text_nodes_normalized'], 4)

    def test_dont_change_attributes_script_css_comments_pre_or_text(self):
        html = r'''<html><style>.x::after{content:"\n"}</style><script>var s="\n";</script><body><p title=">\n<">文中\n文字</p><!-- \n --><pre>\n</pre><textarea>\n</textarea><a href="https://mail.example.test/\n">リンク</a></body></html>'''
        self.assertEqual(extract.extract_html(template(html), formatting_newlines=True)[0], html)

    def test_formatting_does_not_decode_tab_or_unicode_escapes(self):
        html = r'<p>日\t\n</p>'
        self.assertEqual(extract.extract_html(template(html), formatting_newlines=True)[0], html)

    def test_nul_rejected(self):
        with self.assertRaises(extract.ExtractionError):
            extract.extract_html(template('<p>\x00</p>'))


class UrlTests(unittest.TestCase):
    def url(self, route='em'):
        return 'https://console-next.us01.treasuredata.com/app/es/00000000-0000-0000-0000-000000000001/' + route + '/00000000-0000-0000-0000-000000000002'

    def test_three_routes_and_stripped_query(self):
        for route, hint in [('em', 'template'), ('aoc', 'always-on-campaign'), ('ooc', 'campaign')]:
            parsed = extract.parse_console_url(self.url(route) + '?private=not-retained#fragment')
            self.assertEqual(parsed['route_hint'], hint)
            self.assertEqual(parsed['site'], 'us01')
            self.assertNotIn('private', json.dumps(parsed))
            self.assertIn('unresolved', parsed['resource_kind'])

    def test_other_site(self):
        self.assertEqual(extract.parse_console_url(self.url().replace('us01', 'jp01'))['site'], 'jp01')

    def test_bad_url(self):
        base = self.url()
        for url in [base.replace('https:', 'http:'), base.replace('treasuredata.com', 'treasuredata.com.attacker.test'),
                    base.replace('console-next.', 'user@console-next.'), base.replace('.com/', '.com:443/'),
                    base.replace('/em/', '/other/'), base.replace('00000000-0000-0000-0000-000000000002', 'not-a-uuid')]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                extract.parse_console_url(url)


class CheckTests(unittest.TestCase):
    def check(self, html=GOOD, subject='お知らせ', text=None, variables=(), markers=(OPT,), preheader=None):
        return check.check_email(html, subject, text if text is not None else 'お知らせ\n配信停止 ' + OPT,
                                 variables, markers, preheader)

    def test_good(self):
        self.assertTrue(self.check()['ok'])
        self.assertEqual(self.check()['warnings'], [])

    def test_unsubscribe_required_in_both(self):
        # マーカーを渡さないとき: HTML に配信停止リンクが無ければエラー。テキスト版に無いときは警告
        self.assertTrue(self.check(markers=())['ok'])
        self.assertFalse(self.check(html='<p>お知らせ</p>', markers=())['ok'])
        self.assertFalse(self.check(html='<p>お知らせ</p><!-- ' + OPT + ' -->', markers=())['ok'])
        self.assertTrue(any('missing from plaintext' in w for w in self.check(text='お知らせ', markers=())['warnings']))
        # マーカーを渡したとき（従来どおり）: HTML とテキスト版の両方に必要
        self.assertFalse(self.check(text='お知らせ')['ok'])
        self.assertFalse(self.check(html='<p>お知らせ</p><!-- ' + OPT + ' -->')['ok'])

    def test_unknown_profile(self):
        html = GOOD.replace('お知らせ', '{{profile.first_name}}')
        self.assertFalse(self.check(html=html)['ok'])
        self.assertTrue(self.check(html=html, variables=['first_name'])['ok'])

    def test_variable_in_control_subject_preheader_text(self):
        result = self.check(html=GOOD + '{% if profile.tier %}OK{% endif %}', subject='{{profile.name}}',
                            text='{{profile.text}} ' + OPT, preheader='{{profile.preview}}')
        self.assertEqual(result['profile_variables'], ['name', 'preview', 'text', 'tier'])
        self.assertFalse(result['ok'])

    def test_sender_not_profile(self):
        self.assertTrue(self.check(subject='{{sender.email}}')['ok'])

    def test_active_html(self):
        for injection in ['<script>alert(1)</script>', '<iframe src="https://mail.example.test"></iframe>',
                          '<p onclick="x()">X</p>', '<a href="javascript:alert(1)">X</a>',
                          '<img src="data:image/png;base64,AA==">', '<img src="/local.png">',
                          '<img src="https://mail.example.test/a.png" srcset="a.png 1x">']:
            with self.subTest(injection=injection):
                self.assertFalse(self.check(html=GOOD + injection)['ok'])

    def test_mailto_allowed_tel_not(self):
        self.assertTrue(self.check(html=GOOD + '<a href="mailto:info@example.test">問合せ</a>')['ok'])
        self.assertFalse(self.check(html=GOOD + '<a href="tel:0000">電話</a>')['ok'])

    def test_empty_subject_text_preheader(self):
        self.assertFalse(self.check(subject='')['ok'])
        self.assertFalse(self.check(text='')['ok'])
        self.assertFalse(self.check(preheader='あ' * 221)['ok'])
        self.assertTrue(self.check(preheader='あ' * 220)['ok'])

    def test_scaffold_blocked(self):
        self.assertFalse(self.check(subject='REPLACE_SUBJECT')['ok'])
        self.assertFalse(self.check(html=GOOD + '<a href="https://example.invalid">仮</a>')['ok'])

    def test_urls_entities_compare_correctly(self):
        link = 'https://mail.example.test/?a=1&amp;b=2'
        result = self.check(html=GOOD + '<a href="' + link + '">CTA</a>',
                            text='CTA https://mail.example.test/?a=1&b=2\n' + OPT)
        self.assertTrue(result['ok'])
        self.assertFalse(any('URL sets differ' in w for w in result['warnings']))

    def test_outlook_comment_no_longer_warns_but_literal_escapes_do(self):
        # 2026-12 以降は Engage が条件コメントを消さないので、Outlook の警告は出さない
        result = self.check(html=GOOD + r'<!--[if mso]>Outlook<![endif]-->\n')
        self.assertFalse(any('Outlook' in w for w in result['warnings']))
        self.assertTrue(any('Literal newline' in w for w in result['warnings']))


class CliTests(unittest.TestCase):
    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, '-I', str(ROOT / 'scripts' / name), *map(str, args)],
                              capture_output=True, text=True, check=False)

    def test_cli_extract_utf8_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / 'response.json', Path(folder) / 'source.html'
            source.write_text('﻿' + json.dumps(template(), ensure_ascii=True), encoding='utf-8')
            result = self.run_tool('extract_email.py', 'extract', source, '--output', output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_text(encoding='utf-8'), HTML)
            result2 = self.run_tool('extract_email.py', 'extract', source, '--output', output)
            self.assertEqual(result2.returncode, 2)
            self.assertEqual(output.read_text(encoding='utf-8'), HTML)

    def test_bad_json_no_output(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / 'bad.json', Path(folder) / 'out.html'
            source.write_text('{broken', encoding='utf-8')
            result = self.run_tool('extract_email.py', 'extract', source, '--output', output)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())
            self.assertNotIn('Traceback', result.stderr)

    def test_check_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            html, subject, text = (Path(folder) / name for name in ['mail.html', 'subject.txt', 'mail.txt'])
            html.write_text(GOOD, encoding='utf-8')
            subject.write_text('お知らせ', encoding='utf-8')
            text.write_text('お知らせ\n' + OPT, encoding='utf-8')
            args = [html, '--subject-file', subject, '--plaintext', text, '--unsubscribe-marker', OPT]
            self.assertEqual(self.run_tool('check_email.py', *args).returncode, 0)
            subject.write_text('REPLACE_SUBJECT', encoding='utf-8')
            result = self.run_tool('check_email.py', *args)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(json.loads(result.stdout)['ok'])


def beefree_resource(html=HTML, name='Source Mail'):
    return {'data': {'id': '11111111-1111-1111-1111-111111111111', 'type': 'emailTemplates', 'attributes': {
        'name': name, 'editorType': 'beefree', 'workspaceId': '22222222-2222-2222-2222-222222222222',
        'subjectTemplate': '件名 ' , 'preheaderTemplate': None, 'htmlTemplate': html,
        'plaintextTemplate': '本文 ' + OPT, 'beefreeJson': {'page': {}},
        'templateVariables': [{'name': 'first_name', 'displayName': 'First name',
                               'previewValue': 'First name', 'defaultValue': ''}]}}}


class ListShapeTests(unittest.TestCase):
    def write(self, folder, payload):
        path = Path(folder) / 'response.json'
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        return path

    def test_one_element_array_from_cli_is_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.write(folder, [beefree_resource()])
            self.assertEqual(extract.load_resource(path)['data']['type'], 'emailTemplates')

    def test_multi_element_array_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.write(folder, [beefree_resource(), beefree_resource()])
            with self.assertRaises(extract.ExtractionError):
                extract.load_resource(path)

    def test_cli_extract_accepts_array_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            source = self.write(folder, [beefree_resource()])
            out = Path(folder) / 'source.html'
            result = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts' / 'extract_email.py'), 'extract',
                                     str(source), '--kind', 'template', '--output', str(out)],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out.read_text(encoding='utf-8'), HTML)


class DraftTests(unittest.TestCase):
    def test_converted_html_without_source_html_preserves_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            original = beefree_resource()
            original['data']['attributes']['htmlTemplate'] = None
            snapshot = json.dumps(original, ensure_ascii=False)
            out = Path(folder) / 'draft'
            converted = '<html><body><p>{{profile.first_name}}の変換本文</p></body></html>'
            report = extract.build_draft(original, out, 'Blocks Copy', 'WS', converted_html=converted)
            self.assertEqual((out / 'email.html').read_text(), converted)
            self.assertIn('preview_value: "{{profile.first_name}}"', (out / 'email.yaml').read_text())
            self.assertTrue(any('approximately converted' in w for w in report['warnings']))
            self.assertEqual(json.dumps(original, ensure_ascii=False), snapshot)

    def test_converted_html_cannot_override_non_beefree_or_invalid_html(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = beefree_resource()
            payload['data']['attributes']['editorType'] = 'grapesjs'
            with self.assertRaises(extract.ExtractionError):
                extract.build_draft(payload, Path(folder) / 'no', 'New', 'WS', converted_html='<p>x</p>')
            payload['data']['attributes']['editorType'] = 'beefree'
            with self.assertRaises(extract.ExtractionError):
                extract.build_draft(payload, Path(folder) / 'bad', 'New', 'WS', converted_html='not html')
            self.assertFalse((Path(folder) / 'bad').exists())

    def test_explicit_subject_override_for_empty_source_subject(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = beefree_resource()
            payload['data']['attributes']['subjectTemplate'] = ''
            out = Path(folder) / 'draft'
            extract.build_draft(payload, out, 'New', 'WS', subject_override='利用者が指定した件名')
            self.assertIn('利用者が指定した件名', (out / 'email.yaml').read_text())
            self.assertEqual(payload['data']['attributes']['subjectTemplate'], '')

    def test_draft_is_grapesjs_and_keeps_content(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'draft'
            report = extract.build_draft(beefree_resource(), out, 'Copy Mail', 'Team WS')
            yaml_text = (out / 'email.yaml').read_text(encoding='utf-8')
            self.assertIn('editor_type: grapesjs', yaml_text)
            self.assertNotIn('beefree', yaml_text)
            self.assertIn('name: "Copy Mail"', yaml_text)
            self.assertIn('workspace: "Team WS"', yaml_text)
            self.assertEqual((out / 'email.html').read_text(encoding='utf-8'), HTML)
            self.assertEqual(report['html_sha256'], extract.sha256(HTML))
            self.assertTrue((out / 'subject.txt').read_text(encoding='utf-8').startswith('件名 '))
            self.assertFalse((out / 'preheader.txt').exists())

    def test_draft_flags_non_liquid_preview_value_and_maps_it(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'draft'
            report = extract.build_draft(beefree_resource(), out, 'Copy Mail', 'Team WS')
            yaml_text = (out / 'email.yaml').read_text(encoding='utf-8')
            self.assertIn('preview_value: "{{profile.first_name}}"', yaml_text)
            self.assertNotIn('preview_value: "First name"', yaml_text)
            self.assertTrue(any('not a Liquid profile tag' in w for w in report['warnings']))
            self.assertTrue(any('whitespace' in w for w in report['warnings']))

    def test_refuses_same_name_as_source(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(extract.ExtractionError):
                extract.build_draft(beefree_resource(name='Source Mail'), Path(folder) / 'd', 'Source Mail', 'WS')

    def test_refuses_campaign_resource(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = beefree_resource()
            payload['data']['type'] = 'campaign'
            with self.assertRaises(extract.ExtractionError):
                extract.build_draft(payload, Path(folder) / 'd', 'New', 'WS')

    def test_never_overwrites_existing_output(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'draft'
            out.mkdir()
            (out / 'email.html').write_text('keep', encoding='utf-8')
            with self.assertRaises(extract.ExtractionError):
                extract.build_draft(beefree_resource(), out, 'New', 'WS')
            self.assertEqual((out / 'email.html').read_text(encoding='utf-8'), 'keep')

    def test_yaml_quotes_special_characters(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'draft'
            extract.build_draft(beefree_resource(), out, 'He said "hi" 日本語', 'WS')
            self.assertIn('name: "He said \\"hi\\" 日本語"', (out / 'email.yaml').read_text(encoding='utf-8'))

    def test_cli_draft_requires_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'response.json'
            source.write_text(json.dumps(beefree_resource()), encoding='utf-8')
            result = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts' / 'extract_email.py'), 'draft',
                                     str(source), '--output-dir', str(Path(folder) / 'd'), '--name', 'New'],
                                    capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)


def registered_from(source, html=None, **overrides):
    payload = json.loads(json.dumps(source))
    attrs = payload['data']['attributes']
    attrs['editorType'] = 'grapesjs'
    attrs['name'] = 'Copy Mail'
    attrs['htmlTemplate'] = html if html is not None else attrs['htmlTemplate']
    attrs.update(overrides)
    return payload


class CompareTests(unittest.TestCase):
    def test_sanitization_is_informational_when_content_matches(self):
        source = beefree_resource(GOOD)
        sanitized = GOOD.replace('<!-- x -->', '').replace('<body>', '<body><div></div>')
        registered = registered_from(source, html=sanitized)
        ok, report, diff = extract.compare_payloads(source, registered, expect_name='Copy Mail')
        self.assertTrue(ok, report)
        self.assertIn('tag_count_changes', report['informational'])
        self.assertTrue(diff.startswith('--- source.html'))

    def test_changed_link_fails(self):
        source = beefree_resource(GOOD)
        changed = GOOD.replace(OPT, 'https://other.example.test/')
        ok, report, _ = extract.compare_payloads(source, registered_from(source, html=changed), expect_name='Copy Mail')
        self.assertFalse(ok)
        self.assertFalse(report['must_pass']['links_exact'])

    def test_wrong_editor_or_name_fails(self):
        source = beefree_resource(GOOD)
        registered = registered_from(source)
        registered['data']['attributes']['editorType'] = 'beefree'
        ok, report, _ = extract.compare_payloads(source, registered, expect_name='Other')
        self.assertFalse(ok)
        self.assertFalse(report['must_pass']['editor_is_grapesjs'])
        self.assertFalse(report['must_pass']['name_matches'])

    def test_original_unchanged_check(self):
        source = beefree_resource(GOOD)
        registered = registered_from(source)
        changed_original = json.loads(json.dumps(source))
        changed_original['data']['attributes']['subjectTemplate'] = 'changed'
        ok, report, _ = extract.compare_payloads(source, registered, None, changed_original)
        self.assertFalse(report['must_pass']['original_unchanged'])
        self.assertFalse(ok)

    def test_cli_compare_exit_codes_and_new_diff_file(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'source.json'
            registered = Path(folder) / 'registered.json'
            diff = Path(folder) / 'diff.txt'
            payload = beefree_resource(GOOD)
            source.write_text(json.dumps(payload), encoding='utf-8')
            registered.write_text(json.dumps(registered_from(payload)), encoding='utf-8')
            cmd = [sys.executable, '-I', str(ROOT / 'scripts' / 'extract_email.py'), 'compare',
                   str(source), str(registered), '--expect-name', 'Copy Mail', '--html-diff', str(diff)]
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(diff.exists())
            again = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(again.returncode, 2)


image = load('check_image')
JPEG_BYTES = b'\xff\xd8\xff\xe0' + b'0' * 20
PNG_BYTES = b'\x89PNG\r\n\x1a\n' + b'0' * 20
GIF_BYTES = b'GIF89a' + b'0' * 20


class ImageTests(unittest.TestCase):
    def write(self, folder, name, data):
        path = Path(folder) / name
        path.write_bytes(data)
        return path

    def test_supported_formats_detected_by_content(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, data, expected in [('a.jpg', JPEG_BYTES, 'a.jpg'), ('b.png', PNG_BYTES, 'b.png'), ('c.gif', GIF_BYTES, 'c.gif')]:
                result = image.inspect(self.write(folder, name, data))
                self.assertEqual(result['suggested_name'], expected)
                self.assertEqual(result['warnings'], [])

    def test_extension_mismatch_warns_and_uses_content_type(self):
        with tempfile.TemporaryDirectory() as folder:
            result = image.inspect(self.write(folder, 'photo.png', JPEG_BYTES))
            self.assertEqual(result['format'], 'jpeg')
            self.assertEqual(result['suggested_name'], 'photo.jpg')
            self.assertTrue(any('does not match' in w for w in result['warnings']))

    def test_unsupported_formats_refused(self):
        samples = [b'RIFF\x00\x00\x00\x00WEBPVP8 ' + b'0' * 20, b'\x00\x00\x00\x18ftypheic' + b'0' * 20,
                   b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"></svg>', b'not an image']
        with tempfile.TemporaryDirectory() as folder:
            for index, data in enumerate(samples):
                with self.subTest(index=index), self.assertRaises(image.ImageError):
                    image.inspect(self.write(folder, f'x{index}.bin', data))

    def test_japanese_name_is_replaced_with_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            result = image.inspect(self.write(folder, 'ヒーロー画像.png', PNG_BYTES))
            self.assertEqual(result['suggested_name'], 'image.png')
            self.assertTrue(any('Non-ASCII' in w for w in result['warnings']))

    def test_empty_and_symlink_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            empty = self.write(folder, 'empty.png', b'')
            with self.assertRaises(image.ImageError):
                image.inspect(empty)
            real = self.write(folder, 'real.png', PNG_BYTES)
            link = Path(folder) / 'link.png'
            link.symlink_to(real)
            with self.assertRaises(image.ImageError):
                image.inspect(link)

    def test_copy_to_writes_clean_name_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            source = self.write(folder, 'hero.png', PNG_BYTES)
            target_dir = Path(folder) / 'assets'
            result = image.inspect(source, copy_to=target_dir)
            copied = Path(result['copied_to'])
            self.assertEqual(copied.read_bytes(), PNG_BYTES)
            with self.assertRaises(image.ImageError):
                image.inspect(source, copy_to=target_dir)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            good = self.write(folder, 'ok.gif', GIF_BYTES)
            bad = self.write(folder, 'bad.webp', b'RIFF\x00\x00\x00\x00WEBPVP8 ' + b'0' * 20)
            script = str(ROOT / 'scripts' / 'check_image.py')
            self.assertEqual(subprocess.run([sys.executable, '-I', script, str(good)], capture_output=True, text=True).returncode, 0)
            result = subprocess.run([sys.executable, '-I', script, str(bad)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('JPEG, PNG and GIF only', result.stderr)


new_case = load('new_case')
setup_ws = load('setup_workspace')
MARK_OLD = '<!-- BEGIN td-engage-mail-creator -->\nold rules\n<!-- END td-engage-mail-creator -->'


class NewCaseTests(unittest.TestCase):
    def test_creates_operator_project_and_subfolders(self):
        with tempfile.TemporaryDirectory() as folder:
            ws = Path(folder)
            result = new_case.create_case(ws, '田中太郎', 'Spring Seminar')
            case = ws / '田中太郎' / 'Spring_Seminar'
            self.assertEqual(Path(result['case_dir']), case)
            for sub in ('source', 'draft', 'verification', 'assets'):
                self.assertTrue((case / sub).is_dir(), sub)
            self.assertEqual(list((case / 'draft').iterdir()), [])
            self.assertIn('担当者: 田中太郎', (case / 'review.md').read_text(encoding='utf-8'))
            self.assertFalse((ws / 'my').exists())

    def test_second_run_keeps_existing_review(self):
        with tempfile.TemporaryDirectory() as folder:
            ws = Path(folder)
            new_case.create_case(ws, 'Anna', 'Promo')
            review = ws / 'Anna' / 'Promo' / 'review.md'
            review.write_text('my notes', encoding='utf-8')
            result = new_case.create_case(ws, 'Anna', 'Promo')
            self.assertEqual(review.read_text(encoding='utf-8'), 'my notes')
            self.assertTrue(any(p.endswith('review.md') for p in result['existing_kept']))

    def test_reserved_my_refused_in_any_case(self):
        with tempfile.TemporaryDirectory() as folder:
            for op, proj in [('my', 'P'), ('MY', 'P'), ('Anna', 'my')]:
                with self.subTest(op=op, proj=proj), self.assertRaises(new_case.CaseError):
                    new_case.create_case(Path(folder), op, proj)

    def test_unsafe_names_refused(self):
        bad = ['', '   ', '..', '../escape', 'a/b', 'a\\b', '.hidden', 'x' * 41, 'a\x00b']
        with tempfile.TemporaryDirectory() as folder:
            for name in bad:
                with self.subTest(name=name), self.assertRaises(new_case.CaseError):
                    new_case.create_case(Path(folder), name, 'P')
                with self.subTest(project=name), self.assertRaises(new_case.CaseError):
                    new_case.create_case(Path(folder), 'Anna', name)
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), [])

    def test_spaces_become_underscores_and_japanese_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            result = new_case.create_case(Path(folder), '田中 太郎', '４月 案件')
            self.assertEqual(result['operator'], '田中_太郎')
            self.assertEqual(result['project'], '4月_案件')

    def test_symlinked_operator_folder_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            ws = Path(folder) / 'ws'
            outside = Path(folder) / 'outside'
            ws.mkdir()
            outside.mkdir()
            (ws / 'Anna').symlink_to(outside, target_is_directory=True)
            with self.assertRaises(new_case.CaseError):
                new_case.create_case(ws, 'Anna', 'Promo')
            self.assertEqual(list(outside.iterdir()), [])

    def test_missing_workspace_refused(self):
        with self.assertRaises(new_case.CaseError):
            new_case.create_case(Path('/nonexistent-workspace-for-test'), 'Anna', 'Promo')


class SetupTests(unittest.TestCase):
    def test_repo_manifest_is_complete(self):
        check = setup_ws.check_files(ROOT)
        self.assertEqual(check['missing'], [])
        self.assertEqual(check['empty'], [])
        self.assertTrue(check['skill_name_ok'])

    def test_personal_patch_is_wired_into_skill_and_claude_block(self):
        # 個人パッチの規則が SKILL.md の起動時手順・境界と、CLAUDE.md の管理ブロックの両方にあること
        skill = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
        block = (ROOT / 'setup' / 'CLAUDE.block.md').read_text(encoding='utf-8')
        self.assertTrue((ROOT / 'references' / 'personal-patch.md').is_file())
        self.assertIn('references/personal-patch.md', skill)
        self.assertIn('skill-patch.md', skill)
        self.assertIn('skill-patch.md', block)
        self.assertIn('references/personal-patch.md', block)

    def test_manifest_matches_deployable_files_exactly(self):
        excluded = {'README.md', 'NOTICE.md', 'VALIDATION.md', '.gitignore', 'tests/scenarios.md'}
        deployable = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*')
                      if p.is_file() and '__pycache__' not in p.parts and p.relative_to(ROOT).as_posix() not in excluded}
        self.assertEqual(set(setup_ws.read_manifest(ROOT)), deployable)

    def test_claude_md_created_when_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'CLAUDE.md'
            status, kept = setup_ws.update_claude_md(target, MARK_OLD + '\n')
            self.assertEqual((status, kept), ('created', None))
            self.assertEqual(target.read_text(encoding='utf-8'), MARK_OLD + '\n')

    def test_claude_md_appended_keeping_existing_text_with_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'CLAUDE.md'
            original = '# Team rules\n\nKeep me.\n'
            target.write_text(original, encoding='utf-8')
            status, kept = setup_ws.update_claude_md(target, MARK_OLD)
            self.assertEqual(status, 'appended')
            text = target.read_text(encoding='utf-8')
            self.assertTrue(text.startswith('# Team rules\n\nKeep me.'))
            self.assertIn(MARK_OLD, text)
            self.assertEqual(Path(kept).read_text(encoding='utf-8'), original)

    def test_claude_md_updates_only_the_block_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'CLAUDE.md'
            target.write_text('A keep\n\n' + MARK_OLD + '\n\nB keep\n', encoding='utf-8')
            new_block = MARK_OLD.replace('old rules', 'new rules')
            status, _ = setup_ws.update_claude_md(target, new_block)
            self.assertEqual(status, 'updated')
            text = target.read_text(encoding='utf-8')
            self.assertIn('A keep', text)
            self.assertIn('B keep', text)
            self.assertIn('new rules', text)
            self.assertNotIn('old rules', text)
            self.assertEqual(setup_ws.update_claude_md(target, new_block)[0], 'unchanged')

    def test_unbalanced_markers_refused_without_change(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'CLAUDE.md'
            broken = '<!-- BEGIN td-engage-mail-creator -->\nno end marker\n'
            target.write_text(broken, encoding='utf-8')
            with self.assertRaises(setup_ws.SetupError):
                setup_ws.update_claude_md(target, MARK_OLD)
            self.assertEqual(target.read_text(encoding='utf-8'), broken)

    def test_cli_check_only_leaves_claude_md_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            script = str(ROOT / 'scripts' / 'setup_workspace.py')
            result = subprocess.run([sys.executable, '-I', script, '--workspace', folder, '--check-only'],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((Path(folder) / 'CLAUDE.md').exists())

    def test_cli_installs_block_and_people_folders_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'Anna').mkdir()
            script = str(ROOT / 'scripts' / 'setup_workspace.py')
            result = subprocess.run([sys.executable, '-I', script, '--workspace', folder],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('BEGIN td-engage-mail-creator', (Path(folder) / 'CLAUDE.md').read_text(encoding='utf-8'))
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ['Anna', 'CLAUDE.md'])


class UnsubscribeAndMobileCssTests(unittest.TestCase):
    """2026-12-16: 配信停止 URL は HTML のリンクから見つける（マーカー不要）・Beefree のスマホ用 CSS の復元"""

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, '-I', str(ROOT / 'scripts' / name), *map(str, args)],
                              capture_output=True, text=True, check=False)

    def test_real_unsubscribe_link_found_without_marker(self):
        html = '<html><head><meta charset="UTF-8"></head><body><p>お知らせ</p><p>配信停止は<a href="https://mail.test/mail/optout?x=1">こちら</a></p></body></html>'
        text = 'お知らせ\n配信停止は こちら https://mail.test/mail/optout?x=1'
        result = check.check_email(html, 'お知らせ', text, [], (), None)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['unsubscribe_links'], ['https://mail.test/mail/optout?x=1'])

    def test_sample_or_missing_unsubscribe_link_is_error(self):
        for html in ['<p>配信停止は<a href="https://example.com/unsub">こちら</a></p>', '<p>アプリ内メニューより設定</p>']:
            result = check.check_email(html, 'お知らせ', 'お知らせ 配信停止', [], (), None)
            self.assertFalse(result['ok'])
            self.assertIn('No unsubscribe link found in HTML; add one or pass --unsubscribe-marker', result['errors'])

    def test_link_missing_from_plaintext_is_warning_only(self):
        html = '<p>お知らせ</p><a href="https://mail.test/mail/optout?x=1">配信停止</a>'
        result = check.check_email(html, 'お知らせ', 'お知らせ', [], (), None)
        self.assertTrue(result['ok'], result)
        self.assertTrue(any('missing from plaintext' in w for w in result['warnings']))

    def test_beefree_html_without_mobile_css_is_error_until_restored(self):
        html = '<style>p{color:red}</style><p class="row-content">配信停止</p>'
        self.assertIn('Beefree HTML lost its mobile CSS (@media for .row-content); restore it with restore_beefree_css.py',
                      check.check_email(html, 'お知らせ', '配信停止', [], (), None)['errors'])
        restored = '<style>@media (max-width:520px){.row-content{width:100%!important}}</style><p class="row-content">配信停止</p>'
        self.assertFalse(any('mobile CSS' in e for e in check.check_email(restored, 'お知らせ', '配信停止', [], (), None)['errors']))

    def test_unsubscribe_context_does_not_spread_to_next_link(self):
        html = '<a href="https://mail.test/off">配信停止</a><a href="https://mail.test/shop">店舗</a>'
        result = check.check_email(html, '案内', 'https://mail.test/off https://mail.test/shop')
        self.assertEqual(result['unsubscribe_links'], ['https://mail.test/off'])

    def test_hostless_url_is_not_a_valid_unsubscribe(self):
        for url in ('https://', 'https:///off', '#unsubscribe', 'mailto:unsubscribe@mail.test'):
            result = check.check_email('<a href="' + url + '">配信停止</a>', '案内', url)
            self.assertIn('No unsubscribe link found in HTML; add one or pass --unsubscribe-marker', result['errors'])

    def test_single_quoted_uppercase_class_detected(self):
        result = check.check_email("<p CLASS = 'row-content'>配信停止</p>", '案内', '配信停止')
        self.assertTrue(any('mobile CSS' in e for e in result['errors']))
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'page.html'
            page.write_text("<html><head></head><body><p CLASS = 'row-content'>x</p></body></html>", encoding='utf-8')
            self.assertEqual(self.run_tool('restore_beefree_css.py', page, '--check').returncode, 2)

    def test_mobile_css_cases_same_as_editor(self):
        # 同じ例を tests/editor/units.test.mjs も読む（エディタと Python の判定をそろえるため）
        for case in json.loads((ROOT / 'tests' / 'mobile_css_cases.json').read_text(encoding='utf-8')):
            with self.subTest(case['name']), tempfile.TemporaryDirectory() as folder:
                html = f'<html><head>{case["head"]}</head><body><table class="row-content stack"><tr><td>配信停止</td></tr></table></body></html>'
                page = Path(folder) / 'page.html'
                page.write_text(html, encoding='utf-8')
                found = any('lost its mobile CSS' in e for e in check.check_email(html, '案内', '配信停止')['errors'])
                self.assertEqual(found, not case['mobile'])
                self.assertEqual(self.run_tool('restore_beefree_css.py', page, '--check').returncode, 0 if case['mobile'] else 2)

    def test_restore_warns_when_row_order_or_blocks_differ(self):
        row = '<table class="row row-{}"><tr><td><table class="row-content"><tr><td class="column column-1">{}</td></tr></table></td></tr></table>'
        page = '<html><head>{}</head><body>{}</body></html>'
        css = '<style>@media (max-width:620px){.row-content{width:100%}.row-1 .block-1{font-size:10px}}</style>'
        block = '<p class="block-{}">x</p>'
        one, two = block.format(1), block.format(1) + block.format(2)
        original = row.format(1, two) + row.format(2, one)
        for body, words in [(original, []),
                            (row.format(2, one) + row.format(1, two), ['行の並び']),
                            (row.format(1, one) + row.format(2, one), ['列やブロックの並び', 'row-1'])]:
            with self.subTest(words), tempfile.TemporaryDirectory() as folder:
                target, source, output = (Path(folder) / n for n in ('t.html', 's.html', 'o.html'))
                target.write_text(page.format('', body), encoding='utf-8')
                source.write_text(page.format(css, original), encoding='utf-8')
                result = self.run_tool('restore_beefree_css.py', target, '--from', source, '--output', output)
                self.assertEqual(result.returncode, 0, result.stderr)
                warnings = json.loads(result.stdout)['warnings']
                self.assertEqual(len(warnings), 1 if words else 0, warnings)
                for word in words:
                    self.assertIn(word, warnings[0])

    def test_restore_keeps_bytes_and_fits_generic_width(self):
        for tag, width in [('width="600" style="width: 600px;"', 620), ('style="width:500px"', 520), ('width="1280"', 768), ('width="100%"', 520), ('style="width:100.5%"', 520), ('style="width:100vw"', 520)]:
            with self.subTest(tag), tempfile.TemporaryDirectory() as folder:
                page = Path(folder) / 'page.html'
                before = f'\ufeff<html>\r\n<head></head>\r\n<body><table class="row-content" {tag}></table></body>\r\n</html>\r\n'.encode('utf-8')
                page.write_bytes(before)
                self.assertEqual(self.run_tool('restore_beefree_css.py', page, '--generic', '--output', page).returncode, 0)
                after = page.read_bytes()
                head, tail = before.split(b'</head>')
                self.assertTrue(after.startswith(head) and after.endswith(b'</head>' + tail))
                self.assertIn(f'@media (max-width:{width}px)'.encode(), after)

    def test_restore_accepts_full_json_and_checks_mso_and_missing_classes(self):
        with tempfile.TemporaryDirectory() as folder:
            target, source, output = (Path(folder) / name for name in ('target.html', 'source.json', 'output.html'))
            target.write_text('<html><head></head><body><table class="row-content"><tr><td>x</td></tr></table></body></html>', encoding='utf-8')
            original = '<html><head><!--[if mso]><style>table{border-collapse:collapse}</style><![endif]--><style>@media (max-width:520px){.row-content{width:100%}.row-4 .column-1 .block-1{font-size:10px}}</style></head><body></body></html>'
            source.write_text(json.dumps([{'data': {'attributes': {'editorType': 'grapesjs', 'htmlTemplate': original}}}]), encoding='utf-8')
            result = self.run_tool('restore_beefree_css.py', target, '--from', source, '--output', output)
            self.assertEqual(result.returncode, 0, result.stderr)
            saved = output.read_text(encoding='utf-8')
            self.assertIn('<!--[if mso]>', saved)
            self.assertLess(saved.index('<!--[if mso]>'), saved.index('@media'))
            self.assertTrue(json.loads(result.stdout)['mobile_css_after'])
            self.assertEqual(len(json.loads(result.stdout)['warnings']), 2)
            # .row-content があるだけの CSS では復元成功にしない
            source.write_text(json.dumps([{'data': {'attributes': {'htmlTemplate': '<head><style>.row-content{width:600px}</style></head>'}}}]), encoding='utf-8')
            before = output.read_bytes()
            self.assertNotEqual(self.run_tool('restore_beefree_css.py', target, '--from', source, '--output', output).returncode, 0)
            self.assertEqual(output.read_bytes(), before)

    def test_restore_script_check_generic_and_refusals(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder)
            page = f / 'page.html'
            page.write_text('<html><head><meta charset="UTF-8"></head><body><table class="row-content"><tr><td>x</td></tr></table></body></html>', encoding='utf-8')
            self.assertEqual(self.run_tool('restore_beefree_css.py', page, '--check').returncode, 2)
            fixed = f / 'fixed.html'
            r = self.run_tool('restore_beefree_css.py', page, '--generic', '--output', fixed)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('@media (max-width:520px)', fixed.read_text(encoding='utf-8'))
            self.assertEqual(self.run_tool('restore_beefree_css.py', fixed, '--check').returncode, 0)
            again = self.run_tool('restore_beefree_css.py', fixed, '--generic', '--output', f / 'again.html')
            self.assertEqual(again.returncode, 0)
            self.assertIn('"changed": false', again.stdout)
            self.assertNotEqual(self.run_tool('restore_beefree_css.py', page, '--generic').returncode, 0)  # --output が無い
            (f / 'nohead.html').write_text('<p class="row-content">x</p>', encoding='utf-8')
            self.assertNotEqual(self.run_tool('restore_beefree_css.py', f / 'nohead.html', '--generic', '--output', f / 'x.html').returncode, 0)
            self.assertFalse((f / 'x.html').exists())
            (f / 'orig-no-media.html').write_text('<html><head><style>p{color:red}</style></head><body></body></html>', encoding='utf-8')
            r = self.run_tool('restore_beefree_css.py', page, '--from', f / 'orig-no-media.html', '--output', f / 'y.html')
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse((f / 'y.html').exists())
            (f / 'orig.html').write_text('<html><head><style>@media (max-width:520px){.row-content{width:100%!important}}</style></head><body><table class="row-content"></table></body></html>', encoding='utf-8')
            r = self.run_tool('restore_beefree_css.py', page, '--from', f / 'orig.html', '--output', f / 'z.html')
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('@media (max-width:520px){.row-content', (f / 'z.html').read_text(encoding='utf-8'))
            # 既存の別ファイルは、--output を指定しても上書きしない
            preserved = (f / 'z.html').read_bytes()
            self.assertNotEqual(self.run_tool('restore_beefree_css.py', page, '--generic', '--output', f / 'z.html').returncode, 0)
            self.assertEqual((f / 'z.html').read_bytes(), preserved)
            # 入力と同じパスを明示したときだけ上書きできる
            self.assertEqual(self.run_tool('restore_beefree_css.py', page, '--generic', '--output', page).returncode, 0)
            self.assertEqual(self.run_tool('restore_beefree_css.py', page, '--check').returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
