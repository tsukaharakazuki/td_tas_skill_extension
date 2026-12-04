"""Unit tests for scripts/build_inventory.py. Standard library unittest only.

Run from the workflow directory:
    python3 -I -B -m unittest discover -s tests -v
"""

import ast
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SCRIPT = TESTS_DIR.parent / "scripts" / "build_inventory.py"
sys.path.insert(0, str(SCRIPT.parent))

import build_inventory as bi  # noqa: E402

OMIT = object()
EXPECTED_HEADER = [
    "source_database",
    "source_table",
    "record_count_metadata",
    "size_bytes_metadata",
    "last_import_at_raw",
    "last_import_at_jst",
    "last_import_status",
    "last_import_semantics",
    "ingestion_at_jst",
]
BASE_MAP = {
    "database": "database",
    "table": "table",
    "record_count": "rows",
    "size_bytes": "bytes",
    "last_import_at": "last_import",
    "last_import_format": "unix_seconds",
}
EPOCH_2026_01_01 = 1767225600  # 2026-01-01T00:00:00Z == 2026-01-01T09:00:00+09:00 in JST


def field_map(**overrides):
    fm = dict(BASE_MAP)
    for key, value in overrides.items():
        if value is OMIT:
            fm.pop(key, None)
        else:
            fm[key] = value
    return fm


def rec(db="app", tbl="orders", **fields):
    """A metadata record. Keyword arguments name record keys, so table=OMIT drops the 'table' key."""
    record = {"database": db, "table": tbl, "rows": 10, "bytes": 2048, "last_import": EPOCH_2026_01_01}
    for key, value in fields.items():
        if value is OMIT:
            record.pop(key, None)
        else:
            record[key] = value
    return record


def build(document, fm_dict=None, include_system=False):
    fm = bi.parse_field_map(fm_dict if fm_dict is not None else field_map())
    return bi.build_inventory(document, fm, include_system=include_system)


def classify(value, fmt="unix_seconds", tz=None, found=True):
    return bi.classify_last_import(found=found, value=value, fmt=fmt, input_timezone=tz)


def irow(db, tbl, count=None, size=None, raw=None, jst=None, status="unknown", sem="unknown"):
    """An InventoryRow built directly, for base rows whose counts are null."""
    return bi.InventoryRow(
        source_database=db,
        source_table=tbl,
        record_count_metadata=count,
        size_bytes_metadata=size,
        last_import_at_raw=raw,
        last_import_at_jst=jst,
        last_import_status=status,
        last_import_semantics=sem,
        ingestion_at_jst=bi.derive_ingestion(sem, status, jst),
    )


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.reader(fh))


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = bi.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write_json(self, name, obj):
        path = self.tmp / name
        path.write_text(json.dumps(obj), encoding="utf-8")
        return path

    def out_dir(self, name="out"):
        return self.tmp / name


class ShapeTests(unittest.TestCase):
    def test_array_data_rows_and_results_wrappers_are_equivalent(self):
        records = [rec("app", "orders"), rec("app", "users")]
        expected = build(records).rows
        self.assertEqual(build({"data": records}).rows, expected)
        self.assertEqual(build({"rows": records}).rows, expected)
        self.assertEqual(build({"results": records}).rows, expected)

    def test_wrapper_with_extra_metadata_keys_is_accepted(self):
        doc = {"columns": ["x"], "results": [rec()]}
        self.assertEqual(len(build(doc).rows), 1)

    def test_two_wrappers_are_rejected(self):
        with self.assertRaisesRegex(bi.InventoryError, "more than one"):
            build({"data": [rec()], "results": [rec("app", "other")]})

    def test_object_without_known_wrapper_is_rejected(self):
        with self.assertRaisesRegex(bi.InventoryError, "must be a JSON array|one of"):
            build({"items": [rec()]})

    def test_wrapper_value_must_be_list(self):
        with self.assertRaisesRegex(bi.InventoryError, "must be a JSON array"):
            build({"data": {"database": "app"}})

    def test_scalar_document_is_rejected(self):
        with self.assertRaises(bi.InventoryError):
            build(5)

    def test_non_object_record_is_rejected(self):
        with self.assertRaisesRegex(bi.InventoryError, "record #2 is not a JSON object"):
            build([rec(), "not-an-object"])

    def test_empty_records_rejected_for_build(self):
        with self.assertRaisesRegex(bi.InventoryError, "no table records"):
            build([])


class FieldMapTests(unittest.TestCase):
    def assertMapError(self, fm, pattern):
        with self.assertRaisesRegex(bi.InventoryError, pattern):
            bi.parse_field_map(fm)

    def test_unknown_key_is_rejected_so_updated_at_cannot_sneak_in(self):
        self.assertMapError(field_map(updated_at="updated_at"), "unknown key")

    def test_missing_database_is_rejected(self):
        self.assertMapError(field_map(database=OMIT), "missing key")

    def test_nullable_keys_must_be_present(self):
        self.assertMapError(field_map(size_bytes=OMIT), "size_bytes")
        self.assertMapError(field_map(record_count=OMIT), "record_count")
        self.assertMapError(field_map(last_import_at=OMIT, last_import_format=OMIT), "last_import_at")

    def test_null_means_not_mapped(self):
        fm = bi.parse_field_map(field_map(record_count=None, size_bytes=None, last_import_at=None, last_import_format=None))
        self.assertIsNone(fm.record_count)
        self.assertIsNone(fm.size_bytes)
        self.assertIsNone(fm.last_import_at)
        self.assertEqual(fm.last_import_semantics, "unknown")

    def test_last_import_requires_format(self):
        self.assertMapError(field_map(last_import_format=OMIT), "last_import_format is required")
        self.assertMapError(field_map(last_import_format=None), "last_import_format is required")

    def test_unknown_format_is_rejected(self):
        for bad in ("unix_micro", "ISO8601", "", 7):
            with self.subTest(fmt=bad):
                self.assertMapError(field_map(last_import_format=bad), "must be one of")

    def test_format_without_last_import_is_rejected(self):
        self.assertMapError(field_map(last_import_at=None), "last_import_format but last_import_at is not mapped")

    def test_bad_paths_are_rejected(self):
        for bad in ("", "a..b", ".a", "a.", 5, ["x"]):
            with self.subTest(path=bad):
                self.assertMapError(field_map(database=bad), "dotted path")

    def test_dotted_path_for_optional_field_is_allowed(self):
        fm = bi.parse_field_map(field_map(record_count="stats.rows"))
        self.assertEqual(fm.record_count, "stats.rows")

    def test_input_timezone_only_with_iso8601(self):
        self.assertMapError(field_map(input_timezone="Asia/Tokyo"), "applies only to last_import_format iso8601")
        fm = bi.parse_field_map(field_map(last_import_format="iso8601", input_timezone="Asia/Tokyo"))
        self.assertEqual(fm.input_timezone, "Asia/Tokyo")

    def test_input_timezone_must_be_known(self):
        for bad in ("Mars/Olympus", "../etc", "", "   ", 3):
            with self.subTest(zone=bad):
                self.assertMapError(field_map(last_import_format="iso8601", input_timezone=bad), "time zone")

    def test_input_timezone_requires_mapped_last_import(self):
        self.assertMapError(
            field_map(last_import_at=None, last_import_format=None, input_timezone="Asia/Tokyo"),
            "input_timezone but last_import_at is not mapped",
        )

    def test_semantics_values_are_validated(self):
        for value in ("ui_max_time", "ingestion_timestamp", "unknown"):
            self.assertEqual(bi.parse_field_map(field_map(last_import_semantics=value)).last_import_semantics, value)
        self.assertMapError(field_map(last_import_semantics="ingestion"), "last_import_semantics must be one of")
        self.assertMapError(field_map(last_import_semantics=["ui_max_time"]), "last_import_semantics must be one of")

    def test_semantics_defaults_to_unknown_and_null_means_default(self):
        self.assertEqual(bi.parse_field_map(field_map()).last_import_semantics, "unknown")
        self.assertEqual(bi.parse_field_map(field_map(last_import_semantics=None)).last_import_semantics, "unknown")

    def test_semantics_requires_mapped_last_import(self):
        self.assertMapError(
            field_map(last_import_at=None, last_import_format=None, last_import_semantics="ui_max_time"),
            "requires last_import_at to be mapped",
        )

    def test_field_map_must_be_object(self):
        self.assertMapError(["database"], "must be a JSON object")


