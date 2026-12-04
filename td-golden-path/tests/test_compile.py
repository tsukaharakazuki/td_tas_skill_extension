"""Compile tests on SYNTHETIC fixtures. They check generation and syntax only, never TD behaviour."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import compile_project as cp  # noqa: E402
import project_config as pc  # noqa: E402

FIXTURES = ROOT / "tests/fixtures"
HAS_SQLGLOT = importlib.util.find_spec("sqlglot") is not None
HAS_YAML = importlib.util.find_spec("yaml") is not None
HIVE_FILES = {
    "web_events.sql", "lines_purchase.sql", "orders_purchase.sql", "items_purchase.sql",
    "orders_web.sql", "items_web.sql", "session_events.sql", "order_history.sql",
    "order_links.sql", "order_paths.sql", "order_views.sql", "insert_web.sql",
    "insert_orders.sql", "insert_items.sql",
}


def _compile(name: str) -> Path:
    config = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    out = Path(tempfile.mkdtemp(prefix="gp-compile-"))
    cp.compile_project(config, out)
    return out


class CompileFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.purchase = _compile("synthetic_purchase_join.json")
        cls.web_only = _compile("synthetic_web_only.json")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.purchase, ignore_errors=True)
        shutil.rmtree(cls.web_only, ignore_errors=True)

    def test_fixtures_are_valid(self):
        for name in ("synthetic_purchase_join.json", "synthetic_web_only.json"):
            config = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
            self.assertEqual(pc.validate(config), [], name)

    def test_studio_test_instructions_and_report_templates_are_bundled(self):
        for out in (self.purchase, self.web_only):
            for name in ("STUDIO_TEST_REQUEST.md", "TEST_REPORT.template.md", "TEST_SUMMARY.example.json"):
                actual = (out / "docs" / name).read_text(encoding="utf-8")
                expected = (ROOT / "templates/project/docs" / name).read_text(encoding="utf-8")
                self.assertEqual(actual, expected)
            self.assertEqual(
                (out / "docs/STUDIO_TEST_GUIDE.md").read_text(encoding="utf-8"),
                (ROOT / "references/studio-testing.md").read_text(encoding="utf-8"),
            )

    def test_test_report_starts_unrun_and_unshared(self):
        for out in (self.purchase, self.web_only):
            summary = json.loads((out / "docs/TEST_SUMMARY.example.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["is_template"])
            self.assertEqual(summary["result"]["status"], "not_run")
            self.assertFalse(summary["result"]["e2e_verified"])
            self.assertEqual(summary["privacy_review"]["status"], "pending")
            self.assertFalse(summary["privacy_review"]["ready_to_share"])
            self.assertFalse(summary["privacy_review"]["external_sharing_approved"])
            self.assertFalse(summary["privacy_review"]["external_upload_performed"])
            self.assertEqual([check["id"] for check in summary["checks"]],
                             [f"E{i:02d}" for i in range(1, 13)])
            self.assertTrue(all(check["status"] == "not_run" for check in summary["checks"]))
            self.assertEqual(summary["issues"], [])
            self.assertFalse((out / "reports/acceptance").exists())

    def test_compiler_does_not_overwrite_customer_acceptance_results(self):
        with tempfile.TemporaryDirectory(prefix="gp-acceptance-") as tmp:
            out = Path(tmp)
            previous = out / "reports/acceptance/test_1/handoff/report.md"
            previous.parent.mkdir(parents=True)
            previous.write_text("Customer report: preserve me", encoding="utf-8")
            config = json.loads((FIXTURES / "synthetic_purchase_join.json").read_text(encoding="utf-8"))
            cp.compile_project(config, out)
            self.assertEqual(previous.read_text(encoding="utf-8"), "Customer report: preserve me")

    def test_no_unresolved_placeholders(self):
        for out in (self.purchase, self.web_only):
            for sql in out.rglob("*.sql"):
                text = sql.read_text(encoding="utf-8")
                self.assertNotIn("{{", text, sql.name)
                self.assertNotIn("}}", text, sql.name)

    def test_tdx_json_is_project_pointer_only(self):
        for out in (self.purchase, self.web_only):
            data = json.loads((out / "tdx.json").read_text(encoding="utf-8"))
            self.assertEqual(data, {"workflow_project": "golden_path"})

    def test_no_profile_switch_or_cli_override_in_dig(self):
        for out in (self.purchase, self.web_only):
            dig = (out / "golden_path.dig").read_text(encoding="utf-8")
            self.assertNotIn("--profile", dig)
            self.assertNotIn("-p ", dig)
            self.assertNotIn("site:", dig)

    def test_schedule_and_publish_defaults_are_off(self):
        for out in (self.purchase, self.web_only):
            dig = (out / "golden_path.dig").read_text(encoding="utf-8")
            self.assertNotIn("schedule:", dig)
            params = json.loads((out / "config/params.yml").read_text(encoding="utf-8"))
            self.assertFalse(params["publish"])

    def test_every_hard_gate_precedes_its_writes(self):
        dig = (self.purchase / "golden_path.dig").read_text(encoding="utf-8")
        self.assertLess(dig.index("+gate_stage:"), dig.index("+replace_web:"))
        self.assertLess(dig.index("+gate_normalized:"), dig.index("+sessions:"))
        self.assertLess(dig.index("+gate_release:"), dig.index("+release_paths_delete:"))
        self.assertLess(dig.index("+release_qa:"), dig.index("+publish:"))

    def test_web_only_has_no_purchase_lines_stage(self):
        dig = (self.web_only / "golden_path.dig").read_text(encoding="utf-8")
        self.assertNotIn("+stage_lines:", dig)
        self.assertIn("+stage_orders:", dig)

    def test_web_only_orders_use_cv_order_ids_only(self):
        orders = (self.web_only / "queries/orders_web.sql").read_text(encoding="utf-8")
        self.assertIn("GROUP BY w.web_order_key", orders)
        self.assertIn("'unknown' AS purchase_completeness", orders)

    def test_stage_tables_are_run_scoped(self):
        dig = (self.purchase / "golden_path.dig").read_text(encoding="utf-8")
        for match in re.finditer(r"create_table: (\S+)", dig):
            self.assertIn("${session_id}", match.group(1))

    def test_hive_marts_carry_digdag_marker(self):
        for name in ("session_events.sql", "order_history.sql", "order_links.sql", "order_paths.sql", "order_views.sql"):
            text = (self.purchase / "queries" / name).read_text(encoding="utf-8")
            self.assertEqual(text.count("-- DIGDAG_INSERT_LINE"), 1, name)

    def test_publish_is_written_by_insert_into_gp_runs(self):
        dig = (self.purchase / "golden_path.dig").read_text(encoding="utf-8")
        block = dig[dig.index("+publish:"):]
        self.assertIn("insert_into: gp_runs", block)
        self.assertIn("database: synthetic_mart", block)

    def test_publish_sql_has_no_dml_of_its_own(self):
        text = (self.purchase / "queries/publish.sql").read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
        self.assertIsNone(re.search(r"\bINSERT\b|\bDELETE\b|\bUPDATE\b", code, re.IGNORECASE))

    CANONICAL_ORDER_COLUMNS = [
        "time", "purchase_time", "order_key", "source_namespace", "customer_key", "order_key_quality",
        "purchase_source", "order_amount", "currency", "order_status", "purchase_completeness",
        "history_complete_before_order", "source_updated_at", "source_partition_time",
        "browser_key", "purchase_event_key", "purchase_event_order",
    ]

    @unittest.skipUnless(HAS_SQLGLOT, "sqlglot is only installed in the local .venv")
    def test_order_adapters_emit_the_exact_canonical_order_columns(self):
        import sqlglot

        for fixture, template in (("synthetic_purchase_join.json", "orders_purchase.sql"),
                                  ("synthetic_web_only.json", "orders_web.sql")):
            config = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
            values = cp.build_values(config)
            values["STAGE"] = "m.s_"
            body = cp.render_template("normalize/" + template, values)
            select = sqlglot.parse_one(body, read="hive")
            names = [expression.alias_or_name for expression in select.selects]
            with self.subTest(file=template):
                self.assertEqual(names, self.CANONICAL_ORDER_COLUMNS)

    def test_missing_rebuild_window_is_rejected(self):
        config = json.loads((FIXTURES / "synthetic_purchase_join.json").read_text(encoding="utf-8"))
        config["run"]["rebuild_start"] = None
        with self.assertRaises(ValueError):
            cp.compile_project(config, Path(tempfile.mkdtemp(prefix="gp-bad-")))

    @unittest.skipUnless(HAS_YAML, "PyYAML is only installed in the local .venv")
    def test_dig_parses_as_yaml(self):
        import yaml

        for out in (self.purchase, self.web_only):
            text = (out / "golden_path.dig").read_text(encoding="utf-8")
            text = text.replace("!include : config/params.yml", "include_config: config/params.yml")
            parsed = yaml.safe_load(text)
            self.assertIn("_export", parsed)

    @unittest.skipUnless(HAS_SQLGLOT, "sqlglot is only installed in the local .venv")
    def test_generated_sql_parses_for_its_engine(self):
        import sqlglot

        for out in (self.purchase, self.web_only):
            for sql in out.rglob("*.sql"):
                body = sql.read_text(encoding="utf-8")
                body = body.replace("${session_id}", "1").replace("${replace_start}", "2026-10-01")
                body = body.replace("${replace_end}", "2026-12-01")
                body = re.sub(r"\$\{[^}]*\}", "0", body)
                body = re.sub(r"--\s*DIGDAG_INSERT_LINE", "", body)
                dialect = "hive" if sql.name in HIVE_FILES else "presto"
                with self.subTest(file=sql.name):
                    sqlglot.transpile(body, read=dialect, write=dialect)


if __name__ == "__main__":
    unittest.main()
