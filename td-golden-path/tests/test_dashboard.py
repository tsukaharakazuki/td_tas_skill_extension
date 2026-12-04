"""Offline aggregate renderer tests; no TD/network/browser dependency."""
import copy
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/render_dashboard.py'
spec = importlib.util.spec_from_file_location('golden_path_dashboard', SCRIPT)
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)


def fixture():
    return json.loads((ROOT / 'examples/sample-bundle.json').read_text(encoding='utf-8'))


def empty_optional(bundle):
    for name in bundle['datasets']:
        if name not in ('window_summary', 'qa_results'):
            bundle['datasets'][name] = []
    return bundle


class ParsedHTML(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.tags = []
        self.text = []
        self.scripts = []
        self.in_script = False
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == 'script':
            self.in_script = True
            self.scripts.append('')

    def handle_endtag(self, tag):
        if tag == 'script':
            self.in_script = False

    def handle_data(self, data):
        self.text.append(data)
        if self.in_script:
            self.scripts[-1] += data


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.bundle = fixture()

    def errors(self):
        return '\n'.join(dashboard.validate_bundle(self.bundle))

    def test_example_valid_and_uses_real_bundle_counts(self):
        self.assertEqual([], dashboard.validate_bundle(self.bundle))
        document = dashboard.render(self.bundle)
        self.assertIn('同じ 10 有効注文', document)
        self.assertIn('80.0%', document)
        self.assertIn('90.0%', document)
        self.assertNotIn('1,000', document)
        self.assertIn('TD実機検証済みではありません', document)
        self.assertIn('Generated with Treasure Work', document)
        self.assertIn('ローカル集計バンドル', document)

    def test_three_tabs_and_reference_windows_are_rendered(self):
        parsed = ParsedHTML(dashboard.render(self.bundle))
        tabs = [attrs for _, attrs in parsed.tags if attrs.get('role') == 'tab']
        self.assertEqual(['overview', 'products', 'customers'], [a['aria-controls'] for a in tabs])
        self.assertEqual(['true', 'false', 'false'], [a['aria-selected'] for a in tabs])
        self.assertEqual(['7', '30'], [a['data-window'] for _, a in parsed.tags if 'data-window' in a])
        self.assertEqual(6, len([a for _, a in parsed.tags if 'data-window-panel' in a]))
        self.assertIn("event.key === 'ArrowRight'", parsed.scripts[0])
        self.assertIn("event.key === 'Home'", parsed.scripts[0])
        self.assertIn("event.key === 'End'", parsed.scripts[0])

    def test_arbitrary_positive_windows_and_non_7_default(self):
        for rows in self.bundle['datasets'].values():
            for row in rows:
                if row.get('window_days') == 7:
                    row['window_days'] = 2
                elif row.get('window_days') == 30:
                    row['window_days'] = 91
        document = dashboard.render(self.bundle)
        self.assertIn('data-window="2" aria-pressed="true"', document)
        self.assertIn('data-window="91" aria-pressed="false"', document)
        self.assertNotIn('data-window="7"', document)

    def test_unknown_product_labels_are_not_mapped_or_dropped(self):
        for name in ('interest_purchase_matrix', 'view_purchase_pairs', 'copurchase_pairs'):
            for row in self.bundle['datasets'][name]:
                for key in ('product_a', 'product_b'):
                    row[key] = row[key].replace('トレイルバッグ', 'Unknown 完全に未知の商品 "Ω" <限定>')
        document = dashboard.render(self.bundle)
        self.assertIn('Unknown 完全に未知の商品 &quot;Ω&quot; &lt;限定&gt;', document)
        self.assertNotIn('A デイパック', document)

    def test_script_termination_and_event_handler_injection_is_literal(self):
        attack = '</script><script>window.PWNED=1</script><img src=x onerror="alert(1)"> & @@QA@@'
        self.bundle['meta']['purchase_source_label'] = attack
        self.bundle['datasets']['qa_results'][0]['reason'] = attack
        for row in self.bundle['datasets']['interest_purchase_matrix']:
            row['product_a'] = row['product_a'] + attack
        document = dashboard.render(self.bundle)
        parsed = ParsedHTML(document)
        self.assertEqual(1, len(parsed.scripts))
        self.assertNotIn('PWNED', parsed.scripts[0])
        self.assertFalse(any(tag == 'img' for tag, _ in parsed.tags))
        self.assertFalse(any('onerror' in attrs for _, attrs in parsed.tags))
        self.assertIn('&lt;/script&gt;&lt;script&gt;window.PWNED=1', document)
        self.assertIn(attack, ''.join(parsed.text))
        # Replacements are one pass; literal template markers are not interpreted.
        self.assertIn('@@QA@@', document)

    def test_optional_datasets_unavailable_not_zero(self):
        empty_optional(self.bundle)
        document = dashboard.render(self.bundle)
        self.assertIn('関心×購入: 算出不可', document)
        self.assertIn('購入併買: 算出不可', document)
        self.assertIn('顧客区分: 算出不可', document)
        self.assertNotIn('>0</td>', document)

    def test_missing_datasets_or_meta_fields_refused(self):
        for key in ('window_summary', 'qa_results', 'source_summary'):
            with self.subTest(dataset=key):
                bundle = fixture()
                del bundle['datasets'][key]
                self.assertTrue(dashboard.validate_bundle(bundle))
        for key in dashboard.META_FIELDS:
            with self.subTest(meta=key):
                bundle = fixture()
                del bundle['meta'][key]
                self.assertTrue(dashboard.validate_bundle(bundle))

    def test_missing_or_mixed_run_in_every_dataset_refused(self):
        for name in ('window_summary', 'interest_purchase_matrix', 'view_purchase_pairs', 'copurchase_pairs', 'qa_results'):
            for value in (None, 'different-run'):
                with self.subTest(dataset=name, value=value):
                    bundle = fixture()
                    if value is None:
                        del bundle['datasets'][name][0]['run_id']
                    else:
                        bundle['datasets'][name][0]['run_id'] = value
                    self.assertTrue(dashboard.validate_bundle(bundle))

    def test_reject_raw_ids_unexpected_datasets_and_columns(self):
        for label, mutate in (
            ('row order_id', lambda b: b['datasets']['window_summary'][0].update(order_id='raw-secret')),
            ('row customer_key', lambda b: b['datasets']['qa_results'][0].update(customer_key='raw-secret')),
            ('raw dataset', lambda b: b['datasets'].update(order_paths=[{'order_key': 'raw-secret'}])),
            ('meta secret', lambda b: b['meta'].update(api_key='raw-secret')),
        ):
            with self.subTest(label=label):
                bundle = fixture()
                mutate(bundle)
                self.assertTrue(dashboard.validate_bundle(bundle))
                with self.assertRaises(ValueError):
                    dashboard.render(bundle)

    def test_only_published_or_explicit_validated_preview(self):
        self.bundle['meta']['status'] = 'validated'
        self.assertIn('published required', self.errors())
        with self.assertRaises(ValueError):
            dashboard.render(self.bundle)
        self.assertEqual([], dashboard.validate_bundle(self.bundle, allow_validated=True))
        document = dashboard.render(self.bundle, allow_validated=True)
        self.assertIn('VALIDATED — NOT PUBLISHED', document)
        self.assertIn('未公開・検証プレビュー', document)
        for state in ('failed', 'partial', 'building', 'published ', 'design'):
            self.bundle['meta']['status'] = state
            self.assertTrue(dashboard.validate_bundle(self.bundle, allow_validated=True))

    def test_synthetic_provenance_cannot_claim_td_verification(self):
        self.bundle['meta']['mock'] = False
        self.assertIn('meta.mock', self.errors())
        self.bundle['meta']['mock'] = True
        self.bundle['meta']['validation_level'] = 'td_production_like'
        self.assertIn('meta.mock', self.errors())
        self.bundle['meta']['mock'] = False
        document = dashboard.render(self.bundle)
        self.assertIn('申告値', document)
        self.assertIn('HTML生成自体はTD実機QAを実行・証明しません', document)

    def test_hard_qa_failed_not_run_and_empty_refused(self):
        for state in ('fail', 'not_run'):
            self.bundle['datasets']['qa_results'][0]['status'] = state
            self.assertIn('hard QA', self.errors())
            with self.assertRaises(ValueError):
                dashboard.render(self.bundle, allow_validated=True)
        self.bundle['datasets']['qa_results'] = []
        self.assertIn('must not be empty', self.errors())

    def test_default_qa_severity_is_hard(self):
        del self.bundle['datasets']['qa_results'][0]['severity']
        self.bundle['datasets']['qa_results'][0]['status'] = 'fail'
        self.assertIn('hard QA fail', self.errors())

    def test_counts_must_be_nonnegative_finite_integers(self):
        for value in (-1, float('nan'), float('inf'), float('-inf'), True, '10', None, 1.2):
            with self.subTest(value=value):
                bundle = fixture()
                bundle['datasets']['window_summary'][0]['total_orders'] = value
                self.assertTrue(dashboard.validate_bundle(bundle))
        for value in (float('nan'), float('inf'), -0.1, True, '0.25'):
            with self.subTest(ratio=value):
                bundle = fixture()
                bundle['datasets']['copurchase_pairs'][0]['support'] = value
                self.assertTrue(dashboard.validate_bundle(bundle))

    def test_summary_conservation_and_quality_axes(self):
        for key in dashboard.SUMMARY_FIELDS:
            with self.subTest(key=key):
                bundle = fixture()
                bundle['datasets']['window_summary'][0][key] += 1
                self.assertTrue(dashboard.validate_bundle(bundle))

    def test_fixed_order_cohort_and_baskets_across_windows(self):
        empty_optional(self.bundle)
        self.bundle['datasets']['window_summary'][1] = copy.deepcopy(self.bundle['datasets']['window_summary'][0])
        row = self.bundle['datasets']['window_summary'][1]
        row['window_days'] = 30
        row['purchase_complete_orders'] -= 1
        row['purchase_partial_orders'] += 1
        self.assertIn('immutable', self.errors())

    def test_copurchase_immutable_zero_window_and_canonical_pair(self):
        document = dashboard.render(self.bundle)
        # Both window sections contain exactly the same server-rendered co-purchase table.
        pattern = r'<h2>購入併買（ウィンドウ非依存）</h2>(.*?)(?=</div></div>|</div></section>)'
        tables = re.findall(pattern, document, re.S)
        self.assertEqual(2, len(tables))
        self.assertEqual(tables[0], tables[1])
        self.bundle['datasets']['copurchase_pairs'][0]['window_days'] = 7
        self.assertIn('copurchase_pairs must use 0', self.errors())
        self.bundle['datasets']['copurchase_pairs'][0]['window_days'] = 0
        self.bundle['datasets']['copurchase_pairs'][0]['product_a'] = 'ボトル & マグ'
        self.assertIn('canonical', self.errors())

    def test_invalid_pair_denominators_and_ratios(self):
        for field, value in (('joint_orders', 7), ('antecedent_orders', 9),
                             ('universe_orders', 9), ('support', 0),
                             ('confidence', None), ('lift', 1)):
            with self.subTest(field=field):
                bundle = fixture()
                bundle['datasets']['copurchase_pairs'][0][field] = value
                self.assertTrue(dashboard.validate_bundle(bundle))
        self.bundle['datasets']['view_purchase_pairs'][0]['universe_orders'] = 5
        self.assertIn('view-purchase universe', self.errors())

    def test_zero_denominators_require_null_and_render_dash(self):
        empty_optional(self.bundle)
        for row in self.bundle['datasets']['window_summary']:
            for key in dashboard.SUMMARY_FIELDS:
                row[key] = 0
        self.bundle['datasets']['copurchase_pairs'] = [{
            'run_id': self.bundle['meta']['run_id'], 'window_days': 0,
            'product_a': 'A', 'product_b': 'B', 'joint_orders': 0,
            'antecedent_orders': 0, 'consequent_orders': 0, 'universe_orders': 0,
            'support': None, 'confidence': None, 'lift': None, 'low_support': True,
        }]
        self.assertEqual([], dashboard.validate_bundle(self.bundle))
        document = dashboard.render(self.bundle)
        self.assertIn('>—</td>', document)
        self.assertNotIn('nan', document.lower())
        self.assertNotIn('>0.0%</td>', document)
        self.bundle['datasets']['copurchase_pairs'][0]['support'] = 0
        self.assertIn('zero denominator', self.errors())

    def test_observed_cv_is_not_mislabeled_as_real_orders(self):
        self.bundle['meta']['source_mode'] = 'web_only'
        self.bundle['meta']['count_unit'] = 'observed_cv'
        document = dashboard.render(self.bundle)
        self.assertIn('同じ 10 観測CV', document)
        self.assertIn('<dt>集計単位</dt><dd>観測CV</dd>', document)
        self.assertNotIn('有効注文', document)
        self.bundle['meta']['source_mode'] = 'purchase_join'
        self.assertIn('purchase_join requires count_unit=order', self.errors())

    def test_source_customer_partitions_and_window_coverage(self):
        for row in self.bundle['datasets']['window_summary']:
            source = dict(row, source='未知の流入 & <新規>')
            self.bundle['datasets']['source_summary'].append(source)
            for status in dashboard.CUSTOMERS:
                customer = dict(row, customer_status=status)
                if status != 'unknown':
                    customer.update({field: 0 for field in dashboard.SUMMARY_FIELDS})
                self.bundle['datasets']['customer_summary'].append(customer)
        self.assertEqual([], dashboard.validate_bundle(self.bundle))
        document = dashboard.render(self.bundle)
        self.assertIn('未知の流入 &amp; &lt;新規&gt;', document)
        self.assertIn('判定不明', document)
        self.bundle['datasets']['customer_summary'].pop()
        self.assertIn('partition sum differs', self.errors())

    def test_sparse_matrix_missing_cells_are_not_zero(self):
        self.bundle['datasets']['interest_purchase_matrix'] = [
            row for row in self.bundle['datasets']['interest_purchase_matrix']
            if not (row['product_a'] == 'ボトル & マグ' and row['product_b'] == 'ボトル & マグ')]
        document = dashboard.render(self.bundle)
        self.assertIn('>—</td>', document)
        self.assertIn('未提供セルは0とみなしません', document)

    def test_path_aggregation_before_top_five_and_escaping(self):
        for window in (7, 30):
            base = {'run_id': self.bundle['meta']['run_id'], 'window_days': window,
                    'source': '流入', 'landing_label': '<着地>', 'landing_product': None,
                    'interest_product': '商品X', 'interest_basis': 'first_product_view',
                    'browse_type': 'multi_product', 'purchased_products': ['商品Y', '商品X'], 'orders': 1}
            self.bundle['datasets']['path_summary'].extend([copy.deepcopy(base), copy.deepcopy(base)])
        document = dashboard.render(self.bundle)
        self.assertIn('&lt;着地&gt;', document)
        self.assertIn('上位5表示パターン以外・未提供経路: 8', document)
        self.assertIn('商品X / 商品Y', document)

    def test_partial_duplicate_and_unknown_window_datasets_refused(self):
        self.bundle['datasets']['view_purchase_pairs'].pop()
        self.assertIn('incomplete/unknown windows', self.errors())
        self.bundle = fixture()
        self.bundle['datasets']['window_summary'].append(copy.deepcopy(self.bundle['datasets']['window_summary'][0]))
        self.assertIn('duplicate window', self.errors())
        self.bundle = fixture()
        self.bundle['datasets']['interest_purchase_matrix'][0]['window_days'] = 999
        self.assertIn('incomplete/unknown windows', self.errors())

    def test_official_svg_root_and_fonts_are_preserved_exactly(self):
        mock_html = (ROOT / 'examples/dashboard-design.html').read_text(encoding='utf-8')
        document = dashboard.render(self.bundle)
        for pattern in (r'  :root \{.*?\n  \}', r'<svg class="tas-logo".*?</svg>'):
            self.assertEqual(re.search(pattern, mock_html, re.S).group(0), re.search(pattern, document, re.S).group(0))
        fonts = [line for line in mock_html.splitlines() if '<link ' in line and ('fonts.google' in line or 'fonts.gstatic' in line)]
        for line in fonts:
            self.assertIn(line, document)

    def test_no_external_scripts_or_network_logic(self):
        parsed = ParsedHTML(dashboard.render(self.bundle))
        for tag, attrs in parsed.tags:
            self.assertFalse(tag == 'script' and 'src' in attrs)
            if 'href' in attrs and attrs['href'].startswith('https://'):
                self.assertRegex(attrs['href'], r'^https://fonts\.(googleapis|gstatic)\.com(?:/|$)')
        script = parsed.scripts[0]
        self.assertNotRegex(script, r'\b(fetch|XMLHttpRequest|WebSocket|sendBeacon)\s*\(')
        self.assertNotIn('innerHTML', script)
        self.assertIn("connect-src 'none'", dashboard.render(self.bundle))

    def test_previous_html_preserved_on_validation_failure_even_with_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'dashboard.html'
            out.write_text('PREVIOUS APPROVED HTML', encoding='utf-8')
            self.bundle['datasets']['qa_results'][0]['status'] = 'fail'
            with self.assertRaises(ValueError):
                dashboard.write_dashboard(self.bundle, out, overwrite=True)
            self.assertEqual('PREVIOUS APPROVED HTML', out.read_text())
            self.assertEqual(['dashboard.html'], [p.name for p in Path(directory).iterdir()])

    def test_no_overwrite_without_explicit_flag_and_atomic_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'dashboard.html'
            out.write_text('previous', encoding='utf-8')
            with self.assertRaises(FileExistsError):
                dashboard.write_dashboard(self.bundle, out)
            self.assertEqual('previous', out.read_text())
            real_replace = dashboard.os.replace
            seen = []

            def replace(source, destination):
                self.assertEqual(out.parent, Path(source).parent)
                self.assertEqual('previous', out.read_text())
                self.assertIn('</html>', Path(source).read_text())
                seen.append(True)
                return real_replace(source, destination)

            with mock.patch.object(dashboard.os, 'replace', side_effect=replace):
                dashboard.write_dashboard(self.bundle, out, overwrite=True)
            self.assertEqual([True], seen)
            self.assertIn('<!DOCTYPE html>', out.read_text())
            self.assertEqual(1, len(list(Path(directory).iterdir())))

    def test_previous_html_preserved_on_replace_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'dashboard.html'
            out.write_text('previous')
            with mock.patch.object(dashboard.os, 'replace', side_effect=OSError('simulated disk error')):
                with self.assertRaises(OSError):
                    dashboard.write_dashboard(self.bundle, out, overwrite=True)
            self.assertEqual('previous', out.read_text())
            self.assertEqual(1, len(list(Path(directory).iterdir())))

    def test_exclusive_creation_preserves_concurrent_writer(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'dashboard.html'
            original_open = dashboard.os.open

            def concurrent_open(path, flags, *args, **kwargs):
                if path == out:
                    out.write_text('concurrent writer')
                return original_open(path, flags, *args, **kwargs)

            with mock.patch.object(dashboard.os, 'open', side_effect=concurrent_open):
                with self.assertRaises(FileExistsError):
                    dashboard.write_dashboard(self.bundle, out)
            self.assertEqual('concurrent writer', out.read_text())
            self.assertEqual(1, len(list(Path(directory).iterdir())))

    def test_cli_local_bundle_output_and_failure_preserves_previous(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'dashboard.html'
            command = [sys.executable, '-I', str(SCRIPT), '--bundle', str(ROOT / 'examples/sample-bundle.json'), '--out', str(out)]
            success = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(0, success.returncode, success.stderr)
            previous = out.read_bytes()
            refused = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(1, refused.returncode)
            self.assertIn('get user approval', refused.stderr)
            self.assertEqual(previous, out.read_bytes())
            bundle_file = Path(directory) / 'invalid.json'
            bundle_file.write_text('{"meta":{},"meta":{},"datasets":{}}')
            bad = subprocess.run([sys.executable, '-I', str(SCRIPT), '--bundle', str(bundle_file), '--out', str(out), '--overwrite'], capture_output=True, text=True)
            self.assertEqual(1, bad.returncode)
            self.assertIn('duplicate JSON object key', bad.stderr)
            self.assertEqual(previous, out.read_bytes())

    def test_cli_validated_requires_explicit_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle_file, out = Path(directory) / 'bundle.json', Path(directory) / 'dashboard.html'
            self.bundle['meta']['status'] = 'validated'
            bundle_file.write_text(json.dumps(self.bundle))
            command = [sys.executable, '-I', str(SCRIPT), '--bundle', str(bundle_file), '--out', str(out)]
            self.assertEqual(1, subprocess.run(command, capture_output=True).returncode)
            self.assertFalse(out.exists())
            success = subprocess.run(command + ['--allow-validated'], text=True, capture_output=True)
            self.assertEqual(0, success.returncode, success.stderr)
            self.assertIn('NOT PUBLISHED', out.read_text())


if __name__ == '__main__':
    unittest.main()