class MappingTests(TempDirTestCase):
    def test_dotted_paths_resolve_nested_values(self):
        doc = [{"meta": {"db": "app", "tbl": "orders"}, "stats": {"rows": 7, "size": 9}, "ts": EPOCH_2026_01_01}]
        fm = field_map(database="meta.db", table="meta.tbl", record_count="stats.rows", size_bytes="stats.size", last_import_at="ts")
        result = build(doc, fm)
        self.assertEqual(result.rows[0].source_database, "app")
        self.assertEqual(result.rows[0].source_table, "orders")
        self.assertEqual(result.rows[0].record_count_metadata, 7)
        self.assertEqual(result.rows[0].size_bytes_metadata, 9)

    def test_unmapped_counts_and_last_import_are_empty_not_errors(self):
        doc = [rec(rows=OMIT, bytes=OMIT, last_import=OMIT)]
        fm = field_map(record_count=None, size_bytes=None, last_import_at=None, last_import_format=None)
        row = build(doc, fm).rows[0]
        self.assertIsNone(row.record_count_metadata)
        self.assertIsNone(row.size_bytes_metadata)
        self.assertEqual(row.last_import_status, "unknown")
        self.assertIsNone(row.last_import_at_raw)
        self.assertIsNone(row.last_import_at_jst)

    def test_missing_mapped_count_is_an_error(self):
        with self.assertRaisesRegex(bi.InventoryError, "record #2: mapped record_count path 'rows' is missing"):
            build([rec("app", "a"), rec("app", "b", rows=OMIT)])

    def test_missing_mapped_size_is_an_error(self):
        with self.assertRaisesRegex(bi.InventoryError, "mapped size_bytes path"):
            build([rec(bytes=OMIT)])

    def test_null_mapped_count_is_unknown_not_an_error(self):
        row = build([rec(rows=None, bytes=None)]).rows[0]
        self.assertIsNone(row.record_count_metadata)
        self.assertIsNone(row.size_bytes_metadata)

    def test_null_mapped_count_is_blank_in_csv_and_null_in_json(self):
        out = self.tmp / "null-counts"
        bi.write_outputs(build([rec(rows=None, bytes=None)]).rows, out)
        self.assertEqual(read_csv(out / "inventory.csv")[1][2:4], ["", ""])
        self.assertIsNone(json.loads((out / "inventory.json").read_text(encoding="utf-8"))[0]["record_count_metadata"])

    def test_invalid_counts_are_rejected(self):
        bad_values = [-1, "-1", "1,000", "12.5", 12.5, 1e9, True, False, "abc", "", "   ", [], {}, "1 000", "１２"]
        for bad in bad_values:
            with self.subTest(value=bad):
                with self.assertRaisesRegex(bi.InventoryError, "non-negative integer"):
                    build([rec(rows=bad)])
                with self.assertRaisesRegex(bi.InventoryError, "non-negative integer"):
                    build([rec(bytes=bad)])

    def test_digit_string_and_padded_counts_are_accepted(self):
        for value, expected in (("1200", 1200), (" 42 ", 42), (0, 0), ("0", 0)):
            with self.subTest(value=value):
                self.assertEqual(build([rec(rows=value)]).rows[0].record_count_metadata, expected)

    def test_counts_are_not_inferred_from_other_fields(self):
        with self.assertRaises(bi.InventoryError):
            build([rec(rows=OMIT, num_rows=5)])

    def test_updated_at_is_never_used_for_last_import(self):
        doc = [rec(last_import=None, updated_at="2026-12-01T00:00:00Z")]
        row = build(doc).rows[0]
        self.assertEqual(row.last_import_status, "unknown")
        self.assertIsNone(row.last_import_at_jst)
        self.assertIsNone(row.last_import_at_raw)

    def test_last_log_timestamp_is_used_only_when_mapped_explicitly(self):
        doc = [rec(last_import=None, last_log_timestamp=EPOCH_2026_01_01)]
        self.assertEqual(build(doc).rows[0].last_import_status, "unknown")
        explicit = build(doc, field_map(last_import_at="last_log_timestamp")).rows[0]
        self.assertEqual(explicit.last_import_status, "ok")
        self.assertEqual(explicit.last_import_at_jst, "2026-01-01T09:00:00+09:00")

    def test_missing_required_names_are_errors(self):
        with self.assertRaisesRegex(bi.InventoryError, "record #1: table path 'table' is missing"):
            build([rec(table=OMIT)])
        with self.assertRaisesRegex(bi.InventoryError, "database must be a non-empty string"):
            build([rec(database=None)])
        with self.assertRaisesRegex(bi.InventoryError, "table must be a non-empty string"):
            build([rec(table="   ")])
        with self.assertRaisesRegex(bi.InventoryError, "table must be a non-empty string"):
            build([rec(table=12)])

    def test_mapped_last_import_path_absent_everywhere_is_schema_drift(self):
        with self.assertRaisesRegex(bi.InventoryError, "not found in any included record"):
            build([rec(last_import=OMIT), rec("app", "b", last_import=OMIT)])


