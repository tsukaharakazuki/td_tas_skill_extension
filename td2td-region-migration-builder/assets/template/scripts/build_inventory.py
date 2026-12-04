#!/usr/bin/env python3
"""Normalize Treasure Data table metadata into a candidate migration inventory.

Writes inventory.csv and inventory.json (one entry per source table) for the
td2td region-migration template. Standard library only; no network access.

Subcommands
  inspect --input FILE
      Print the field names found in the metadata records, with value types and
      how many records contain each field. Field values are never printed.
  build --input FILE --field-map FILE --output-dir NEWDIR
        [--include-system] [--supplement FILE]
      Write inventory.csv and inventory.json into NEWDIR. NEWDIR must not exist.

Input
  A JSON array of table objects, or an object holding exactly one of "data",
  "rows" or "results" whose value is that array (tdx JSON uses "results").

Field map (JSON object)
  database               required dotted path to the source database name
  table                  required dotted path to the source table name
  record_count           dotted path, or null when not mapped
  size_bytes             dotted path, or null when not mapped
  last_import_at         dotted path, or null when not mapped
  last_import_format     unix_seconds | unix_milliseconds | iso8601
                         (required when last_import_at is mapped)
  input_timezone         optional IANA zone such as Asia/Tokyo; only with iso8601.
                         Applied to ISO values that carry no offset. Naive ISO
                         values without it are reported as invalid.
  last_import_semantics  ui_max_time | ingestion_timestamp | unknown
                         (default unknown; only with last_import_at mapped)
record_count, size_bytes and last_import_at must be present as keys (use null).
Dotted paths split on "." and cannot address keys that contain a dot.

What "last import" means
  The Treasure Data UI "Last Import" is documented as the table's max time, not
  its ingestion time. last_import_at is therefore only the mapped value; what it
  represents is declared by last_import_semantics, which defaults to unknown.
  ingestion_at_jst is filled only when last_import_semantics is
  ingestion_timestamp; otherwise it is null. No other field is ever used as a
  fallback (updated_at, last_log_timestamp, MAX(time), ...) unless it is mapped
  explicitly in the field map.

Rules
  - record_count and size_bytes are approximate metadata. A mapped path must exist
    in every included record (a missing key fails the build as schema drift). A
    null value means unknown and produces an empty cell and JSON null. Any other
    value must be a non-negative integer (digit strings are accepted); anything
    else fails the build.
  - last_import_at: a missing key or a null/blank value gives status "unknown".
    A value that cannot be converted gives status "invalid" and the raw value is
    kept. If the mapped key appears in no included record, the build fails
    (schema drift).
  - Duplicate (database, table) pairs fail the build, including pairs that differ
    only by case.
  - information_schema, sys and system are excluded unless --include-system is given.
  - --supplement FILE is a normalized inventory.json from another build. Rows are
    matched by exact (source_database, source_table). The supplement fills only
    null counts and "unknown" last-import fields. It never adds rows, never
    overrides a known value, and fails on duplicate keys, malformed entries, or
    conflicting last_import_semantics where a fill would mix them.
  - CSV cells that begin with = + - @ (after optional leading whitespace), or with
    a tab, CR or LF, get a leading apostrophe so spreadsheets do not evaluate them.
    inventory.json keeps the exact values. inventory.csv is written as UTF-8 with
    a BOM so Excel reads Japanese names correctly.
  - last_import_at_jst is ISO 8601 in Asia/Tokyo (+09:00), truncated to seconds.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

JST = timezone(timedelta(hours=9), "JST")
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
DEFAULT_EXCLUDED_SCHEMAS = frozenset({"information_schema", "sys", "system"})
WRAPPER_KEYS = ("data", "rows", "results")

LAST_IMPORT_FORMATS = ("unix_seconds", "unix_milliseconds", "iso8601")
SEM_UI_MAX_TIME = "ui_max_time"
SEM_INGESTION = "ingestion_timestamp"
SEM_UNKNOWN = "unknown"
SEMANTICS = (SEM_UI_MAX_TIME, SEM_INGESTION, SEM_UNKNOWN)

STATUS_OK = "ok"
STATUS_UNKNOWN = "unknown"
STATUS_INVALID = "invalid"
STATUSES = (STATUS_OK, STATUS_UNKNOWN, STATUS_INVALID)

REQUIRED_MAP_KEYS = frozenset({"database", "table", "record_count", "size_bytes", "last_import_at"})
OPTIONAL_MAP_KEYS = frozenset({"last_import_format", "input_timezone", "last_import_semantics"})

CSV_COLUMNS = (
    "source_database",
    "source_table",
    "record_count_metadata",
    "size_bytes_metadata",
    "last_import_at_raw",
    "last_import_at_jst",
    "last_import_status",
    "last_import_semantics",
    "ingestion_at_jst",
)
CSV_NAME = "inventory.csv"
JSON_NAME = "inventory.json"

_DIGITS = re.compile(r"[0-9]+")
_ISO_8601 = re.compile(
    r"(?P<year>[0-9]{4})-(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"
    r"[T ](?P<hour>[0-9]{2}):(?P<minute>[0-9]{2})"
    r"(?::(?P<second>[0-9]{2})(?:\.[0-9]{1,9})?)?"
    r"(?P<offset>Z|[+-][0-9]{2}(?::?[0-9]{2})?)?"
)
_FORMULA_LEADERS = ("=", "+", "-", "@")


class InventoryError(Exception):
    """A problem the operator must fix. The CLI prints it and exits with 1."""


class _BadTimestamp(Exception):
    """Internal: a last-import value could not be converted."""


@dataclass(frozen=True)
class FieldMap:
    database: str
    table: str
    record_count: Optional[str]
    size_bytes: Optional[str]
    last_import_at: Optional[str]
    last_import_format: Optional[str]
    input_timezone: Optional[str]
    last_import_semantics: str


@dataclass(frozen=True)
class InventoryRow:
    source_database: str
    source_table: str
    record_count_metadata: Optional[int]
    size_bytes_metadata: Optional[int]
    last_import_at_raw: Optional[str]
    last_import_at_jst: Optional[str]
    last_import_status: str
    last_import_semantics: str
    ingestion_at_jst: Optional[str]


class LastImport(NamedTuple):
    status: str
    raw: Optional[str]
    jst: Optional[str]
    reason: Optional[str]


@dataclass
class BuildResult:
    rows: List[InventoryRow]
    excluded_system_tables: int
    warnings: List[str]


@dataclass
class SupplementStats:
    record_count_filled: int = 0
    size_bytes_filled: int = 0
    last_import_filled: int = 0
    unmatched_rows_ignored: int = 0


# ---------------------------------------------------------------------------
# JSON loading and shape handling
# ---------------------------------------------------------------------------

def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InventoryError(f"JSON object repeats key {key!r}")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    raise InventoryError(f"non-standard JSON constant {name} is not allowed")


def load_json_file(path: str) -> Any:
    try:
        with open(path, encoding="utf-8-sig") as fh:
            text = fh.read()
    except OSError as exc:
        raise InventoryError(f"cannot read {path}: {exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise InventoryError(f"{path} is not valid UTF-8") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise InventoryError(
            f"{path} is not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})"
        ) from exc


def extract_records(document: Any) -> Tuple[str, List[Dict[str, Any]]]:
    if isinstance(document, list):
        shape, records = "array", document
    elif isinstance(document, dict):
        present = [key for key in WRAPPER_KEYS if key in document]
        if not present:
            raise InventoryError(
                "input must be a JSON array, or an object with one of: " + ", ".join(WRAPPER_KEYS)
            )
        if len(present) > 1:
            raise InventoryError(
                "input object has more than one of " + ", ".join(present) + "; keep exactly one"
            )
        shape = present[0]
        records = document[shape]
        if not isinstance(records, list):
            raise InventoryError(f"'{shape}' must be a JSON array")
    else:
        raise InventoryError(
            "input must be a JSON array, or an object with one of: " + ", ".join(WRAPPER_KEYS)
        )
    for position, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise InventoryError(f"record #{position} is not a JSON object")
    return shape, records


def json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def _collect_types(node: Dict[str, Any], prefix: str, out: Dict[str, str]) -> None:
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else key
        out[path] = json_type(value)
        if isinstance(value, dict):
            _collect_types(value, path, out)


def inspect_document(document: Any) -> Dict[str, Any]:
    """Field names, value types and presence counts only. No values."""
    shape, records = extract_records(document)
    seen: Dict[str, Dict[str, Any]] = {}
    for record in records:
        per_record: Dict[str, str] = {}
        _collect_types(record, "", per_record)
        for path, type_name in per_record.items():
            entry = seen.setdefault(path, {"types": set(), "present_in_records": 0})
            entry["types"].add(type_name)
            entry["present_in_records"] += 1
    fields = {
        path: {"types": sorted(entry["types"]), "present_in_records": entry["present_in_records"]}
        for path, entry in sorted(seen.items())
    }
    return {"shape": shape, "input_records": len(records), "fields": fields}


def get_path(record: Dict[str, Any], dotted: str) -> Tuple[bool, Any]:
    node: Any = record
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return False, None
        node = node[part]
    return True, node


# ---------------------------------------------------------------------------
# Field map
# ---------------------------------------------------------------------------

def _check_path(name: str, value: Any, required: bool) -> Optional[str]:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value or any(part == "" for part in value.split(".")):
        raise InventoryError(
            f"field-map '{name}' must be a dotted path such as 'a.b' with non-empty segments"
        )
    return value


def _check_timezone(name: Any) -> str:
    if not isinstance(name, str) or not name.strip():
        raise InventoryError(
            "input_timezone must be an IANA time zone name such as Asia/Tokyo or America/New_York"
        )
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise InventoryError(f"input_timezone {name!r} is not a known IANA time zone") from exc
    return name


def parse_field_map(raw: Any) -> FieldMap:
    if not isinstance(raw, dict):
        raise InventoryError("field-map must be a JSON object")
    unknown = sorted(set(raw) - REQUIRED_MAP_KEYS - OPTIONAL_MAP_KEYS)
    if unknown:
        raise InventoryError("field-map has unknown key(s): " + ", ".join(unknown))
    missing = sorted(REQUIRED_MAP_KEYS - set(raw))
    if missing:
        raise InventoryError(
            "field-map is missing key(s): " + ", ".join(missing)
            + " (record_count, size_bytes and last_import_at must be present; use null when not mapped)"
        )

    database = _check_path("database", raw["database"], required=True)
    table = _check_path("table", raw["table"], required=True)
    record_count = _check_path("record_count", raw["record_count"], required=False)
    size_bytes = _check_path("size_bytes", raw["size_bytes"], required=False)
    last_import_at = _check_path("last_import_at", raw["last_import_at"], required=False)
    fmt = raw.get("last_import_format")
    tz_name = raw.get("input_timezone")
    semantics = raw.get("last_import_semantics")
    if semantics is None:
        semantics = SEM_UNKNOWN
    if semantics not in SEMANTICS:
        raise InventoryError("last_import_semantics must be one of: " + ", ".join(SEMANTICS))

    if last_import_at is None:
        if fmt is not None:
            raise InventoryError("field-map sets last_import_format but last_import_at is not mapped")
        if tz_name is not None:
            raise InventoryError("field-map sets input_timezone but last_import_at is not mapped")
        if semantics != SEM_UNKNOWN:
            raise InventoryError("last_import_semantics requires last_import_at to be mapped")
    else:
        if fmt is None:
            raise InventoryError(
                "field-map maps last_import_at, so last_import_format is required: "
                + ", ".join(LAST_IMPORT_FORMATS)
            )
        if fmt not in LAST_IMPORT_FORMATS:
            raise InventoryError("last_import_format must be one of: " + ", ".join(LAST_IMPORT_FORMATS))
        if tz_name is not None:
            if fmt != "iso8601":
                raise InventoryError("input_timezone applies only to last_import_format iso8601")
            tz_name = _check_timezone(tz_name)

    return FieldMap(
        database=database,
        table=table,
        record_count=record_count,
        size_bytes=size_bytes,
        last_import_at=last_import_at,
        last_import_format=fmt,
        input_timezone=tz_name,
        last_import_semantics=semantics,
    )


# ---------------------------------------------------------------------------
# Per-field parsing
# ---------------------------------------------------------------------------

def _required_name(record: Dict[str, Any], path: str, label: str, position: int) -> str:
    found, value = get_path(record, path)
    if not found:
        raise InventoryError(f"record #{position}: {label} path {path!r} is missing")
    if not isinstance(value, str) or not value.strip():
        raise InventoryError(f"record #{position}: {label} must be a non-empty string")
    return value


def _as_count(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and _DIGITS.fullmatch(value.strip()):
        return int(value.strip())
    return None


def _parse_count(record: Dict[str, Any], path: str, label: str, position: int) -> Optional[int]:
    """Return the count, or None (unknown) when the key is present with a null value.

    A missing key is schema drift and fails. A non-null value that is not a
    non-negative integer fails. Neither error echoes the value back.
    """
    found, value = get_path(record, path)
    if not found:
        raise InventoryError(
            f"record #{position}: mapped {label} path {path!r} is missing (schema drift?)"
        )
    if value is None:
        return None
    count = _as_count(value)
    if count is None:
        raise InventoryError(f"record #{position}: {label} must be null or a non-negative integer")
    return count


def _optional_count(record: Dict[str, Any], path: Optional[str], label: str, position: int) -> Optional[int]:
    if path is None:
        return None
    return _parse_count(record, path, label, position)


def raw_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _to_jst(instant: datetime) -> str:
    try:
        return instant.astimezone(JST).isoformat(timespec="seconds")
    except (OverflowError, ValueError) as exc:
        raise _BadTimestamp("timestamp is outside the supported date range") from exc


def _offset_tzinfo(text: str) -> timezone:
    if text == "Z":
        return timezone.utc
    sign = -1 if text[0] == "-" else 1
    digits = text[1:].replace(":", "")
    hours = int(digits[:2])
    minutes = int(digits[2:]) if len(digits) > 2 else 0
    if hours > 23 or minutes > 59:
        raise _BadTimestamp("UTC offset is out of range")
    return timezone(sign * timedelta(hours=hours, minutes=minutes))


def _iso_to_jst(value: Any, input_timezone: Optional[str]) -> str:
    if not isinstance(value, str):
        raise _BadTimestamp("expected an ISO 8601 string")
    match = _ISO_8601.fullmatch(value.strip())
    if match is None:
        raise _BadTimestamp("not an ISO 8601 date-time (YYYY-MM-DDTHH:MM[:SS[.fff]][Z|+HH:MM])")
    try:
        naive = datetime(
            int(match["year"]),
            int(match["month"]),
            int(match["day"]),
            int(match["hour"]),
            int(match["minute"]),
            int(match["second"] or 0),
        )
    except ValueError as exc:
        raise _BadTimestamp("date or time is not a valid calendar value") from exc
    if match["offset"] is not None:
        instant = naive.replace(tzinfo=_offset_tzinfo(match["offset"]))
    elif input_timezone is None:
        raise _BadTimestamp("naive timestamp (no offset) and no input_timezone in the field-map")
    else:
        instant = naive.replace(tzinfo=ZoneInfo(input_timezone))
    return _to_jst(instant)


def _unix_to_jst(value: Any, seconds: bool) -> str:
    if isinstance(value, bool):
        raise _BadTimestamp("expected an integer epoch, got a boolean")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and _DIGITS.fullmatch(value.strip()):
        number = int(value.strip())
    else:
        raise _BadTimestamp("expected an integer epoch value")
    if number < 0:
        raise _BadTimestamp("negative epoch values are not accepted")
    try:
        delta = timedelta(seconds=number) if seconds else timedelta(milliseconds=number)
        instant = EPOCH + delta
    except OverflowError as exc:
        raise _BadTimestamp("epoch value is outside the supported date range") from exc
    return _to_jst(instant)


def classify_last_import(
    found: bool,
    value: Any,
    fmt: Optional[str],
    input_timezone: Optional[str],
) -> LastImport:
    """Classify one record's last-import value. Never guesses from other fields."""
    if fmt not in LAST_IMPORT_FORMATS:
        raise ValueError(f"unsupported last_import_format: {fmt!r}")
    if not found or value is None:
        return LastImport(STATUS_UNKNOWN, None, None, None)
    raw = raw_text(value)
    if isinstance(value, str) and not value.strip():
        return LastImport(STATUS_UNKNOWN, raw, None, None)
    try:
        if fmt == "iso8601":
            jst = _iso_to_jst(value, input_timezone)
        else:
            jst = _unix_to_jst(value, seconds=(fmt == "unix_seconds"))
    except _BadTimestamp as exc:
        return LastImport(STATUS_INVALID, raw, None, str(exc))
    return LastImport(STATUS_OK, raw, jst, None)


