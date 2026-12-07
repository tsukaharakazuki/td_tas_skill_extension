import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import pbp_model as model
import export_workbook as workbook


def sample():
    return model.load_plan(ROOT / 'examples' / 'sample-plan.json')


def ready_plan():
    p = sample()
    p['roles'] = p['roles'][:1]
    p['tests'] = p['tests'][:2]
    p['status'] = 'reviewed'
    p['open_questions'] = []
    p['roles'][0]['reviewed_categories'] = list(model.CATEGORIES)
    for r in p['resources']:
        r['verified'] = True
        r['evidence'] = 'Synthetic test inventory, not a live account'
    model.validate_plan(p, ready=True)
    return p


class PlanTests(unittest.TestCase):
    def test_sample_valid_but_not_ready(self):
        p = sample()
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_ready_fixture(self):
        model.validate_plan(ready_plan(), ready=True)

    def test_digest_stable_and_sensitive(self):
        p = sample()
        self.assertEqual(model.plan_digest(p), model.plan_digest(dict(reversed(list(p.items())))))
        p['title'] += ' changed'
        self.assertNotEqual(model.plan_digest(p), model.plan_digest(sample()))

    def test_reject_unknown_permission_and_operations(self):
        for key, grants in [('Unknown', []), ('MasterSegmentColumn', [{'operation': 'view_non_pii'}]),
                            ('MasterSegmentConfigs', [{'operation': 'full'}]),
                            ('Databases', [{'operation': 'query', 'ids': 'analytics_mart'}])]:
            p = sample(); p['roles'][0]['permissions'] = {key: grants}
            with self.subTest(key=key), self.assertRaises(ValueError):
                model.validate_plan(p)

    def test_reject_duplicate_names_and_json_keys(self):
        p = sample(); p['roles'][1]['name'] = p['roles'][0]['name']
        with self.assertRaises(ValueError):
            model.validate_plan(p)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'bad.json'
            path.write_text('{"schema_version":1,"schema_version":2}')
            with self.assertRaises(ValueError):
                model.load_plan(path)

    def test_reject_nan(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'bad.json'; path.write_text('{"schema_version":NaN}')
            with self.assertRaises(ValueError):
                model.load_plan(path)

    def test_reject_unknown_target_url(self):
        p = sample(); p['target']['host'] = 'https://attacker.invalid'
        with self.assertRaises(ValueError):
            model.validate_plan(p)

    def test_require_numeric_selectors(self):
        for ids in ('1,', '-1', '1,1', '0', '1/../../x'):
            p = sample(); p['roles'][0]['permissions']['Databases'][0]['ids'] = ids
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                model.validate_plan(p)

    def test_unverified_inventory_blocks_ready(self):
        p = ready_plan(); p['resources'][0]['verified'] = False
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_risky_operation_needs_ack(self):
        p = ready_plan(); p['roles'][0]['permissions']['Databases'].append({'operation': 'download'})
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)
        p['roles'][0]['risk_acknowledgements'] = ['Databases.download']
        model.validate_plan(p, ready=True)

    def test_admin_design_not_ready(self):
        p = ready_plan(); p['roles'][0]['user_type'] = 'administrator'
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_manual_steps_and_missing_review_stop(self):
        for field, value in [('manual_steps', ['Need approval']), ('reviewed_categories', ['database'])]:
            p = ready_plan(); p['roles'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                model.validate_plan(p, ready=True)

    def test_acceptance_both_allow_and_deny(self):
        p = ready_plan(); p['tests'] = p['tests'][:1]
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_fail_blocks_but_not_run_is_honest(self):
        p = ready_plan(); p['tests'][0]['actual'] = 'fail'
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_column_scope_and_tag_inventory(self):
        p = ready_plan(); p['roles'][0]['column_permissions'][0]['scope']['names'] = []
        with self.assertRaises(ValueError):
            model.validate_plan(p)
        p = ready_plan(); p['roles'][0]['column_permissions'][0]['tags'] = ['unverified']
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_column_incompatible_rules(self):
        p = sample(); p['roles'][0]['column_permissions'] = [{'tags':['pii'], 'except':True, 'masking':'hash'}]
        with self.assertRaises(ValueError):
            model.validate_plan(p)

    def test_migration_only_rejected(self):
        p = sample(); p['roles'][0]['permissions']['MasterSegmentAllColumns'] = [
            {'operation':'blocked_only_for_migration_purpose', 'audience_id':'1'}]
        with self.assertRaises(ValueError):
            model.validate_plan(p)

    def test_global_selector_does_not_pretend_to_limit_access(self):
        p = sample(); p['roles'][0]['permissions'] = {'Databases':[{'operation':'manage', 'ids':'1001'}]}
        with self.assertRaises(ValueError):
            model.validate_plan(p)

    def test_masking_with_db_edit_stops_creation(self):
        p = ready_plan()
        p['roles'][0]['column_permissions'][0]['masking'] = 'hash'
        p['roles'][0]['permissions']['Databases'] = [{'operation':'edit', 'ids':'1001'}]
        p['roles'][0]['risk_acknowledgements'] = ['Databases.edit']
        with self.assertRaises(ValueError):
            model.validate_plan(p, ready=True)

    def test_no_explicit_deny_inferred(self):
        self.assertIn('未指定', model.selection_text(sample()['roles'][0], 'Databases', 'manage'))


class ExportTests(unittest.TestCase):
    def test_xlsx_valid_xml_and_no_macros(self):
        p = sample()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'plan.xlsx'
            workbook.write_xlsx(path, workbook.build_tables(p))
            with ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                for name in z.namelist():
                    ET.fromstring(z.read(name))
                self.assertEqual(len([x for x in z.namelist() if x.startswith('xl/worksheets/')]), 11)
                self.assertFalse(any('vba' in n.lower() for n in z.namelist()))
                text = z.read('xl/worksheets/sheet2.xml').decode()
                self.assertIn('Databases', text)
                self.assertIn('LlmProject', text)
                self.assertIn('column_permissions', text)

    def test_formula_payload_stays_text(self):
        p = sample(); p['title'] = '=HYPERLINK("https://attacker.invalid","x")'
        data = workbook.sheet_xml(workbook.build_tables(p)[0][1], 1)
        self.assertNotIn('<f>', data)
        self.assertIn('t="inlineStr"', data)

    def test_outputs_no_network_and_raw_sheets(self):
        with tempfile.TemporaryDirectory() as d, patch('urllib.request.urlopen', side_effect=AssertionError('network')):
            xlsx = Path(d) / 'a.xlsx'; payload = Path(d) / 'sheets.json'
            workbook.main(['--plan', str(ROOT/'examples/sample-plan.json'), '--output', str(xlsx), '--sheets-json', str(payload)])
            out = json.loads(payload.read_text())
            self.assertEqual(out['valueInputOption'], 'RAW')
            self.assertEqual(len(out['sheets']), 11)
            with self.assertRaises(ValueError):
                workbook.main(['--plan', str(ROOT/'examples/sample-plan.json'), '--output', str(xlsx)])

    def test_catalog_coverage_in_matrix(self):
        tables = workbook.build_tables(sample())
        self.assertEqual(len(tables[1][1]), 7 + len(list(model.controls())) + 1)
        self.assertEqual(len(model.SPEC['resources']), 26)


if __name__ == '__main__':
    unittest.main()