class TimestampTests(unittest.TestCase):
    def test_unix_seconds(self):
        result = classify(0)
        self.assertEqual((result.status, result.jst, result.raw), ("ok", "1970-01-01T09:00:00+09:00", "0"))
        self.assertEqual(classify(EPOCH_2026_01_01).jst, "2026-01-01T09:00:00+09:00")
        self.assertEqual(classify(str(EPOCH_2026_01_01)).jst, "2026-01-01T09:00:00+09:00")

    def test_unix_milliseconds_truncate_to_seconds(self):
        result = classify(EPOCH_2026_01_01 * 1000 + 123, fmt="unix_milliseconds")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.jst, "2026-01-01T09:00:00+09:00")
        self.assertEqual(result.raw, str(EPOCH_2026_01_01 * 1000 + 123))

    def test_iso_with_z_offset_is_converted_to_jst(self):
        self.assertEqual(
            classify("2026-12-03T23:00:00Z", fmt="iso8601").jst,
            "2026-12-04T08:00:00+09:00",
        )

    def test_iso_with_offset_forms_and_fraction(self):
        cases = {
            "2026-12-04T16:12:00+09:00": "2026-12-04T16:12:00+09:00",
            "2026-12-04T16:12:00+0900": "2026-12-04T16:12:00+09:00",
            "2026-12-04T16:12:00.987654+09:00": "2026-12-04T16:12:00+09:00",
            "2026-12-04 16:12:00+09:00": "2026-12-04T16:12:00+09:00",
            "2026-12-04T07:12:00-09:00": "2026-12-05T01:12:00+09:00",
            "2026-12-04T16:12+09": "2026-12-04T16:12:00+09:00",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                result = classify(raw, fmt="iso8601")
                self.assertEqual((result.status, result.jst), ("ok", expected))

    def test_naive_iso_uses_input_timezone(self):
        self.assertEqual(
            classify("2026-12-03T10:00:00", fmt="iso8601", tz="America/New_York").jst,
            "2026-12-04T00:00:00+09:00",
        )

    def test_naive_iso_respects_daylight_saving_in_input_timezone(self):
        self.assertEqual(
            classify("2026-07-01T10:00:00", fmt="iso8601", tz="America/New_York").jst,
            "2026-07-01T23:00:00+09:00",
        )

    def test_explicit_offset_wins_over_input_timezone(self):
        self.assertEqual(
            classify("2026-12-04T16:12:00+09:00", fmt="iso8601", tz="America/New_York").jst,
            "2026-12-04T16:12:00+09:00",
        )

    def test_naive_iso_without_input_timezone_is_invalid_and_raw_kept(self):
        result = classify("2026-12-04T16:12:00", fmt="iso8601")
        self.assertEqual(result.status, "invalid")
        self.assertIsNone(result.jst)
        self.assertEqual(result.raw, "2026-12-04T16:12:00")
        self.assertIn("naive", result.reason)

    def test_malformed_iso_values_are_invalid(self):
        bad = [
            "2026-12-04",  # date only: no time of day, so not guessed
            "2026/12/04 16:12:00",
            "2026-02-30T00:00:00Z",
            "2026-12-04T24:00:00Z",
            "2026-12-04T23:59:60Z",  # leap second
            "2026-12-04T16:12:00+25:00",
            "2026-12-04T16:12:00z",  # lowercase Z is not accepted
            "2026-12-04T16:12:00Z trailing",
            "not a date",
            "٢٠٢٦-12-04T16:12:00Z",  # Arabic-Indic digits
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                result = classify(raw, fmt="iso8601", tz="Asia/Tokyo")
                self.assertEqual(result.status, "invalid")
                self.assertEqual(result.raw, raw)
                self.assertIsNone(result.jst)

    def test_surrounding_whitespace_is_trimmed_but_raw_is_kept(self):
        result = classify("  2026-12-04T16:12:00+09:00 ", fmt="iso8601")
        self.assertEqual((result.status, result.jst), ("ok", "2026-12-04T16:12:00+09:00"))
        self.assertEqual(result.raw, "  2026-12-04T16:12:00+09:00 ")

    def test_unix_values_of_wrong_type_or_range_are_invalid(self):
        bad = [
            (True, "unix_seconds"),
            (1.7e9, "unix_seconds"),
            (1767225600.0, "unix_seconds"),
            ("1767225600.5", "unix_seconds"),
            ("-1", "unix_seconds"),
            (-5, "unix_seconds"),
            ("2026-01-01T00:00:00Z", "unix_seconds"),
            ("١٢٣", "unix_seconds"),
            ("9" * 40, "unix_seconds"),  # beyond timedelta range
            (10 ** 15, "unix_seconds"),  # beyond datetime range
            (10 ** 18, "unix_milliseconds"),
            (EPOCH_2026_01_01, "iso8601"),  # wrong format for the mapping
            ({"t": 1}, "unix_seconds"),
            ([1], "unix_seconds"),
        ]
        for value, fmt in bad:
            with self.subTest(value=value, fmt=fmt):
                result = classify(value, fmt=fmt)
                self.assertEqual(result.status, "invalid")
                self.assertIsNone(result.jst)
                self.assertIsNotNone(result.raw)

    def test_null_and_blank_last_import_are_unknown(self):
        for value in (None, "", "   ", "\t\n"):
            with self.subTest(value=value):
                result = classify(value)
                self.assertEqual(result.status, "unknown")
                self.assertIsNone(result.jst)
        self.assertIsNone(classify(None).raw)
        self.assertEqual(classify("").raw, "")

    def test_missing_key_is_unknown_when_other_rows_have_it(self):
        result = bi.classify_last_import(found=False, value=None, fmt="unix_seconds", input_timezone=None)
        self.assertEqual((result.status, result.raw, result.jst), ("unknown", None, None))

    def test_invalid_raw_is_preserved_exactly(self):
        raw_obj = classify({"b": 1, "a": [2]})
        self.assertEqual(raw_obj.status, "invalid")
        self.assertEqual(raw_obj.raw, '{"a": [2], "b": 1}')
        self.assertEqual(classify(True).raw, "true")

    def test_build_reports_invalid_last_import_as_warning(self):
        result = build([rec(last_import="garbage")])
        self.assertEqual(result.rows[0].last_import_status, "invalid")
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("app.orders", result.warnings[0])

    def test_missing_last_import_key_on_some_rows_is_unknown(self):
        doc = [rec("app", "a", last_import=OMIT), rec("app", "b")]
        rows = {r.source_table: r for r in build(doc).rows}
        self.assertEqual(rows["a"].last_import_status, "unknown")
        self.assertEqual(rows["b"].last_import_status, "ok")

    def test_unmapped_last_import_leaves_every_row_unknown_without_drift_error(self):
        fm = field_map(last_import_at=None, last_import_format=None)
        rows = build([rec(last_import=OMIT), rec("app", "b")], fm).rows
        self.assertEqual({r.last_import_status for r in rows}, {"unknown"})


class SemanticsTests(unittest.TestCase):
    def test_ingestion_is_null_by_default_and_for_ui_max_time(self):
        for semantics in (None, "unknown", "ui_max_time"):
            with self.subTest(semantics=semantics):
                fm = field_map(last_import_semantics=semantics)
                row = build([rec()], fm).rows[0]
                self.assertEqual(row.last_import_status, "ok")
                self.assertIsNone(row.ingestion_at_jst)
                self.assertEqual(row.last_import_semantics, semantics or "unknown")

    def test_ingestion_mirrors_last_import_only_when_declared_ingestion_timestamp(self):
        fm = field_map(last_import_semantics="ingestion_timestamp")
        row = build([rec()], fm).rows[0]
        self.assertEqual(row.ingestion_at_jst, "2026-01-01T09:00:00+09:00")
        self.assertEqual(row.last_import_at_jst, row.ingestion_at_jst)

    def test_ingestion_is_null_when_declared_ingestion_value_is_not_ok(self):
        fm = field_map(last_import_semantics="ingestion_timestamp")
        rows = build([rec(last_import=None), rec("app", "b", last_import="bad")], fm).rows
        self.assertEqual([r.ingestion_at_jst for r in rows], [None, None])

    def test_output_columns_include_semantics_and_ingestion(self):
        row = build([rec()]).rows[0]
        self.assertEqual(tuple(asdict(row).keys()), tuple(bi.CSV_COLUMNS))
        self.assertEqual(bi.CSV_COLUMNS[-2:], ("last_import_semantics", "ingestion_at_jst"))


class DuplicateTests(unittest.TestCase):
    def test_exact_duplicate_is_an_error(self):
        with self.assertRaisesRegex(bi.InventoryError, "duplicate source table: records #1 .*and #2"):
            build([rec("app", "orders"), rec("app", "orders")])

    def test_case_variant_duplicate_is_an_error(self):
        with self.assertRaisesRegex(bi.InventoryError, "differ only by case"):
            build([rec("app", "Orders"), rec("app", "orders")])

    def test_same_table_name_in_different_databases_is_fine(self):
        rows = build([rec("app1", "orders"), rec("app2", "orders")]).rows
        self.assertEqual(len(rows), 2)

    def test_duplicates_in_system_schemas_are_still_errors(self):
        with self.assertRaisesRegex(bi.InventoryError, "duplicate"):
            build([rec("information_schema", "t"), rec("information_schema", "t")])


class SystemSchemaTests(unittest.TestCase):
    def test_information_schema_and_sys_are_excluded_by_default_case_insensitively(self):
        doc = [rec("app", "orders"), rec("information_schema", "tables"), rec("SYS", "x"), rec("Sys", "y")]
        result = build(doc)
        self.assertEqual([r.source_database for r in result.rows], ["app"])
        self.assertEqual(result.excluded_system_tables, 3)

    def test_include_system_keeps_them(self):
        doc = [rec("app", "orders"), rec("information_schema", "tables"), rec("sys", "x")]
        result = build(doc, include_system=True)
        self.assertEqual(len(result.rows), 3)
        self.assertEqual(result.excluded_system_tables, 0)

    def test_system_rows_with_missing_counts_do_not_block_the_build(self):
        doc = [rec("app", "orders"), rec("information_schema", "tables", rows=None, bytes=OMIT)]
        self.assertEqual(len(build(doc).rows), 1)

    def test_names_must_still_be_valid_for_excluded_rows(self):
        with self.assertRaisesRegex(bi.InventoryError, "database must be a non-empty string"):
            build([rec("app", "orders"), rec(None, "tables")])

    def test_all_rows_excluded_is_an_error_with_hint(self):
        with self.assertRaisesRegex(bi.InventoryError, "--include-system"):
            build([rec("information_schema", "tables")])

    def test_rows_are_sorted_deterministically(self):
        doc = [rec("b", "z"), rec("a", "y"), rec("a", "x")]
        keys = [(r.source_database, r.source_table) for r in build(doc).rows]
        self.assertEqual(keys, [("a", "x"), ("a", "y"), ("b", "z")])


class CsvSafetyTests(TempDirTestCase):
    def test_formula_prefixes_are_neutralized(self):
        cases = {
            "=1+1": "'=1+1",
            "+61": "'+61",
            "-1": "'-1",
            "-": "'-",
            "@SUM(A1)": "'@SUM(A1)",
            "\tcmd": "'\tcmd",
            "\rcmd": "'\rcmd",
            "\ncmd": "'\ncmd",
            "  =cmd": "'  =cmd",
            "\t=cmd": "'\t=cmd",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(bi.neutralize_formula(raw), expected)

    def test_ordinary_values_are_not_prefixed(self):
        for raw in ("orders", "a=b", "x-y", "2026-01-01", "", " plain", "日本語", "_=x"):
            with self.subTest(raw=raw):
                self.assertEqual(bi.neutralize_formula(raw), raw)

    def test_csv_file_neutralizes_formula_table_names_and_keeps_json_exact(self):
        evil = '=HYPERLINK("https://example.invalid","x")'
        doc = [rec("app", evil), rec("app", "+SUM(1)"), rec("app", "@cmd")]
        result = build(doc)
        out = self.out_dir()
        bi.write_outputs(result.rows, out)

        csv_rows = read_csv(out / "inventory.csv")
        csv_names = {row[1] for row in csv_rows[1:]}
        self.assertIn("'" + evil, csv_names)
        self.assertIn("'+SUM(1)", csv_names)
        self.assertIn("'@cmd", csv_names)
        for name in csv_names:
            self.assertFalse(name[:1] in ("=", "+", "-", "@"), name)

        json_names = {row["source_table"] for row in json.loads((out / "inventory.json").read_text(encoding="utf-8"))}
        self.assertEqual(json_names, {evil, "+SUM(1)", "@cmd"})

    def test_raw_last_import_formula_is_neutralized_in_csv_only(self):
        result = build([rec(last_import="=1+1")])
        out = self.out_dir()
        bi.write_outputs(result.rows, out)
        csv_rows = read_csv(out / "inventory.csv")
        self.assertEqual(csv_rows[1][4], "'=1+1")
        self.assertEqual(csv_rows[1][6], "invalid")
        self.assertEqual(json.loads((out / "inventory.json").read_text(encoding="utf-8"))[0]["last_import_at_raw"], "=1+1")

    def test_negative_raw_epoch_is_neutralized_in_csv(self):
        out = self.out_dir()
        bi.write_outputs(build([rec(last_import=-1)]).rows, out)
        self.assertEqual(read_csv(out / "inventory.csv")[1][4], "'-1")

    def test_csv_quotes_every_cell_and_header_is_exact(self):
        out = self.out_dir()
        bi.write_outputs(build([rec()]).rows, out)
        rows = read_csv(out / "inventory.csv")
        self.assertEqual(rows[0], EXPECTED_HEADER)
        raw_text = (out / "inventory.csv").read_bytes()
        self.assertTrue(raw_text.startswith(b"\xef\xbb\xbf"))  # UTF-8 BOM for Excel
        self.assertIn(b'"app","orders"', raw_text)

    def test_weird_table_names_round_trip_through_csv(self):
        names = [
            'orders, "quoted"',
            "multi\nline",
            " leading space",
            "trailing space ",
            "日本語テーブル",
            "emoji-\U0001F642",
            "semi;colon",
            "tab\tinside",
        ]
        out = self.out_dir()
        bi.write_outputs(build([rec("app", n) for n in names]).rows, out)
        csv_names = {row[1] for row in read_csv(out / "inventory.csv")[1:]}
        json_names = {row["source_table"] for row in json.loads((out / "inventory.json").read_text(encoding="utf-8"))}
        self.assertEqual(csv_names, set(names))
        self.assertEqual(json_names, set(names))

    def test_empty_and_null_cells_are_blank_in_csv(self):
        out = self.out_dir()
        bi.write_outputs(build([rec(rows=OMIT, bytes=OMIT, last_import=None)], field_map(record_count=None, size_bytes=None, last_import_at=None, last_import_format=None)).rows, out)
        row = read_csv(out / "inventory.csv")[1]
        self.assertEqual(row[2:6], ["", "", "", ""])
        self.assertEqual(row[6], "unknown")


class OutputDirTests(TempDirTestCase):
    def test_writes_both_files_into_new_directory(self):
        out = self.out_dir("fresh")
        csv_path, json_path = bi.write_outputs(build([rec()]).rows, out)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["inventory.csv", "inventory.json"])
        self.assertEqual(csv_path.name, "inventory.csv")
        self.assertEqual(json_path.name, "inventory.json")

    def test_existing_directory_is_refused_and_untouched(self):
        out = self.out_dir("existing")
        out.mkdir()
        keep = out / "keep.txt"
        keep.write_text("do not touch", encoding="utf-8")
        with self.assertRaisesRegex(bi.InventoryError, "already exists"):
            bi.write_outputs(build([rec()]).rows, out)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["keep.txt"])
        self.assertEqual(keep.read_text(encoding="utf-8"), "do not touch")

    def test_existing_empty_directory_is_refused(self):
        out = self.out_dir("empty")
        out.mkdir()
        with self.assertRaisesRegex(bi.InventoryError, "already exists"):
            bi.write_outputs(build([rec()]).rows, out)
        self.assertEqual(list(out.iterdir()), [])

    def test_existing_file_path_is_refused(self):
        out = self.out_dir("a-file")
        out.write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(bi.InventoryError, "already exists"):
            bi.write_outputs(build([rec()]).rows, out)
        self.assertEqual(out.read_text(encoding="utf-8"), "x")

    def test_symlink_to_existing_directory_is_refused(self):
        real = self.out_dir("real")
        real.mkdir()
        link = self.out_dir("link")
        os.symlink(real, link)
        with self.assertRaisesRegex(bi.InventoryError, "already exists"):
            bi.write_outputs(build([rec()]).rows, link)
        self.assertEqual(list(real.iterdir()), [])

    def test_dangling_symlink_is_refused(self):
        link = self.out_dir("dangling")
        os.symlink(self.tmp / "missing-target", link)
        with self.assertRaisesRegex(bi.InventoryError, "already exists"):
            bi.require_new_output_dir(link)

    def test_missing_parent_directory_is_refused(self):
        out = self.tmp / "no" / "such" / "parent" / "out"
        with self.assertRaisesRegex(bi.InventoryError, "parent directory does not exist"):
            bi.write_outputs(build([rec()]).rows, out)
        self.assertFalse((self.tmp / "no").exists())

    def test_failed_write_leaves_no_partial_output(self):
        # A lone surrogate is valid JSON input but cannot be written as UTF-8.
        out = self.out_dir("partial")
        doc = [rec("app", "\ud800bad")]
        with self.assertRaisesRegex(bi.InventoryError, "cannot be encoded as UTF-8"):
            bi.write_outputs(build(doc).rows, out)
        self.assertFalse(out.exists())

    def test_cli_build_refuses_existing_output_before_parsing_input(self):
        out = self.out_dir("cli-existing")
        out.mkdir()
        fm = self.write_json("fm.json", field_map())
        code, _out, err = run_cli("build", "--input", str(self.tmp / "does-not-exist.json"),
                                  "--field-map", str(fm), "--output-dir", str(out))
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)

    def test_validation_failure_creates_no_directory(self):
        meta = self.write_json("meta.json", [rec(rows=OMIT)])
        fm = self.write_json("fm.json", field_map())
        out = self.out_dir("never")
        code, _out, err = run_cli("build", "--input", str(meta), "--field-map", str(fm), "--output-dir", str(out))
        self.assertEqual(code, 1)
        self.assertIn("mapped record_count path", err)
        self.assertFalse(out.exists())


