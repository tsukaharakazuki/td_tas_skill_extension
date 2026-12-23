"""Tests for scripts/score_reference.py. Offline, stdlib only.

Run with: python3 -I tests/test_score_reference.py
"""
import contextlib
import importlib.util
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "score_reference.py"
sys.dont_write_bytecode = True  # keep scripts/__pycache__ out of the tree
_spec = importlib.util.spec_from_file_location("score_reference", SCRIPT)
score_reference = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(score_reference)

validate_policy = score_reference.validate_policy
score_products = score_reference.score_products
REASONS = {"selected", "ineligible", "insufficient_features", "below_threshold", "capacity_limit"}

GROWTH_COMPONENTS = [
    {"field": "sales_velocity_norm", "weight": 0.6},
    {"field": "freshness_norm", "weight": 0.4},
]
HALF_HALF = [
    {"field": "sales_velocity_norm", "weight": 0.5},
    {"field": "freshness_norm", "weight": 0.5},
]
EXAMPLE_POLICY = {
    "policy_version": "example-v1",
    "objectives": [
        {"name": "growth", "threshold": 0.65, "max_priority_share": 0.2,
         "components": GROWTH_COMPONENTS},
    ],
}


def make_policy(*objectives, version="example-v1"):
    return {"policy_version": version, "objectives": list(objectives)}


def make_objective(name="growth", threshold=0.65, share=0.2, components=GROWTH_COMPONENTS):
    return {"name": name, "threshold": threshold, "max_priority_share": share,
            "components": components}


def make_row(key, sales=0.5, fresh=0.5, eligible=True):
    return {"product_key": key, "eligible": eligible,
            "sales_velocity_norm": sales, "freshness_norm": fresh}


def by_key(results):
    return {r["product_key"]: r for r in results}


def reasons_of(results, objective="growth"):
    return {r["product_key"]: r[f"{objective}_reason"] for r in results}


class PolicyValidationTests(unittest.TestCase):

    def test_agreed_example_policy_is_valid_and_returns_none(self):
        self.assertIsNone(validate_policy(EXAMPLE_POLICY))

    def test_policy_must_be_an_object(self):
        with self.assertRaises(ValueError):
            validate_policy(["growth"])

    def test_policy_version_must_be_a_nonblank_string(self):
        for bad in [None, "", "   ", 3]:
            with self.subTest(policy_version=bad):
                with self.assertRaises(ValueError):
                    validate_policy(make_policy(make_objective(), version=bad))
        with self.subTest(policy_version="missing"):
            policy = make_policy(make_objective())
            del policy["policy_version"]
            with self.assertRaises(ValueError):
                validate_policy(policy)

    def test_objective_name_must_match_identifier_pattern(self):
        for bad in ["", "Growth", "1growth", "growth-x", "growth score", "growth\n", "_growth", 5, None]:
            with self.subTest(name=bad):
                with self.assertRaises(ValueError):
                    validate_policy(make_policy(make_objective(name=bad)))
        for good in ["g", "growth_2", "a1_b2"]:
            with self.subTest(name=good):
                validate_policy(make_policy(make_objective(name=good)))

    def test_objective_names_must_be_unique(self):
        with self.assertRaises(ValueError):
            validate_policy(make_policy(make_objective("growth"), make_objective("growth")))

    def test_objectives_must_be_a_nonempty_list(self):
        for bad in [[], None, "growth"]:
            with self.subTest(objectives=bad):
                with self.assertRaises(ValueError):
                    validate_policy({"policy_version": "v1", "objectives": bad})

    def test_components_must_be_nonempty_with_unique_unreserved_fields(self):
        cases = {
            "empty": [],
            "duplicate field": [{"field": "a", "weight": 1}, {"field": "a", "weight": 1}],
            "reserved product_key": [{"field": "product_key", "weight": 1}],
            "reserved eligible": [{"field": "eligible", "weight": 1}],
            "blank field": [{"field": " ", "weight": 1}],
        }
        for label, components in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ValueError):
                    validate_policy(make_policy(make_objective(components=components)))

    def test_weights_must_be_finite_nonnegative_numbers(self):
        for bad in [-0.1, math.nan, math.inf, -math.inf, True, False, "0.5", None]:
            with self.subTest(weight=bad):
                components = [{"field": "a", "weight": 1.0}, {"field": "b", "weight": bad}]
                with self.assertRaises(ValueError):
                    validate_policy(make_policy(make_objective(components=components)))

    def test_weights_must_sum_above_zero(self):
        all_zero = [{"field": "a", "weight": 0}, {"field": "b", "weight": 0.0}]
        with self.assertRaises(ValueError):
            validate_policy(make_policy(make_objective(components=all_zero)))

    def test_single_zero_weight_is_allowed(self):
        components = [{"field": "a", "weight": 1.0}, {"field": "b", "weight": 0.0}]
        self.assertIsNone(validate_policy(make_policy(make_objective(components=components))))

    def test_weight_sum_must_stay_finite(self):
        components = [{"field": "a", "weight": 1e308}, {"field": "b", "weight": 1e308}]
        with self.assertRaises(ValueError):
            validate_policy(make_policy(make_objective(components=components)))

    def test_threshold_and_share_must_be_unit_interval_numbers(self):
        for key in ["threshold", "max_priority_share"]:
            for bad in [-0.01, 1.01, math.nan, math.inf, True, None, "0.5"]:
                with self.subTest(field=key, value=bad):
                    objective = make_objective()
                    objective[key] = bad
                    with self.assertRaises(ValueError):
                        validate_policy(make_policy(objective))
            for edge in [0, 1, 0.0, 1.0]:
                with self.subTest(field=key, value=edge):
                    objective = make_objective()
                    objective[key] = edge
                    validate_policy(make_policy(objective))


