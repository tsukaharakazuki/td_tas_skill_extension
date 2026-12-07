"""Offline examples of inventory summaries, missing data and scope boundaries."""
import copy
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import inventory_report as report
from inventory_fetch import load_snapshot


def fixture():
    return load_snapshot(ROOT / 'examples/sample-inventory.json')


class InventoryReportTests(unittest.TestCase):
    def test_sample_counts_and_partial_not_zero(self):
        result = report.analyze(fixture())
        self.assertEqual(result['counts']['policies_listed'], 4)
        self.assertEqual(result['counts']['fully_collected_policies'], 3)
        self.assertEqual(result['counts']['partially_collected_policies'], 1)
        self.assertEqual(result['counts']['confirmed_zero_assignment_policies'], 1)
        self.assertIsNone(result['policies'][3]['users_observed_count'])
        self.assertEqual(result['counts']['policies_with_broad_scope'], 1)

    def test_shared_user_and_same_explicit_definition(self):
        result = report.analyze(fixture())
        self.assertEqual(result['same_explicit_definition_groups'], [['1002', '1003']])
        self.assertEqual(result['users_with_multiple_policies'], [{'user_id':'9001','policy_ids':['1001','1002']}])
        self.assertTrue(any(f['code'] == 'multiple_assignments' for f in result['findings']))

    def test_unknown_resource_preserved_and_flagged(self):
        result = report.analyze(fixture())
        unknown = [g for g in result['grants'] if g['resource'] == 'FutureResource']
        self.assertEqual(unknown[0]['grant'], {'operation':'future_read','selector':'sample_only'})
        self.assertFalse(unknown[0]['recognized'])
        self.assertTrue(any(f['code']=='unrecognized_permission' and f['policy_id']=='1004' for f in result['findings']))

    def test_unknown_operation_or_selector_not_interpreted(self):
        for grant in ({'operation':['manage']}, {'operation':'manage','undocumented':'x'}, {'operation':'future_operation'}):
            with self.subTest(grant=grant):
                category, label, recognized = report.grant_info('Databases', grant)
                self.assertFalse(recognized)
                self.assertEqual(category, 'unrecognized')

    def test_missing_required_scope_not_interpreted(self):
        self.assertFalse(report.grant_info('Databases', {'operation':'query'})[2])

    def test_unavailable_permissions_are_not_no_grants(self):
        snapshot = fixture()
        p = snapshot['policies'][0]
        p['sections']['permissions'] = {'status':'unavailable','error':'read_failed'}
        result = report.analyze(snapshot)
        self.assertIsNone(result['policies'][0]['explicit_grant_count'])
        self.assertNotIn('no_explicit_grants', [f['code'] for f in result['findings'] if f['policy_id']==p['id']])
        matrix = report.tables(snapshot, result)[2][1]
        self.assertEqual(matrix[1][4], '未取得（不明）')

    def test_count_mismatch_is_flagged(self):
        snapshot = fixture(); snapshot['policies'][0]['user_count'] = 2
        result = report.analyze(snapshot)
        self.assertTrue(any(f['code']=='assignment_count_mismatch' for f in result['findings']))

    def test_no_observed_assignment_does_not_mean_unused(self):
        result = report.analyze(fixture())
        text = report.markdown(result)
        self.assertIn('未使用とは断定しません', text)
        self.assertIn('実効権限の完全な判定ではありません', text)
        self.assertNotIn('削除してください', text)

    def test_unknown_columns_not_compared_as_identical(self):
        snapshot = fixture()
        for p in snapshot['policies'][1:3]:
            p['sections']['column_permissions']['data'][0]['unknown_scope'] = 'new'
        result = report.analyze(snapshot)
        self.assertEqual(result['same_explicit_definition_groups'], [])
        self.assertTrue(any(f['code']=='unrecognized_column' for f in result['findings']))

    def test_mask_except_and_visibility_not_consent(self):
        snapshot = fixture()
        p = snapshot['policies'][0]
        p['sections']['permissions']['data']['MasterSegmentAllColumns'] = [{'operation':'view_pii','audience_id':'3'}]
        p['sections']['column_permissions']['data'] = [{'tags':['pii'],'except':True}]
        result = report.analyze(snapshot)
        messages = [f['message'] for f in result['findings']]
        self.assertTrue(any('denyではなく' in m for m in messages))
        self.assertTrue(any('PII指定でもActivation出力は可能' in m for m in messages))
        self.assertTrue(any('匿名化の保証ではありません' in m for m in messages))

    def test_zero_policy_account_is_valid(self):
        snapshot = fixture(); snapshot['policies'] = []; snapshot['collection']['policies_listed'] = 0
        result = report.analyze(snapshot)
        self.assertEqual(result['counts']['policies_listed'], 0)
        self.assertIn('安全・無権限を保証する意味ではありません', report.markdown(result))
        self.assertEqual(len(report.tables(snapshot, result)), 8)

    def test_summary_digest_stable_and_sensitive(self):
        snapshot = fixture()
        value = report.digest(snapshot)
        self.assertEqual(value, report.digest(dict(reversed(list(snapshot.items())))))
        snapshot['policies'][0]['name'] += '_changed'
        self.assertNotEqual(value, report.digest(snapshot))

    def test_markdown_escapes_injected_links(self):
        snapshot = fixture(); snapshot['policies'][0]['name'] = '[click](https://attacker.invalid) <img src=x>'
        text = report.markdown(report.analyze(snapshot))
        self.assertNotIn('<img', text)
        self.assertNotIn('[click]', text)
        self.assertIn('&lt;img', text)

    def test_report_writes_only_local_new_private_files(self):
        with tempfile.TemporaryDirectory() as d, patch('urllib.request.build_opener', side_effect=AssertionError('network')):
            output = Path(d)/'report'
            report.main(['--snapshot',str(ROOT/'examples/sample-inventory.json'),'--output-dir',str(output)])
            self.assertEqual({p.name for p in output.iterdir()}, {'summary.json','summary.md','inventory.xlsx','sheets.json'})
            self.assertEqual(json.loads((output/'sheets.json').read_text())['valueInputOption'], 'RAW')
            for path in output.iterdir():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            with self.assertRaises(FileExistsError):
                report.main(['--snapshot',str(ROOT/'examples/sample-inventory.json'),'--output-dir',str(output)])
            self.assertEqual(json.loads((output/'summary.json').read_text())['counts']['policies_listed'],4)

    def test_long_cell_values_are_marked_as_truncated_not_silently_lost(self):
        snapshot = fixture(); snapshot['policies'][0]['description'] = 'あ' * 40000
        result = report.analyze(snapshot)
        self.assertEqual(len(result['policies'][0]['description']),40000)
        rows = report.tables(snapshot,result)[1][1]
        self.assertLessEqual(len(rows[1][2]),30000)
        self.assertIn('元snapshot JSONを参照',rows[1][2])

    def test_xlsx_eight_sheets_and_no_formulas(self):
        snapshot = fixture(); snapshot['policies'][0]['name'] = '=1+1'
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'test.xlsx'
            report.write_xlsx(path, report.tables(snapshot,report.analyze(snapshot)))
            with ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                sheets = [n for n in z.namelist() if n.startswith('xl/worksheets/')]
                self.assertEqual(len(sheets),8)
                for name in z.namelist():
                    root = ET.fromstring(z.read(name))
                    self.assertEqual(len(root.findall('.//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}f')),0)


if __name__ == '__main__':
    unittest.main()