class MalformedInputTests(TempDirTestCase):
    def test_invalid_json_is_an_error(self):
        path = self.tmp / "bad.json"
        path.write_text("[{'database': 'x'}]", encoding="utf-8")
        with self.assertRaisesRegex(bi.InventoryError, "not valid JSON"):
            bi.load_json_file(str(path))

    def test_empty_file_is_an_error(self):
        path = self.tmp / "empty.json"
        path.write_text("", encoding="utf-8")
        with self.assertRaisesRegex(bi.InventoryError, "not valid JSON"):
            bi.load_json_file(str(path))

    def test_duplicate_json_keys_are_rejected(self):
        path = self.tmp / "dup.json"
        path.write_text('[{"database": "a", "database": "b", "table": "t"}]', encoding="utf-8")
        with self.assertRaisesRegex(bi.InventoryError, "repeats key 'database'"):
            bi.load_json_file(str(path))

    def test_nan_and_infinity_are_rejected(self):
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                path = self.tmp / f"{literal}.json"
                path.write_text('[{"database": "a", "table": "t", "rows": %s}]' % literal, encoding="utf-8")
                with self.assertRaisesRegex(bi.InventoryError, "non-standard JSON constant"):
                    bi.load_json_file(str(path))

    def test_non_utf8_bytes_are_rejected(self):
        path = self.tmp / "latin1.json"
        path.write_bytes('[{"database": "\xe9", "table": "t"}]'.encode("latin-1"))
        with self.assertRaisesRegex(bi.InventoryError, "not valid UTF-8"):
            bi.load_json_file(str(path))

    def test_utf8_bom_is_accepted(self):
        path = self.tmp / "bom.json"
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps([rec()]).encode("utf-8"))
        self.assertEqual(len(bi.extract_records(bi.load_json_file(str(path)))[1]), 1)

    def test_missing_input_file_is_an_error(self):
        with self.assertRaisesRegex(bi.InventoryError, "cannot read"):
            bi.load_json_file(str(self.tmp / "nope.json"))

    def test_cli_reports_errors_with_exit_code_one(self):
        meta = self.write_json("meta.json", {"unexpected": []})
        fm = self.write_json("fm.json", field_map())
        code, out, err = run_cli("build", "--input", str(meta), "--field-map", str(fm), "--output-dir", str(self.out_dir()))
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("error: "))
        self.assertEqual(out, "")