class ScoringTests(unittest.TestCase):

    def test_score_is_weighted_average_of_components(self):
        [result] = score_products([make_row("a", sales=0.5, fresh=1.0)], EXAMPLE_POLICY)
        self.assertAlmostEqual(result["growth_score"], 0.6 * 0.5 + 0.4 * 1.0)
        self.assertIsInstance(result["growth_score"], float)

    def test_zero_weight_component_does_not_affect_score(self):
        components = [{"field": "sales_velocity_norm", "weight": 1.0},
                      {"field": "freshness_norm", "weight": 0.0}]
        policy = make_policy(make_objective(components=components))
        [result] = score_products([make_row("a", sales=0.25, fresh=1.0)], policy)
        self.assertAlmostEqual(result["growth_score"], 0.25)

    def test_missing_component_gives_null_score_without_reweighting(self):
        absent = make_row("absent")
        del absent["freshness_norm"]
        results = by_key(score_products([absent, make_row("none", fresh=None)], EXAMPLE_POLICY))
        for key in ["absent", "none"]:
            with self.subTest(row=key):
                self.assertIsNone(results[key]["growth_score"])
                self.assertEqual(results[key]["growth_priority"], 0)
                self.assertEqual(results[key]["growth_reason"], "insufficient_features")

    def test_missing_zero_weight_component_still_nulls_score(self):
        components = [{"field": "sales_velocity_norm", "weight": 1.0},
                      {"field": "freshness_norm", "weight": 0.0}]
        incomplete = make_row("a")
        del incomplete["freshness_norm"]
        [result] = score_products([incomplete], make_policy(make_objective(components=components)))
        self.assertIsNone(result["growth_score"])

    def test_nonfinite_feature_is_rejected(self):
        for bad in [math.nan, math.inf, -math.inf]:
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    score_products([make_row("a", fresh=bad)], EXAMPLE_POLICY)

    def test_out_of_range_feature_is_rejected(self):
        for bad in [-0.01, 1.01, 2]:
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    score_products([make_row("a", sales=bad)], EXAMPLE_POLICY)

    def test_boolean_and_string_features_are_rejected(self):
        for bad in [True, False, "0.5"]:
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    score_products([make_row("a", sales=bad)], EXAMPLE_POLICY)

    def test_eligible_must_be_a_real_boolean(self):
        for bad in [1, 0, "true", None]:
            with self.subTest(eligible=bad):
                with self.assertRaises(ValueError):
                    score_products([make_row("a", eligible=bad)], EXAMPLE_POLICY)

    def test_empty_population_returns_empty_list(self):
        self.assertEqual(score_products([], EXAMPLE_POLICY), [])

    def test_all_ineligible_population_selects_nothing(self):
        rows = [make_row("a", 0.9, 0.9, eligible=False), make_row("b", 0.8, 0.8, eligible=False)]
        results = score_products(rows, EXAMPLE_POLICY)
        self.assertEqual([r["growth_priority"] for r in results], [0, 0])
        self.assertEqual(reasons_of(results), {"a": "ineligible", "b": "ineligible"})

    def test_ineligible_row_keeps_diagnostic_score(self):
        [result] = score_products([make_row("a", 0.9, 0.9, eligible=False)], EXAMPLE_POLICY)
        self.assertAlmostEqual(result["growth_score"], 0.9)
        self.assertEqual(result["growth_priority"], 0)
        self.assertEqual(result["growth_reason"], "ineligible")


