"""Offline functional, privacy-boundary and size-policy regression tests."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_skill import create, approve
from package_utils import (archive_inventory, check_tree, fingerprint, inspect_pptx,
                           load_json, package, require_approval, write_json)
from slide_engine import Deck, preview_specs, validate_brand
from qa import check
from PIL import Image


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.work = Path(self.tmp.name)
        self.profile = load_json(ROOT / 'templates/brand.example.json')
        self.input = self.work / 'profile.json'; write_json(self.input, self.profile)
        self.child = self.work / 'sample-company-slides'

    def tearDown(self): self.tmp.cleanup()

    def make(self): return create(self.input, self.child)

    def approve_test_fixture(self):
        # TEST FIXTURE ONLY: production agents must wait for actual human approval.
        review = load_json(ROOT / 'templates/review.example.json')
        for key in review:
            if key != 'reviewed_bundle_sha256': review[key] = True
        review['reviewed_bundle_sha256'] = fingerprint(self.child)
        p = self.work / 'review.json'; write_json(p, review); return approve(self.child, p)

    def test_five_slide_minimal_self_contained_draft(self):
        result = self.make()
        self.assertEqual(result['base_slides'], 5); self.assertLess(result['directory_bytes'], 1_000_000)
        inv = inspect_pptx(self.child / 'assets/template.pptx')
        self.assertEqual(inv['slides'], 5); self.assertFalse(inv['external_relationships']); self.assertFalse(inv['prohibited_parts'])
        self.assertIn('Treasure Work', str(inv['metadata']))
        self.assertEqual(check_tree(self.child)['findings'], [])
        self.assertFalse((self.child / 'approval.json').exists())
        for f in ['scripts/slide_engine.py', 'scripts/qa.py', 'references/quality-rules.md']:
            self.assertTrue((self.child / f).is_file())
        with self.assertRaises(FileNotFoundError): require_approval(self.child)

    def test_profile_excludes_raw_private_source_details(self):
        self.profile['website'] = 'https://example.com/private-source'
        self.profile['notes'] = 'PRIVATE-SOURCE-DO-NOT-COPY'
        self.profile['deal_terms'] = 'PRIVATE-DEAL-DO-NOT-COPY'
        write_json(self.input, self.profile); self.make()
        b = load_json(self.child / 'brand.json')
        self.assertNotIn('website', b); self.assertNotIn('notes', b); self.assertNotIn('deal_terms', b)
        self.assertNotIn('logo_file', b)

    def test_usage_requirements_are_kept_without_unknown_fields(self):
        self.profile['usage'].update({'default_slide_count': 6, 'unknown_private_field': 'DO-NOT-COPY'})
        write_json(self.input, self.profile); self.make()
        usage = load_json(self.child / 'brand.json')['usage']
        self.assertEqual(usage['default_slide_count'], 6)
        self.assertNotIn('unknown_private_field', usage)
        self.assertTrue(usage['purpose'])

    def test_preserve_company_punctuation_safely(self):
        self.profile['company'] = 'Example: Research #1 "Company"'
        write_json(self.input, self.profile); self.make()
        text = (self.child / 'SKILL.md').read_text()
        desc = text.split('description: ', 1)[1].splitlines()[0]
        self.assertIn('Example: Research #1', json.loads(desc))

    def test_permission_gate_and_logo_metadata_removal(self):
        img = Image.new('RGB', (160, 60), '#112233'); logo = self.work / 'private-original-logo.png'
        from PIL.PngImagePlugin import PngInfo
        meta = PngInfo(); meta.add_text('Comment', 'PRIVATE-LOGO-COMMENT'); img.save(logo, pnginfo=meta)
        self.profile.update({'logo_file': str(logo), 'logo_reuse_approved': False})
        write_json(self.input, self.profile)
        with self.assertRaises(ValueError): self.make()
        self.assertFalse(self.child.exists())
        self.profile['logo_reuse_approved'] = True; write_json(self.input, self.profile); self.make()
        self.assertNotIn(str(logo), (self.child / 'brand.json').read_text())
        self.assertNotIn(b'PRIVATE-LOGO-COMMENT', (self.child / 'assets/logo.png').read_bytes())

    def test_approval_requires_all_gates_and_exact_digest(self):
        self.make(); review = load_json(ROOT / 'templates/review.example.json')
        r = self.work / 'review.json'; write_json(r, review)
        with self.assertRaises(ValueError): approve(self.child, r)
        review['reviewed_bundle_sha256'] = fingerprint(self.child); write_json(r, review)
        with self.assertRaises(ValueError): approve(self.child, r)
        self.approve_test_fixture(); require_approval(self.child)
        (self.child / 'brand.json').write_text((self.child / 'brand.json').read_text() + '\n')
        with self.assertRaises(ValueError): require_approval(self.child)

    def test_approved_package_and_standalone_runtime(self):
        self.make(); self.approve_test_fixture()
        dest = self.work / 'sample-company-slides.zip'; report = package(self.child, dest)
        self.assertLess(report['zip_bytes'], 1_000_000)
        with zipfile.ZipFile(dest) as z:
            self.assertTrue(all(n.startswith('sample-company-slides/') for n in z.namelist()))
            self.assertFalse(any('profile.json' in n or '__pycache__' in n for n in z.namelist()))
        specs = self.work / 'slides.json'
        write_json(specs, [{'type': 'content', 'title': 'テスト', 'message': '必要な一枚だけを生成する', 'bullets': ['一つ目の論点', '二つ目の論点']}])
        out = self.work / 'deck.pptx'
        subprocess.run([sys.executable, '-I', str(self.child / 'scripts/slide_engine.py'), '--skill', str(self.child), '--spec', str(specs), '--out', str(out)], capture_output=True, check=True)
        self.assertEqual(inspect_pptx(out)['slides'], 1)
        self.assertEqual(check(out, load_json(self.child / 'brand.json'))['errors'], [])
        require_approval(self.child)  # no pycache or outputs were written into the skill

    def test_extension_table_and_editable_chart(self):
        deck = Deck(self.profile, self.work)
        deck.add({'type': 'table', 'title': '比較表', 'headers': ['項目', '現状'], 'rows': [['範囲', '確認中']]})
        deck.add({'type': 'bar_chart', 'title': '架空の検証グラフ', 'categories': ['A', 'B'], 'values': [1, 2], 'unit': '件', 'source': '合成テストデータ'})
        out = self.work / 'extensions.pptx'; deck.save(out)
        with zipfile.ZipFile(out) as z:
            self.assertTrue(any(n.startswith('ppt/charts/chart') for n in z.namelist()))
            self.assertIn(b'<a:tbl>', z.read('ppt/slides/slide1.xml'))
        self.assertEqual(inspect_pptx(out)['slides'], 2)

    def test_43_ratio_and_layout_validation(self):
        b = copy.deepcopy(self.profile); b['aspect_ratio'] = '4:3'; deck = Deck(b, self.work)
        for s in preview_specs(b): deck.add(s)
        out = self.work / '43.pptx'; deck.save(out); self.assertFalse(check(out, b)['errors'])
        b['colors']['primary'] = 'not-a-color'
        with self.assertRaises(ValueError): validate_brand(b)
        b = copy.deepcopy(self.profile); b['slug'] = '../escape'
        with self.assertRaises(ValueError): validate_brand(b)
        b = copy.deepcopy(self.profile); b['layout']['margin'] = float('nan')
        with self.assertRaises(ValueError): validate_brand(b)

    def test_no_overwrite_and_no_in_bundle_zip(self):
        self.make()
        with self.assertRaises(FileExistsError): self.make()
        with self.assertRaises(ValueError): package(self.child, self.child / 'recursive.zip', approved=False)
        out = self.work / 'exists.pptx'; out.write_bytes(b'existing')
        with self.assertRaises(FileExistsError): Deck(self.profile, self.work).save(out)
        self.assertEqual(out.read_bytes(), b'existing')

    def test_size_policy_at_exact_threshold_and_zip_overhead(self):
        tiny = self.work / 'tiny'; tiny.mkdir(); (tiny / 'f.txt').write_bytes(b'x' * 100)
        with patch('package_utils.HARD_LIMIT', 100):
            self.assertIn('expanded skill directory >= 150 MB', check_tree(tiny)['findings'])
        with patch('package_utils.FILE_LIMIT', 100):
            self.assertTrue(any('file >= 50 MB' in x for x in check_tree(tiny)['findings']))
        (tiny / 'f.txt').write_bytes(b'x')
        dest = self.work / 'too-big.zip'
        with patch('package_utils.HARD_LIMIT', 100):
            with self.assertRaises(ValueError): package(tiny, dest, approved=False)
        self.assertFalse(dest.exists())

    def test_reject_symlink_environment_and_internal_link(self):
        root = self.work / 'bad'; root.mkdir(); (root / 'a.md').write_text('https://drive.google.com/file/d/EXAMPLE')
        (root / '.env').write_text('placeholder')
        findings = check_tree(root)['findings']
        self.assertTrue(any('private-service' in x for x in findings)); self.assertTrue(any('disallowed' in x for x in findings))
        (root / 'symlink.md').symlink_to(root / 'a.md')
        with self.assertRaises(ValueError): check_tree(root)

    def test_reject_archive_traversal_dtd_and_external_relationships(self):
        p = self.work / 'traversal.pptx'
        with zipfile.ZipFile(p, 'w') as z: z.writestr('../escape', 'x')
        with self.assertRaises(ValueError): archive_inventory(p)
        p = self.work / 'dtd.pptx'
        with zipfile.ZipFile(p, 'w') as z: z.writestr('ppt/test.xml', '<!DOCTYPE x [<!ENTITY a "bad">]><x/>')
        with self.assertRaises(ValueError): inspect_pptx(p)
        p = self.work / 'external.pptx'
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('_rels/.rels', '<Relationships><Relationship TargetMode="External" Target="https://example.com"/></Relationships>')
        self.assertTrue(inspect_pptx(p)['external_relationships'])


if __name__ == '__main__': unittest.main()
