"""Design invariants and independent reference fixtures; NOT TD SQL tests."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('design_checker', ROOT / 'scripts/check_design.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def classify(interest, products, completeness='complete'):
    if interest is None or completeness != 'complete' or not products:
        return 'unclassified'
    products = set(products)
    if interest not in products:
        return 'other_only'
    return 'interest_only' if len(products) == 1 else 'interest_plus_other'


def status(has_prior, history_complete, identified=True):
    if not identified:
        return 'unknown'
    if has_prior:
        return 'existing'
    return 'new' if history_complete else 'unknown'


def followed_up(origin, next_time, observed_until, horizon):
    if origin + horizon > observed_until:
        return None
    return next_time is not None and origin < next_time <= origin + horizon


class StructureTests(unittest.TestCase):
    def setUp(self):
        config = ROOT / 'templates/project/config'
        self.example = json.loads((config / 'project.example.json').read_text())
        self.schema = json.loads((config / 'config-schema.json').read_text())
        self.plan = json.loads((ROOT / 'templates/project/workflow.plan.json').read_text())

    def test_complete_package(self):
        self.assertEqual(checker.check(ROOT), [])

    def test_unknown_config_key_rejected(self):
        self.example['silent_profile_override'] = 'other_account'
        self.assertTrue(checker.validate_shape(self.example, self.schema))

    def test_bool_is_not_integer_schema_version(self):
        self.example['schema_version'] = True
        self.assertTrue(checker.validate_shape(self.example, self.schema))

    def test_duplicate_windows_rejected(self):
        self.example['run']['lookback_days'] = [7, 7]
        self.assertTrue(checker.validate_shape(self.example, self.schema))

    def test_activation_rejected(self):
        self.example['optional_analysis']['automatic_activation'] = True
        self.assertTrue(checker.validate_shape(self.example, self.schema))

    def test_invalid_mode_rejected(self):
        self.example['source_mode'] = 'merge_and_double_count'
        self.assertTrue(checker.validate_shape(self.example, self.schema))

    def test_delete_before_stage_gate_rejected(self):
        tasks = self.plan['tasks']
        gate = next(i for i, t in enumerate(tasks) if t['kind'] == 'gate')
        delete = next(i for i, t in enumerate(tasks) if t['kind'] == 'delete')
        tasks[gate], tasks[delete] = tasks[delete], tasks[gate]
        self.assertTrue(checker.validate_plan(self.plan))

    def test_publish_without_release_gate_rejected(self):
        tasks = self.plan['tasks']
        gate = next(i for i, t in enumerate(tasks) if t.get('qa_table') == 'qa_release')
        del tasks[gate]
        self.assertTrue(checker.validate_plan(self.plan))

    def test_duplicate_task_id_rejected(self):
        self.plan['tasks'][1]['id'] = self.plan['tasks'][0]['id']
        self.assertTrue(checker.validate_plan(self.plan))

    def test_executable_plan_rejected(self):
        self.plan['executable'] = True
        self.assertTrue(checker.validate_plan(self.plan))

    def test_zero_lookback_rejected(self):
        self.example['run']['lookback_days'] = [0]
        self.assertTrue(checker.validate_shape(self.example, self.schema))


class SemanticReferenceTests(unittest.TestCase):
    def test_disjoint_outcomes_and_unknown(self):
        fixtures = [('A', ['A']), ('A', ['A', 'B']), ('A', ['B']), (None, ['A'])]
        self.assertEqual([classify(*row) for row in fixtures],
                         ['interest_only', 'interest_plus_other', 'other_only', 'unclassified'])

    def test_partial_never_proves_same_or_other(self):
        self.assertEqual(classify('A', ['A'], 'partial'), 'unclassified')
        self.assertEqual(classify('A', ['B'], 'partial'), 'unclassified')

    def test_duplicate_item_lines_do_not_make_copurchase(self):
        self.assertEqual(classify('A', ['A', 'A']), 'interest_only')
        self.assertEqual(len(set(['A', 'A', 'A'])), 1)

    def test_quantity_and_line_count_are_not_frequency(self):
        lines = [('order1', 'A', 3), ('order1', 'B', 1), ('order1', 'C', 1)]
        self.assertEqual(len({line[0] for line in lines}), 1)
        self.assertEqual(sum(line[2] for line in lines), 5)

    def test_purchase_window_is_half_open(self):
        purchase, window = 10_000_000, 7 * 86400
        events = [purchase-window-1, purchase-window, purchase-1, purchase, purchase+1]
        self.assertEqual([t for t in events if purchase-window <= t < purchase],
                         [purchase-window, purchase-1])

    def test_prior_order_proves_existing_without_complete_history(self):
        self.assertEqual(status(True, False), 'existing')
        self.assertEqual(status(False, False), 'unknown')
        self.assertEqual(status(False, True), 'new')
        self.assertEqual(status(False, True, False), 'unknown')

    def test_basket_reference_denominators(self):
        n, antecedent, consequent, joint = 100, 40, 20, 12
        self.assertEqual(joint / n, 0.12)
        self.assertEqual(joint / antecedent, 0.3)
        self.assertAlmostEqual((joint / antecedent) / (consequent / n), 1.5)

    def test_followup_maturity_and_end_inclusion(self):
        origin, horizon = 1_000_000, 90 * 86400
        self.assertTrue(followed_up(origin, origin+horizon, origin+horizon, horizon))
        self.assertIsNone(followed_up(origin, origin+1, origin+horizon-1, horizon))
        self.assertFalse(followed_up(origin, origin+horizon+1, origin+horizon+1, horizon))
        self.assertFalse(followed_up(origin, None, origin+horizon, horizon))
        self.assertFalse(followed_up(origin, origin, origin+horizon, horizon))

    def test_unknown_basket_not_zero_item_purchase(self):
        self.assertEqual(classify('A', [], 'unknown'), 'unclassified')
        self.assertEqual(classify('A', []), 'unclassified')


if __name__ == '__main__':
    unittest.main()