def derive_ingestion(semantics: str, status: str, jst: Optional[str]) -> Optional[str]:
    """ingestion_at_jst is set only when the mapped value is declared an ingestion timestamp."""
    return jst if semantics == SEM_INGESTION and status == STATUS_OK else None


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build_inventory(document: Any, field_map: FieldMap, include_system: bool = False) -> BuildResult:
    _shape, records = extract_records(document)
    if not records:
        raise InventoryError("input contains no table records")

    # Identity and duplicate checks run over every record, including system schemas.
    identities: List[Tuple[int, str, str]] = []
    first_seen: Dict[Tuple[str, str], Tuple[int, str, str]] = {}
    for position, record in enumerate(records, start=1):
        database = _required_name(record, field_map.database, "database", position)
        table = _required_name(record, field_map.table, "table", position)
        folded = (database.casefold(), table.casefold())
        if folded in first_seen:
            earlier_pos, earlier_db, earlier_tbl = first_seen[folded]
            kind = (
                "duplicate source table"
                if (earlier_db, earlier_tbl) == (database, table)
                else "source tables differ only by case"
            )
            raise InventoryError(
                f"{kind}: records #{earlier_pos} ({earlier_db}.{earlier_tbl}) "
                f"and #{position} ({database}.{table})"
            )
        first_seen[folded] = (position, database, table)
        identities.append((position, database, table))

    included: List[Tuple[int, str, str, Dict[str, Any]]] = []
    excluded = 0
    for (position, database, table), record in zip(identities, records):
        if not include_system and database.casefold() in DEFAULT_EXCLUDED_SCHEMAS:
            excluded += 1
        else:
            included.append((position, database, table, record))
    if not included:
        raise InventoryError(
            "no tables remain after excluding information_schema, sys and system; "
            "pass --include-system to keep them"
        )

    semantics = field_map.last_import_semantics
    rows: List[InventoryRow] = []
    warnings: List[str] = []
    last_import_found = False
    for position, database, table, record in included:
        count = _optional_count(record, field_map.record_count, "record_count", position)
        size = _optional_count(record, field_map.size_bytes, "size_bytes", position)
        if field_map.last_import_at is None:
            last = LastImport(STATUS_UNKNOWN, None, None, None)
        else:
            found, value = get_path(record, field_map.last_import_at)
            last_import_found = last_import_found or found
            last = classify_last_import(found, value, field_map.last_import_format, field_map.input_timezone)
        if last.reason is not None:
            warnings.append(f"{database}.{table} (record #{position}): last_import_at is invalid: {last.reason}")
        rows.append(
            InventoryRow(
                source_database=database,
                source_table=table,
                record_count_metadata=count,
                size_bytes_metadata=size,
                last_import_at_raw=last.raw,
                last_import_at_jst=last.jst,
                last_import_status=last.status,
                last_import_semantics=semantics,
                ingestion_at_jst=derive_ingestion(semantics, last.status, last.jst),
            )
        )

    if field_map.last_import_at is not None and not last_import_found:
        raise InventoryError(
            f"mapped last_import_at path {field_map.last_import_at!r} was not found in any "
            "included record (schema drift?)"
        )
    rows.sort(key=lambda row: (row.source_database, row.source_table))
    return BuildResult(rows=rows, excluded_system_tables=excluded, warnings=warnings)