class InspectTests(TempDirTestCase):
    def test_prints_field_names_types_and_presence_without_values(self):
        canary = "CANARY_7f3a_SHOULD_NOT_APPEAR"
        doc = {
            "data": [
                {"database": "app", "table": "orders", "rows": 10, "stats": {"size": 5}, "note": canary},
                {"database": "app", "table": "users", "rows": None, "stats": {"size": 6}},
            ]
        }
        path = self.write_json("inspect.json", doc)
        code, out, _err = run_cli("inspect", "--input", str(path))
        self.assertEqual(code, 0)
        self.assertNotIn(canary, out)
        self.assertNotIn("orders", out)
        report = json.loads(out)
        self.assertEqual(report["shape"], "data")
        self.assertEqual(report["input_records"], 2)
        fields = report["fields"]
        self.assertEqual(fields["rows"], {"types": ["integer", "null"], "present_in_records": 2})
        self.assertEqual(fields["stats"]["types"], ["object"])
        self.assertEqual(fields["stats.size"], {"types": ["integer"], "present_in_records": 2})
        self.assertEqual(fields["note"], {"types": ["string"], "present_in_records": 1})

    def test_reports_shape_for_results_wrapper(self):
        path = self.write_json("results.json", {"results": [rec()]})
        code, out, _err = run_cli("inspect", "--input", str(path))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["shape"], "results")

    def test_inspect_rejects_malformed_documents(self):
        path = self.write_json("bad.json", ["ok", 1])
        code, _out, err = run_cli("inspect", "--input", str(path))
        self.assertEqual(code, 1)
        self.assertIn("record #1 is not a JSON object", err)


