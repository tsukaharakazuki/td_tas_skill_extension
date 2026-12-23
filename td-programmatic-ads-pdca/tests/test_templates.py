"""Offline logical smoke tests, NOT TD Trino/Digdag execution.

SQLite runs a compatible SELECT subset on synthetic data. Its DECIMAL type is
not Trino DECIMAL; capacity precision is checked structurally here and covered
numerically by the Python scorer tests. TD runtime/serializer QA remains required.
"""
import importlib.util
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
QUERIES = ROOT / 'assets' / 'project-template' / 'queries'
spec = importlib.util.spec_from_file_location('score_reference', ROOT / 'scripts' / 'score_reference.py')
scorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scorer)
PARAMS = {
    'feature_database': 'features', 'feature_table': 'products',
    'output_database': 'outputs', 'candidate_table': 'candidate',
    'as_of_epoch': 1800000000, 'policy_version': 'example-v1',
    'sales_weight': 0.6, 'freshness_weight': 0.4,
    'priority_threshold': 0.65, 'max_priority_share': 0.2,
}


def render(name, params):
    text = (QUERIES / name).read_text(encoding='utf-8')
    return re.sub(r'\$\{([a-z_]+)\}', lambda m: str(params[m[1]]), text)


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.create_function('FLOOR', 1, math.floor)
        self.db.execute("ATTACH DATABASE ':memory:' AS features")
        self.db.execute("ATTACH DATABASE ':memory:' AS outputs")
        self.db.execute('CREATE TABLE features.products (product_key TEXT, eligible BOOLEAN, sales_velocity_norm DOUBLE, freshness_norm DOUBLE, feature_as_of BIGINT)')
        self.p = dict(PARAMS)

    def tearDown(self):
        self.db.close()

    def add(self, rows):
        self.db.executemany('INSERT INTO features.products VALUES (?, ?, ?, ?, ?)', [
            (r['product_key'], r['eligible'], r.get('sales_velocity_norm'), r.get('freshness_norm'), r.get('feature_as_of', self.p['as_of_epoch'])) for r in rows
        ])

    def input_check(self):
        return dict(self.db.execute(render('validate_features.sql', self.p)).fetchone())

    def output_check(self):
        return dict(self.db.execute(render('validate_scores.sql', self.p)).fetchone())

    def build(self):
        self.db.execute('CREATE TABLE outputs.candidate AS ' + render('score_growth.sql', self.p))
        return [dict(r) for r in self.db.execute('SELECT * FROM outputs.candidate ORDER BY product_key')]

    def policy(self):
        return {'policy_version': self.p['policy_version'], 'objectives': [{
            'name': 'growth', 'threshold': self.p['priority_threshold'],
            'max_priority_share': self.p['max_priority_share'],
            'components': [{'field': 'sales_velocity_norm', 'weight': self.p['sales_weight']}, {'field': 'freshness_norm', 'weight': self.p['freshness_weight']}],
        }]}

    def compare(self, rows):
        self.add(rows)
        actual = self.build()
        expected = sorted(scorer.score_products(rows, self.policy()), key=lambda x: x['product_key'])
        self.assertEqual(len(actual), len(expected))
        for got, want in zip(actual, expected):
            for key in ('product_key', 'growth_priority', 'growth_reason', 'policy_version'):
                self.assertEqual(got[key], want[key])
            if want['growth_score'] is None:
                self.assertIsNone(got['growth_score'])
            else:
                self.assertAlmostEqual(got['growth_score'], want['growth_score'], places=12)
        self.assertEqual(self.output_check()['violation_count'], 0)
        return actual

    def test_example_matches_reference(self):
        self.compare(json.loads((ROOT / 'examples' / 'products.json').read_text()))

    def test_ineligible_and_missing_reason_matches(self):
        self.compare([{'product_key': 'A', 'eligible': False}])

    def test_threshold_boundary_and_tie(self):
        self.p.update(priority_threshold=0.5, max_priority_share=0.5, sales_weight=1.0, freshness_weight=0.0)
        got = self.compare([{'product_key': key, 'eligible': True, 'sales_velocity_norm': 0.5, 'freshness_norm': 1.0} for key in ('B', 'A')])
        self.assertEqual([r['product_key'] for r in got if r['growth_priority']], ['A'])

    def test_zero_capacity_keeps_all_rows(self):
        self.p['max_priority_share'] = 0
        got = self.compare([{'product_key': 'A', 'eligible': True, 'sales_velocity_norm': 1.0, 'freshness_norm': 1.0}])
        self.assertEqual(got[0]['growth_priority'], 0)

    def test_all_ineligible(self):
        self.compare([{'product_key': 'A', 'eligible': False, 'sales_velocity_norm': 1.0, 'freshness_norm': 1.0}])

    def test_missing_features_in_denominator(self):
        self.p['max_priority_share'] = 0.5
        self.compare([{'product_key': 'A', 'eligible': True, 'sales_velocity_norm': 1.0, 'freshness_norm': 1.0}, {'product_key': 'B', 'eligible': True}])

    def test_empty_input_gate_fails(self):
        self.assertGreater(self.input_check()['violation_count'], 0)

    def test_duplicate_input_gate_fails(self):
        self.add([{'product_key': 'A', 'eligible': True}, {'product_key': 'A', 'eligible': True}])
        self.assertGreater(self.input_check()['violation_count'], 0)

    def test_out_of_range_input_gate_fails(self):
        self.add([{'product_key': 'A', 'eligible': True, 'sales_velocity_norm': 1.1}])
        self.assertGreater(self.input_check()['violation_count'], 0)

    def test_missing_key_or_eligibility_gate_fails(self):
        self.add([{'product_key': ' ', 'eligible': None}])
        self.assertGreater(self.input_check()['violation_count'], 0)

    def test_unscored_product_is_valid_input(self):
        self.add([{'product_key': 'A', 'eligible': True}])
        self.assertEqual(self.input_check()['violation_count'], 0)

    def test_other_snapshot_is_not_scored(self):
        self.add([{'product_key': 'old', 'eligible': True, 'feature_as_of': 1}, {'product_key': 'new', 'eligible': True}])
        self.assertEqual([r['product_key'] for r in self.build()], ['new'])
        self.assertEqual(self.output_check()['violation_count'], 0)

    def test_tampered_flag_gate_fails(self):
        self.add([{'product_key': 'A', 'eligible': False}])
        self.build()
        self.db.execute('UPDATE outputs.candidate SET growth_priority=1')
        self.assertGreater(self.output_check()['violation_count'], 0)

    def test_replaced_product_gate_fails(self):
        self.add([{'product_key': 'A', 'eligible': True}])
        self.build()
        self.db.execute("UPDATE outputs.candidate SET product_key='other'")
        self.assertGreater(self.output_check()['violation_count'], 0)

    def test_capacity_uses_decimal_in_both_queries(self):
        for name in ('score_growth.sql', 'validate_scores.sql'):
            sql = (QUERIES / name).read_text()
            self.assertIn('DECIMAL(20,0)', sql)
            self.assertIn("CAST('${max_priority_share}' AS DECIMAL(18,17))", sql)

    def test_workflow_is_disabled_and_has_quality_stops(self):
        root = ROOT / 'assets' / 'project-template'
        config = (root / 'config' / 'params.yml').read_text()
        dag = (root / 'main.dig').read_text()
        self.assertIn('allow_td_writes: false', config)
        self.assertNotIn('schedule:', dag)
        self.assertIn('fail>:', dag)
        self.assertNotIn('http>:', dag)
        self.assertNotIn('mail>:', dag)
        for path in re.findall(r'td>:\s*(\S+)', dag):
            self.assertTrue((root / path).is_file())
        self.assertEqual(json.loads((root / 'tdx.json').read_text())['workflow_project'], 'YOUR_APPROVED_WORKFLOW_PROJECT')

    def test_example_policy_matches_template_defaults(self):
        policy = json.loads((ROOT / 'examples' / 'policy.json').read_text())
        self.assertEqual(policy, self.policy())


if __name__ == '__main__':
    unittest.main()