# ---------------------------------------------------------------------------
# Supplement (normalized inventory.json from another build)
# ---------------------------------------------------------------------------

def _supplement_row(item: Dict[str, Any], position: int) -> InventoryRow:
    where = f"supplement entry #{position}"
    for label in ("source_database", "source_table"):
        if not isinstance(item[label], str) or not item[label].strip():
            raise InventoryError(f"{where}: {label} must be a non-empty string")
    for label in ("record_count_metadata", "size_bytes_metadata"):
        value = item[label]
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise InventoryError(f"{where}: {label} must be null or a non-negative integer")
    for label in ("last_import_at_raw", "last_import_at_jst", "ingestion_at_jst"):
        if item[label] is not None and not isinstance(item[label], str):
            raise InventoryError(f"{where}: {label} must be null or a string")
    status = item["last_import_status"]
    semantics = item["last_import_semantics"]
    if status not in STATUSES:
        raise InventoryError(f"{where}: last_import_status must be one of: " + ", ".join(STATUSES))
    if semantics not in SEMANTICS:
        raise InventoryError(f"{where}: last_import_semantics must be one of: " + ", ".join(SEMANTICS))
    jst = item["last_import_at_jst"]
    if (status == STATUS_OK) != (jst is not None):
        raise InventoryError(f"{where}: last_import_at_jst must be set exactly when status is ok")
    if derive_ingestion(semantics, status, jst) != item["ingestion_at_jst"]:
        raise InventoryError(f"{where}: ingestion_at_jst is inconsistent with last_import_semantics")
    return InventoryRow(**{column: item[column] for column in CSV_COLUMNS})