class SupplementTests(TempDirTestCase):
    """Supplement is a normalized inventory.json from another build (a list of rows)."""

    def base_rows(self, *records, fm=None):
        return build(list(records), fm if fm is not None else field_map()).rows

    def sup_entry(self, db, tbl, **overrides):
        entry = {
            "source_database": db,
            "source_table": tbl,
            "record_count_metadata": None,
            "size_bytes_metadata": None,
            "last_import_at_raw": None,
            "last_import_at_jst": None,
            "last_import_status": "unknown",
            "last_import_semantics": "unknown",
            "ingestion_at_jst": None,
        }
        entry.update(overrides)
        return entry

    def ok_entry(self, db, tbl, semantics="ui_max_time", raw="1767225600"):
        return self.sup_entry(
            db, tbl,
            last_import_at_raw=raw,
            last_import_at_jst="2026-01-01T09:00:00+09:00",
            last_import_status="ok",
            last_import_semantics=semantics,
            ingestion_at_jst="2026-01-01T09:00:00+09:00" if semantics == "ingestion_timestamp" else None,
        )

    def load(self, entries):
        return bi.load_supplement(str(self.write_json("sup.json", entries)))

    def test_fills_only_null_counts_and_never_overrides_known_values(self):
        base = [irow("app", "a"), irow("app", "b", count=5, size=7)]
        sup = self.load([
            self.sup_entry("app", "a", record_count_metadata=100, size_bytes_metadata=200),
            self.sup_entry("app", "b", record_count_metadata=999, size_bytes_metadata=999),
        ])
        enriched, stats = bi.apply_supplement(base, sup)
        by_table = {r.source_table: r for r in enriched}
        self.assertEqual(by_table["a"].record_count_metadata, 100)
        self.assertEqual(by_table["a"].size_bytes_metadata, 200)
        self.assertEqual(by_table["b"].record_count_metadata, 5)
        self.assertEqual(by_table["b"].size_bytes_metadata, 7)
        self.assertEqual(stats.record_count_filled, 1)
        self.assertEqual(stats.size_bytes_filled, 1)

    def test_fills_unknown_last_import_from_ok_supplement(self):
        base = self.base_rows(rec("app", "a", last_import=None),
                              fm=field_map(last_import_semantics="unknown"))
        enriched, stats = bi.apply_supplement(base, self.load([self.ok_entry("app", "a")]))
        row = enriched[0]
        self.assertEqual((row.last_import_status, row.last_import_at_raw, row.last_import_at_jst),
                         ("ok", "1767225600", "2026-01-01T09:00:00+09:00"))
        self.assertEqual(row.last_import_semantics, "ui_max_time")
        self.assertIsNone(row.ingestion_at_jst)
        self.assertEqual(stats.last_import_filled, 1)

    def test_unmapped_base_last_import_adopts_supplement_ingestion_semantics(self):
        base = self.base_rows(rec("app", "a"), fm=field_map(last_import_at=None, last_import_format=None))
        enriched, _ = bi.apply_supplement(base, self.load([self.ok_entry("app", "a", semantics="ingestion_timestamp")]))
        self.assertEqual(enriched[0].last_import_semantics, "ingestion_timestamp")
        self.assertEqual(enriched[0].ingestion_at_jst, "2026-01-01T09:00:00+09:00")

    def test_does_not_override_known_ok_or_invalid_base_last_import(self):
        base = self.base_rows(rec("app", "ok_one"), rec("app", "bad_one", last_import="garbage"))
        sup = self.load([self.ok_entry("app", "ok_one", raw="1"), self.ok_entry("app", "bad_one", raw="2")])
        enriched, stats = bi.apply_supplement(base, sup)
        by_table = {r.source_table: r for r in enriched}
        self.assertEqual(by_table["ok_one"].last_import_at_raw, str(EPOCH_2026_01_01))
        self.assertEqual(by_table["bad_one"].last_import_status, "invalid")
        self.assertEqual(by_table["bad_one"].last_import_at_raw, "garbage")
        self.assertEqual(stats.last_import_filled, 0)

    def test_supplement_rows_not_in_base_are_never_appended(self):
        base = self.base_rows(rec("app", "a"))
        sup = self.load([self.sup_entry("app", "extra", record_count_metadata=5), self.ok_entry("app", "other")])
        enriched, stats = bi.apply_supplement(base, sup)
        self.assertEqual([(r.source_database, r.source_table) for r in enriched], [("app", "a")])
        self.assertEqual(stats.unmatched_rows_ignored, 2)

    def test_matching_is_exact_so_case_variants_are_not_guessed(self):
        base = self.base_rows(rec("app", "Orders", rows=None))
        sup = self.load([self.sup_entry("app", "orders", record_count_metadata=42)])
        enriched, stats = bi.apply_supplement(base, sup)
        self.assertIsNone(enriched[0].record_count_metadata)
        self.assertEqual(stats.unmatched_rows_ignored, 1)

    def test_duplicate_supplement_keys_are_rejected_including_case_variants(self):
        with self.assertRaisesRegex(bi.InventoryError, "duplicate supplement table"):
            self.load([self.sup_entry("app", "a"), self.sup_entry("app", "a")])
        with self.assertRaisesRegex(bi.InventoryError, "duplicate supplement table"):
            self.load([self.sup_entry("app", "A"), self.sup_entry("app", "a")])

    def test_supplement_must_be_an_array_of_objects(self):
        for doc in ({"results": []}, "rows", [["x"]]):
            with self.subTest(doc=doc):
                path = self.write_json("sup-bad.json", doc)
                with self.assertRaises(bi.InventoryError):
                    bi.load_supplement(str(path))

    def test_supplement_entries_need_exactly_the_normalized_keys(self):
        entry = self.sup_entry("app", "a")
        del entry["ingestion_at_jst"]
        with self.assertRaisesRegex(bi.InventoryError, "wrong keys.*missing: \\['ingestion_at_jst'\\]"):
            self.load([entry])
        entry = self.sup_entry("app", "a", extra_field=1)
        with self.assertRaisesRegex(bi.InventoryError, "unexpected: \\['extra_field'\\]"):
            self.load([entry])

    def test_supplement_values_are_validated(self):
        cases = [
            ({"source_table": ""}, "source_table must be a non-empty string"),
            ({"record_count_metadata": -1}, "record_count_metadata must be null or a non-negative integer"),
            ({"size_bytes_metadata": "12"}, "size_bytes_metadata must be null or a non-negative integer"),
            ({"size_bytes_metadata": True}, "size_bytes_metadata must be null or a non-negative integer"),
            ({"last_import_status": "fresh"}, "last_import_status must be one of"),
            ({"last_import_semantics": "ingest"}, "last_import_semantics must be one of"),
            ({"last_import_at_jst": "2026-01-01T09:00:00+09:00"}, "must be set exactly when status is ok"),
            ({"last_import_status": "ok", "last_import_at_jst": None}, "must be set exactly when status is ok"),
            ({"last_import_status": "ok", "last_import_at_jst": "x", "last_import_semantics": "ingestion_timestamp"},
             "ingestion_at_jst is inconsistent"),
        ]
        for overrides, pattern in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(bi.InventoryError, pattern):
                    self.load([self.sup_entry("app", "a", **overrides)])

    def test_conflicting_semantics_is_rejected_when_a_fill_would_mix_them(self):
        base = self.base_rows(rec("app", "a", last_import=None),
                              fm=field_map(last_import_semantics="ui_max_time"))
        sup = self.load([self.ok_entry("app", "a", semantics="ingestion_timestamp")])
        with self.assertRaisesRegex(bi.InventoryError, "conflicting last_import_semantics"):
            bi.apply_supplement(base, sup)

    def test_known_base_semantics_against_unknown_supplement_semantics_is_rejected(self):
        base = self.base_rows(rec("app", "a", last_import=None),
                              fm=field_map(last_import_semantics="ui_max_time"))
        sup = self.load([self.ok_entry("app", "a", semantics="unknown")])
        with self.assertRaisesRegex(bi.InventoryError, "conflicting"):
            bi.apply_supplement(base, sup)

    def test_semantics_conflict_is_ignored_when_no_fill_happens(self):
        base = self.base_rows(rec("app", "a"), fm=field_map(last_import_semantics="ui_max_time"))
        sup = self.load([self.ok_entry("app", "a", semantics="ingestion_timestamp")])
        enriched, stats = bi.apply_supplement(base, sup)
        self.assertEqual(enriched[0].last_import_semantics, "ui_max_time")
        self.assertIsNone(enriched[0].ingestion_at_jst)
        self.assertEqual(stats.last_import_filled, 0)

    def test_cli_build_with_supplement_end_to_end_and_no_overwrite(self):
        meta = self.write_json("meta.json", {"results": [rec("app", "a", rows=None, last_import=None),
                                                         rec("app", "b", rows=3)]})
        fm = self.write_json("fm.json", field_map(last_import_at=None, last_import_format=None, record_count="rows"))
        first = self.out_dir("first")
        code, _out, err = run_cli("build", "--input", str(meta), "--field-map", str(fm), "--output-dir", str(first))
        self.assertEqual(code, 0, err)
        # The first build's own inventory.json acts as the supplement for a second build.
        sup_path = first / "inventory.json"
        sup_rows = json.loads(sup_path.read_text(encoding="utf-8"))
        self.assertEqual(sup_rows[0]["source_table"], "a")
        sup_rows[0]["record_count_metadata"] = 77
        sup_rows[0]["last_import_at_raw"] = "1767225600"
        sup_rows[0]["last_import_at_jst"] = "2026-01-01T09:00:00+09:00"
        sup_rows[0]["last_import_status"] = "ok"
        sup_rows[0]["last_import_semantics"] = "ui_max_time"
        sup_path.write_text(json.dumps(sup_rows), encoding="utf-8")

        meta2 = self.write_json("meta2.json", [rec("app", "a", rows=None, last_import=None),
                                               rec("app", "c", rows=3)])
        second = self.out_dir("second")
        code, out, err = run_cli("build", "--input", str(meta2), "--field-map", str(fm),
                                 "--output-dir", str(second), "--supplement", str(sup_path))
        self.assertEqual(code, 0, err)
        summary = json.loads(out)
        self.assertEqual(summary["supplement"]["file_entries"], 2)
        self.assertEqual(summary["supplement"]["record_count_filled"], 1)
        self.assertEqual(summary["supplement"]["last_import_filled"], 1)
        self.assertEqual(summary["supplement"]["unmatched_rows_ignored"], 1)
        rows = json.loads((second / "inventory.json").read_text(encoding="utf-8"))
        self.assertEqual([r["source_table"] for r in rows], ["a", "c"])
        self.assertEqual(rows[0]["record_count_metadata"], 77)
        self.assertEqual(rows[0]["last_import_status"], "ok")

        # Overwrite safety still applies when a supplement is used.
        code, _out, err = run_cli("build", "--input", str(meta2), "--field-map", str(fm),
                                  "--output-dir", str(second), "--supplement", str(sup_path))
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)

    def test_cli_missing_supplement_file_is_an_error_and_writes_nothing(self):
        meta = self.write_json("meta.json", [rec()])
        fm = self.write_json("fm.json", field_map())
        out = self.out_dir("nope")
        code, _out, err = run_cli("build", "--input", str(meta), "--field-map", str(fm),
                                  "--output-dir", str(out), "--supplement", str(self.tmp / "missing.json"))
        self.assertEqual(code, 1)
        self.assertIn("cannot read", err)
        self.assertFalse(out.exists())


