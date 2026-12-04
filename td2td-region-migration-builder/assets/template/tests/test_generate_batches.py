# Standard-library tests; no TD account access.
import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("generate_batches", ROOT / "scripts/generate_batches.py")
generator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generator)


def plan_for(count=2):
    plan = json.loads((ROOT / "config/plan.example.json").read_text(encoding="utf-8"))
    plan["targets"] = [
        {"source_database": f"source_{i // 3:04d}", "source_table": f"table_{i:05d}",
         "destination_database": f"target_{i // 3:04d}", "destination_table": f"table_{i:05d}",
         "last_import_at_jst": None}
        for i in range(count)
    ]
    return plan


class GeneratorTests(unittest.TestCase):
    def test_large_inventory_independent_batches(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "generated"
            summary = generator.generate(plan_for(1501), out)
            self.assertEqual(summary["batch_count"], 61)
            self.assertEqual(sum(b["tables"] for b in summary["batches"]), 1501)
            self.assertTrue(summary["independent_sessions_required"])
            keys = []
            for batch in summary["batches"]:
                self.assertLessEqual(batch["task_estimate_upper"], 900)
                self.assertLessEqual(batch["tables"], 25)
                data = json.loads((out / batch["config"]).read_text())
                keys.extend(t["transfer_key"] for t in data["targets"])
                text = (out / (batch["workflow"].split(".")[-1] + ".dig")).read_text()
                self.assertNotIn("schedule:", text)
                self.assertEqual(text.count("call>:"), 1)  # Only the per-table subworkflow, no all-batch master.
                self.assertNotIn("migration_batch_002.dig", text)
            self.assertEqual(len(set(keys)), 1501)
            context = json.loads((out / "tdx.json").read_text())
            self.assertEqual(set(context), {"workflow_project"})
            self.assertNotIn("profile", json.loads((out / "manifest.yml").read_text()))
            self.assertFalse(json.loads((out / "config/common.yml").read_text())["transfer_enabled"])

    def test_boundary_budget(self):
        self.assertEqual(generator.MAX_BATCH_SIZE, 33)
        with tempfile.TemporaryDirectory() as temp:
            summary = generator.generate(plan_for(34), Path(temp) / "good", batch_size=33)
            self.assertEqual([b["tables"] for b in summary["batches"]], [33, 1])
            self.assertEqual(summary["batches"][0]["task_estimate_upper"], 892)
            for n in (0, -1, 34, 1000, True):
                with self.assertRaises(ValueError):
                    generator.generate(plan_for(), Path(temp) / f"bad{n}", batch_size=n)

    def test_existing_project_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "existing"
            out.mkdir()
            sentinel = out / "important.txt"
            sentinel.write_text("keep")
            with self.assertRaises(FileExistsError):
                generator.generate(plan_for(), out)
            self.assertEqual(sentinel.read_text(), "keep")

    def test_duplicate_source_or_destination_rejected(self):
        plan = plan_for()
        plan["targets"][1] = dict(plan["targets"][0])
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)
        plan = plan_for()
        for f in ("destination_database", "destination_table"):
            plan["targets"][1][f] = plan["targets"][0][f]
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_sql_identifiers_and_tokens_guarded(self):
        for field in ("source_database", "source_table", "destination_database", "destination_table"):
            plan = plan_for()
            plan["targets"][0][field] = "safe`; DROP TABLE x;--"
            with self.assertRaises(ValueError):
                generator.validate_plan(plan)
        plan = plan_for()
        plan["migration"]["migration_id"] = "quote'"
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_strict_boolean_and_region_guard(self):
        for field in ("transfer_enabled", "source_frozen_confirmed", "destination_empty_confirmed", "connector_destination_confirmed"):
            plan = plan_for()
            plan["migration"][field] = "false"
            with self.assertRaises(ValueError):
                generator.validate_plan(plan)
        plan = plan_for()
        plan["migration"]["source_region"] = "jp01"
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_enabled_plan_needs_prerequisites_and_real_ids(self):
        plan = plan_for()
        plan["migration"]["transfer_enabled"] = True
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)
        for key in ("source_frozen_confirmed", "destination_empty_confirmed", "connector_destination_confirmed"):
            plan["migration"][key] = True
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)
        plan["migration"].update(source_account_id="1234", destination_account_id="5678", result_connection="approved_td2td")
        common, targets = generator.validate_plan(plan)
        self.assertTrue(common["transfer_enabled"])
        self.assertEqual(len(targets), 2)

    def test_control_log_not_in_transfer_scope(self):
        plan = plan_for()
        plan["targets"][0].update(source_database=plan["migration"]["log_database"], source_table="td2td_result_log")
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_stable_transfer_keys_across_reordering(self):
        plan = plan_for()
        _, a = generator.validate_plan(plan)
        plan["targets"].reverse()
        _, b = generator.validate_plan(plan)
        self.assertEqual({t["transfer_key"] for t in a}, {t["transfer_key"] for t in b})
        plan["migration"]["migration_id"] = "new_migration"
        _, c = generator.validate_plan(plan)
        self.assertTrue({t["transfer_key"] for t in a}.isdisjoint({t["transfer_key"] for t in c}))

    def test_empty_targets_rejected_before_creating_output(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "not_created"
            with self.assertRaises(ValueError):
                generator.generate(plan_for(0), out)
            self.assertFalse(out.exists())

    def test_metadata_not_interpolated_into_sql(self):
        plan = plan_for()
        plan["targets"][0]["last_import_at_jst"] = "2026-01-01'; DROP TABLE x --"
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)
        plan["targets"][0]["last_import_at_jst"] = "${secret:td.apikey}"
        with self.assertRaises(ValueError):
            generator.validate_plan(plan)
        plan["targets"][0]["last_import_at_jst"] = "2026-12-01T00:00:00+09:00"
        _, targets = generator.validate_plan(plan)
        self.assertIn("last_import_at_jst", targets[0])
        for path in (ROOT / "queries").glob("*.sql"):
            self.assertNotIn("last_import_at_jst", path.read_text())

    def test_log_projection_matches(self):
        projections = []
        for name in ("initialize_log.sql", "write_started.sql", "write_success.sql"):
            text = (ROOT / "queries" / name).read_text()
            projections.append(re.findall(r" AS ([a-z_]+),?$", text, re.MULTILINE))
        self.assertEqual(projections[0], projections[1])
        self.assertEqual(projections[1], projections[2])
        self.assertEqual(len(projections[0]), 22)
        self.assertIn("export_record_count", projections[0])
        sql = (ROOT / "queries/write_success.sql").read_text()
        self.assertIn("HAVING COUNT(*) = 1", sql)
        self.assertIn("EXPORT_COUNT_MISMATCH", sql)
        self.assertIn("${td.last_job.num_records}", sql)
        self.assertEqual((ROOT / "tasks/migrate_table.dig").read_text(), generator.TABLE_TASKS)

    def test_hive_append_and_no_group_retries(self):
        text = generator.TABLE_TASKS
        self.assertEqual(text.count("engine: hive"), 5)
        self.assertIn("mode: append", text)
        self.assertNotIn("_retry", text.replace("job_retry", ""))
        self.assertNotIn("_parallel", text)
        self.assertIn("started_count > 0", text)
        send = text.index("+send_data:")
        success = text.index("+write_success:")
        self.assertNotIn("td>:", text[send:success].split("td>:", 1)[1])
        sql = (ROOT / "queries/send_data.sql").read_text()
        self.assertNotIn("WHERE", sql)
        self.assertIn("SELECT *", sql)
        state = (ROOT / "queries/read_state.sql").read_text()
        self.assertIn("EXPORT_CONFIRMED", state)
        init = (ROOT / "queries/initialize_log.sql").read_text()
        self.assertNotIn("OVERWRITE", init)

    @unittest.skipUnless(shutil.which("ruby"), "Ruby Psych is optional")
    def test_generated_dig_yaml_syntax(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "generated"
            generator.generate(plan_for(51), out)
            result = subprocess.run(["ruby", str(ROOT / "scripts/check_yaml.rb"), str(out)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