class SelectionTests(unittest.TestCase):

    def test_threshold_boundary_is_inclusive(self):
        policy = make_policy(make_objective(threshold=0.75, share=1.0, components=HALF_HALF))
        rows = [make_row("at", 0.75, 0.75), make_row("just_below", 0.7, 0.75)]
        results = by_key(score_products(rows, policy))
        self.assertEqual(results["at"]["growth_score"], 0.75)
        self.assertEqual(results["at"]["growth_reason"], "selected")
        self.assertEqual(results["just_below"]["growth_reason"], "below_threshold")
        self.assertEqual(results["just_below"]["growth_priority"], 0)

    def test_capacity_is_floor_of_share_times_eligible_count(self):
        rows = [make_row(f"p{i}", sales=0.70 + 0.02 * i, fresh=0.9) for i in range(10)]
        results = by_key(score_products(rows, make_policy(make_objective(share=0.3))))
        selected = sorted(k for k, r in results.items() if r["growth_priority"] == 1)
        self.assertEqual(selected, ["p7", "p8", "p9"])
        self.assertEqual(results["p6"]["growth_reason"], "capacity_limit")

    def test_zero_share_selects_nothing(self):
        rows = [make_row("a", 0.9, 0.9), make_row("b", 0.8, 0.8)]
        results = score_products(rows, make_policy(make_objective(share=0)))
        self.assertEqual([r["growth_priority"] for r in results], [0, 0])
        self.assertEqual(reasons_of(results), {"a": "capacity_limit", "b": "capacity_limit"})

    def test_cap_is_not_forced_to_one(self):
        rows = [make_row(f"p{i}", 0.9, 0.9) for i in range(4)]  # floor(0.2 * 4) = 0
        results = score_products(rows, make_policy(make_objective(share=0.2)))
        self.assertEqual(sum(r["growth_priority"] for r in results), 0)
        self.assertEqual(set(reasons_of(results).values()), {"capacity_limit"})

    def test_share_uses_decimal_value_not_float_artifact(self):
        # 0.57 * 100 is 56.99999999999999 in binary floats; the cap must still be 57.
        rows = [make_row(f"p{i:03d}", sales=0.70 + 0.002 * i, fresh=0.9) for i in range(100)]
        results = score_products(rows, make_policy(make_objective(share=0.57)))
        self.assertEqual(sum(r["growth_priority"] for r in results), 57)

    def test_eligible_denominator_counts_rows_without_scores(self):
        rows = [make_row("a", 0.9, 0.9), make_row("b", 0.8, 0.8),
                make_row("c", fresh=None), make_row("d", fresh=None)]
        results = by_key(score_products(rows, make_policy(make_objective(share=0.5))))
        # Four eligible rows give cap 2. Excluding the two unscored rows would give cap 1.
        self.assertEqual(results["a"]["growth_reason"], "selected")
        self.assertEqual(results["b"]["growth_reason"], "selected")
        self.assertEqual(results["c"]["growth_reason"], "insufficient_features")
        self.assertEqual(results["d"]["growth_reason"], "insufficient_features")

    def test_equal_scores_are_broken_by_product_key_ascending(self):
        rows = [make_row("c", 0.8, 0.8), make_row("a", 0.8, 0.8), make_row("b", 0.8, 0.8)]
        results = score_products(rows, make_policy(make_objective(share=0.7)))  # floor(2.1) = 2
        self.assertEqual([r["product_key"] for r in results], ["c", "a", "b"])  # input order kept
        self.assertEqual(reasons_of(results), {"c": "capacity_limit", "a": "selected", "b": "selected"})

    def test_higher_score_wins_over_smaller_key(self):
        rows = [make_row("a", 0.7, 0.7), make_row("z", 0.9, 0.9)]
        results = by_key(score_products(rows, make_policy(make_objective(share=0.5))))  # cap 1
        self.assertEqual(results["z"]["growth_reason"], "selected")
        self.assertEqual(results["a"]["growth_reason"], "capacity_limit")

    def test_duplicate_product_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            score_products([make_row("a"), make_row("a")], EXAMPLE_POLICY)

    def test_blank_or_nonstring_product_keys_are_rejected(self):
        for bad in ["", "   ", None, 7]:
            with self.subTest(product_key=bad):
                row = make_row("x")
                row["product_key"] = bad
                with self.assertRaises(ValueError):
                    score_products([row], EXAMPLE_POLICY)
        with self.subTest(product_key="missing"):
            row = make_row("x")
            del row["product_key"]
            with self.assertRaises(ValueError):
                score_products([row], EXAMPLE_POLICY)

    def test_multiple_objectives_have_independent_flags(self):
        growth = make_objective(share=0.4)  # cap floor(0.4 * 3) = 1
        freshness = make_objective(name="freshness_led", threshold=0.6, share=0.4,
                                   components=[{"field": "freshness_norm", "weight": 1.0}])
        rows = [make_row("hot", 0.9, 0.9), make_row("fresh_only", 0.1, 0.9),
                make_row("sales_only", 0.9, 0.1)]
        results = by_key(score_products(rows, make_policy(growth, freshness)))

        self.assertEqual(results["hot"]["growth_priority"], 1)
        self.assertEqual(results["hot"]["growth_reason"], "selected")
        self.assertEqual(results["hot"]["freshness_led_priority"], 0)
        self.assertEqual(results["hot"]["freshness_led_reason"], "capacity_limit")

        self.assertEqual(results["fresh_only"]["growth_priority"], 0)
        self.assertEqual(results["fresh_only"]["growth_reason"], "below_threshold")
        self.assertEqual(results["fresh_only"]["freshness_led_priority"], 1)
        self.assertEqual(results["fresh_only"]["freshness_led_reason"], "selected")

        self.assertEqual(results["sales_only"]["growth_reason"], "below_threshold")
        self.assertEqual(results["sales_only"]["freshness_led_reason"], "below_threshold")

    def test_default_return_shape_and_values(self):
        [result] = score_products([make_row("a")], EXAMPLE_POLICY)
        self.assertEqual(list(result), ["product_key", "growth_score", "growth_priority",
                                        "growth_reason", "policy_version"])
        self.assertEqual(result["product_key"], "a")
        self.assertAlmostEqual(result["growth_score"], 0.5)
        self.assertIs(type(result["growth_priority"]), int)
        self.assertEqual(result["growth_priority"], 0)
        self.assertEqual(result["growth_reason"], "below_threshold")
        self.assertIn(result["growth_reason"], REASONS)
        self.assertEqual(result["policy_version"], "example-v1")
        json.dumps(result, allow_nan=False)  # output is strict JSON

    def test_output_follows_input_order_and_is_stable_under_reorder(self):
        rows = [make_row(f"p{i:02d}", sales=(i * 37 % 11) / 10, fresh=(i * 13 % 7) / 6)
                for i in range(12)]
        rows[3]["eligible"] = False
        rows[5]["freshness_norm"] = None
        first = score_products(rows, EXAMPLE_POLICY)
        shuffled = rows[:]
        random.Random(7).shuffle(shuffled)
        second = score_products(shuffled, EXAMPLE_POLICY)
        self.assertEqual([r["product_key"] for r in second], [r["product_key"] for r in shuffled])
        self.assertEqual(by_key(first), by_key(second))
        self.assertEqual(score_products(rows, EXAMPLE_POLICY), first)


class CommandLineTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_cli(self, rows_text, policy=EXAMPLE_POLICY, output="out.json"):
        rows_path = self.dir / "rows.json"
        policy_path = self.dir / "policy.json"
        rows_path.write_text(rows_text, encoding="utf-8")
        policy_path.write_text(json.dumps(policy), encoding="utf-8")
        out_path = self.dir / output
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = score_reference.main(["--input", str(rows_path), "--policy", str(policy_path),
                                         "--output", str(out_path)])
        return code, out_path, err.getvalue()

    def test_writes_new_output_file(self):
        policy = make_policy(make_objective(share=0.5))  # cap floor(0.5 * 2) = 1
        rows = [make_row("a", 0.9, 0.9), make_row("b", 0.1, 0.1)]
        code, out_path, err = self.run_cli(json.dumps(rows), policy=policy)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        results = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual([r["product_key"] for r in results], ["a", "b"])
        self.assertEqual(results[0]["growth_reason"], "selected")
        self.assertEqual(results[1]["growth_reason"], "below_threshold")

    def test_never_overwrites_existing_output(self):
        existing = self.dir / "out.json"
        existing.write_text("keep me", encoding="utf-8")
        code, _, err = self.run_cli(json.dumps([make_row("a")]), output="out.json")
        self.assertEqual(code, 1)
        self.assertIn("refusing to overwrite", err)
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep me")

    def test_invalid_rows_exit_nonzero_and_write_nothing(self):
        rows_text = ('[{"product_key": "a", "eligible": true, '
                     '"sales_velocity_norm": 2, "freshness_norm": 0.5}]')
        code, out_path, err = self.run_cli(rows_text)
        self.assertEqual(code, 1)
        self.assertIn("error", err)
        self.assertFalse(out_path.exists())

    def test_invalid_policy_exits_nonzero_and_writes_nothing(self):
        code, out_path, err = self.run_cli(json.dumps([make_row("a")]),
                                           policy=make_policy(make_objective(share=2)))
        self.assertEqual(code, 1)
        self.assertIn("error", err)
        self.assertFalse(out_path.exists())

    def test_nonstandard_json_constants_are_rejected(self):
        for token in ["NaN", "Infinity", "-Infinity"]:
            with self.subTest(token=token):
                rows_text = ('[{"product_key": "a", "eligible": true, '
                             '"sales_velocity_norm": %s, "freshness_norm": 0.5}]' % token)
                code, out_path, _ = self.run_cli(rows_text, output=f"out_{token}.json")
                self.assertEqual(code, 1)
                self.assertFalse(out_path.exists())

    def test_help_states_prenormalized_inputs_and_no_treasure_data_writes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as caught:
            score_reference.main(["--help"])
        self.assertEqual(caught.exception.code, 0)
        text = " ".join(out.getvalue().split())
        self.assertIn("pre-normalized", text)
        self.assertIn("no Treasure Data writes", text)


if __name__ == "__main__":
    unittest.main()