class CliBuildTests(TempDirTestCase):
    def test_build_writes_expected_files_and_summary(self):
        meta = self.write_json("meta.json", {"data": [rec("app", "orders"), rec("information_schema", "tables", rows=None)]})
        fm = self.write_json("fm.json", field_map(last_import_semantics="ui_max_time"))
        out = self.out_dir("cli")
        code, stdout, stderr = run_cli("build", "--input", str(meta), "--field-map", str(fm), "--output-dir", str(out))
        self.assertEqual(code, 0, stderr)
        summary = json.loads(stdout)
        self.assertEqual(summary["tables"], 1)
        self.assertEqual(summary["excluded_system_tables"], 1)
        self.assertEqual(summary["last_import_status"], {"ok": 1, "unknown": 0, "invalid": 0})
        self.assertIn("approximate", summary["note"])
        self.assertEqual(read_csv(out / "inventory.csv")[0], EXPECTED_HEADER)

    def test_include_system_flag_is_honored(self):
        meta = self.write_json("meta.json", [rec("app", "orders"), rec("sys", "x")])
        fm = self.write_json("fm.json", field_map())
        out = self.out_dir("with-system")
        code, stdout, _stderr = run_cli("build", "--input", str(meta), "--field-map", str(fm),
                                        "--output-dir", str(out), "--include-system")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)["tables"], 2)

    def test_invalid_last_import_warning_goes_to_stderr_and_build_succeeds(self):
        meta = self.write_json("meta.json", [rec(last_import="not-a-time")])
        fm = self.write_json("fm.json", field_map())
        code, _stdout, stderr = run_cli("build", "--input", str(meta), "--field-map", str(fm),
                                        "--output-dir", str(self.out_dir("warn")))
        self.assertEqual(code, 0)
        self.assertIn("warning: app.orders", stderr)
        self.assertIn("last_import_at is invalid", stderr)

    def test_help_does_not_present_last_import_as_ingestion(self):
        # argparse wraps help text, so check the unwrapped description and the module docstring.
        parser = bi.build_parser()
        self.assertIn("not assumed to be ingestion time", parser.description)
        self.assertIn("last_import_semantics", parser.description)
        self.assertIn("ui_max_time", bi.__doc__)
        # The docstring may say last_import_semantics is ingestion_timestamp, but must never say last_import_at is ingestion.
        self.assertNotRegex(bi.__doc__, r"last_import_at\s+is\s+(the\s+|an?\s+)?(actual\s+|true\s+)?ingestion")