def load_supplement(path: str) -> List[InventoryRow]:
    document = load_json_file(path)
    if not isinstance(document, list):
        raise InventoryError("supplement must be a JSON array of normalized inventory rows (inventory.json)")
    rows: List[InventoryRow] = []
    seen: Dict[Tuple[str, str], int] = {}
    for position, item in enumerate(document, start=1):
        if not isinstance(item, dict):
            raise InventoryError(f"supplement entry #{position} is not a JSON object")
        if set(item) != set(CSV_COLUMNS):
            missing = sorted(set(CSV_COLUMNS) - set(item))
            unexpected = sorted(set(item) - set(CSV_COLUMNS))
            raise InventoryError(
                f"supplement entry #{position} has the wrong keys "
                f"(missing: {missing or 'none'}; unexpected: {unexpected or 'none'})"
            )
        row = _supplement_row(item, position)
        folded = (row.source_database.casefold(), row.source_table.casefold())
        if folded in seen:
            raise InventoryError(
                f"duplicate supplement table: entries #{seen[folded]} and #{position} "
                f"({row.source_database}.{row.source_table})"
            )
        seen[folded] = position
        rows.append(row)
    return rows


def apply_supplement(
    rows: List[InventoryRow],
    supplement: List[InventoryRow],
) -> Tuple[List[InventoryRow], SupplementStats]:
    index = {(row.source_database, row.source_table): row for row in supplement}
    base_keys = set()
    stats = SupplementStats()
    enriched: List[InventoryRow] = []
    for row in rows:
        key = (row.source_database, row.source_table)
        base_keys.add(key)
        sup = index.get(key)
        if sup is None:
            enriched.append(row)
            continue

        count = row.record_count_metadata
        if count is None and sup.record_count_metadata is not None:
            count = sup.record_count_metadata
            stats.record_count_filled += 1
        size = row.size_bytes_metadata
        if size is None and sup.size_bytes_metadata is not None:
            size = sup.size_bytes_metadata
            stats.size_bytes_filled += 1

        raw, jst, status = row.last_import_at_raw, row.last_import_at_jst, row.last_import_status
        semantics = row.last_import_semantics
        if row.last_import_status == STATUS_UNKNOWN and sup.last_import_status == STATUS_OK:
            if row.last_import_semantics not in (SEM_UNKNOWN, sup.last_import_semantics):
                raise InventoryError(
                    f"conflicting last_import_semantics for {row.source_database}.{row.source_table}: "
                    f"base {row.last_import_semantics!r} vs supplement {sup.last_import_semantics!r}"
                )
            raw, jst, status = sup.last_import_at_raw, sup.last_import_at_jst, sup.last_import_status
            if row.last_import_semantics == SEM_UNKNOWN:
                semantics = sup.last_import_semantics
            stats.last_import_filled += 1

        enriched.append(
            InventoryRow(
                source_database=row.source_database,
                source_table=row.source_table,
                record_count_metadata=count,
                size_bytes_metadata=size,
                last_import_at_raw=raw,
                last_import_at_jst=jst,
                last_import_status=status,
                last_import_semantics=semantics,
                ingestion_at_jst=derive_ingestion(semantics, status, jst),
            )
        )
    stats.unmatched_rows_ignored = len(index) - len(index.keys() & base_keys)
    return enriched, stats


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def neutralize_formula(text: str) -> str:
    """Prefix an apostrophe when a spreadsheet would read the cell as a formula."""
    if text[:1] in ("\t", "\r", "\n"):
        return "'" + text
    if text.lstrip(" \t\r\n")[:1] in _FORMULA_LEADERS:
        return "'" + text
    return text