class SafetyTests(TempDirTestCase):
    def test_script_imports_only_standard_library_modules_without_network(self):
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        allowed = {
            "__future__", "argparse", "csv", "dataclasses", "datetime", "json", "os",
            "pathlib", "re", "sys", "typing", "zoneinfo",
        }
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add((node.module or "").split(".")[0])
        self.assertLessEqual(modules, allowed, f"unexpected imports: {sorted(modules - allowed)}")
        for banned in ("socket", "urllib", "http", "ssl", "subprocess", "requests", "ftplib"):
            self.assertNotIn(banned, modules)

    def test_build_makes_no_socket_connections(self):
        meta = self.write_json("meta.json", [rec(), rec("app", "b", last_import="2026-01-01T00:00:00Z")])
        fm = self.write_json("fm.json", field_map(last_import_format="unix_seconds"))
        with mock.patch("socket.socket", side_effect=AssertionError("network call attempted")) as sock, \
                mock.patch("socket.create_connection", side_effect=AssertionError("network call attempted")) as conn:
            code, _out, err = run_cli("build", "--input", str(meta), "--field-map", str(fm),
                                      "--output-dir", str(self.out_dir("offline")))
        self.assertEqual(sock.call_count, 0)
        self.assertEqual(conn.call_count, 0)
        self.assertIn(code, (0, 1), err)

    def test_isolated_subprocess_end_to_end(self):
        meta = self.write_json("meta.json", {"rows": [rec("app", "orders")]})
        fm = self.write_json("fm.json", field_map())
        out = self.out_dir("subprocess")
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "build", "--input", str(meta),
             "--field-map", str(fm), "--output-dir", str(out)],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((out / "inventory.csv").is_file())
        self.assertTrue((out / "inventory.json").is_file())

    def test_isolated_inspect_subprocess_does_not_echo_values(self):
        canary = "CANARY_SUBPROCESS_9d1e"
        meta = self.write_json("meta.json", [rec("app", "orders", note=canary)])
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "inspect", "--input", str(meta)],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(canary, proc.stdout)
        self.assertIn('"note"', proc.stdout)


if __name__ == "__main__":
    unittest.main()