def csv_cell(value: Any) -> str:
    if value is None:
        return ""
    return neutralize_formula(str(value))


def require_new_output_dir(output_dir: Any) -> Path:
    target = Path(output_dir)
    if os.path.lexists(target):
        raise InventoryError(f"output directory already exists: {target} (choose a new path; nothing was written)")
    if not target.parent.is_dir():
        raise InventoryError(f"parent directory does not exist: {target.parent}")
    return target


def _remove_partial_output(target: Path, created: List[Path]) -> None:
    for path in created:
        try:
            path.unlink()
        except OSError:
            pass
    try:
        os.rmdir(target)
    except OSError:
        pass


def write_outputs(rows: List[InventoryRow], output_dir: Any) -> Tuple[Path, Path]:
    target = require_new_output_dir(output_dir)
    try:
        os.mkdir(target)
    except FileExistsError as exc:
        raise InventoryError(f"output directory already exists: {target}") from exc

    csv_path = target / CSV_NAME
    json_path = target / JSON_NAME
    created: List[Path] = []
    try:
        with open(csv_path, "x", encoding="utf-8-sig", newline="") as fh:
            created.append(csv_path)
            writer = csv.writer(fh, quoting=csv.QUOTE_ALL, lineterminator="\n")
            writer.writerow(CSV_COLUMNS)
            for row in rows:
                writer.writerow([csv_cell(getattr(row, column)) for column in CSV_COLUMNS])
        with open(json_path, "x", encoding="utf-8", newline="\n") as fh:
            created.append(json_path)
            fh.write(json.dumps([asdict(row) for row in rows], ensure_ascii=False, indent=2) + "\n")
    except UnicodeEncodeError as exc:
        _remove_partial_output(target, created)
        raise InventoryError("an input value cannot be encoded as UTF-8 (lone surrogate?)") from exc
    except BaseException:
        _remove_partial_output(target, created)
        raise
    return csv_path, json_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _cmd_inspect(args: argparse.Namespace) -> int:
    report = inspect_document(load_json_file(args.input))
    print(json.dumps(report, indent=2))
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    target = require_new_output_dir(args.output_dir)
    field_map = parse_field_map(load_json_file(args.field_map))
    result = build_inventory(load_json_file(args.input), field_map, include_system=args.include_system)
    rows = result.rows

    supplement_summary = None
    if args.supplement:
        supplement = load_supplement(args.supplement)
        rows, stats = apply_supplement(rows, supplement)
        supplement_summary = {"file_entries": len(supplement), **vars(stats)}

    write_outputs(rows, target)
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)

    status_counts = {status: sum(1 for row in rows if row.last_import_status == status) for status in STATUSES}
    summary = {
        "output_dir": str(target),
        "files": [CSV_NAME, JSON_NAME],
        "tables": len(rows),
        "excluded_system_tables": result.excluded_system_tables,
        "last_import_status": status_counts,
        "note": "counts and sizes are approximate metadata; last_import meaning is set by last_import_semantics",
    }
    if supplement_summary is not None:
        summary["supplement"] = supplement_summary
    print(json.dumps(summary, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Normalize TD table metadata into inventory.csv and inventory.json. "
            "last_import_at is the mapped 'last import' value; its meaning is declared by "
            "last_import_semantics (default unknown). It is not assumed to be ingestion time."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="print field names, types and presence counts (no values)")
    p_inspect.add_argument("--input", required=True, metavar="FILE", help="metadata JSON file")

    p_build = sub.add_parser("build", help="write inventory.csv and inventory.json into a new directory")
    p_build.add_argument("--input", required=True, metavar="FILE", help="metadata JSON file")
    p_build.add_argument(
        "--field-map", required=True, metavar="FILE",
        help="JSON field map; see the module docstring for keys",
    )
    p_build.add_argument("--output-dir", required=True, metavar="NEWDIR", help="must not exist")
    p_build.add_argument(
        "--include-system", action="store_true",
        help="keep information_schema, sys and system rows (excluded by default)",
    )
    p_build.add_argument(
        "--supplement", metavar="FILE", default=None,
        help="optional normalized inventory.json from another build; fills only null counts "
             "and unknown last-import fields, matched by exact database and table name",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "inspect":
            return _cmd_inspect(args)
        return _cmd_build(args)
    except InventoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    sys.exit(main())
