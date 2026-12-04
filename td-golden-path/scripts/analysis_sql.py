#!/usr/bin/env python3
"""Contracts and a strict renderer for the common analytical SQL templates.

Production compilation may use its own renderer. This helper is stdlib-only;
local SQL execution/transpilation is confined to tests. SQL is NOT TD-verified.
Sequence JSON is an array of ordered {time, products_utf8_hex, order_known}
steps. Hex is reversible UTF-8, avoids Hive JSON escaping/version dependencies,
and does not anonymize product keys. A step with several products is a tie,
not a fabricated sequence. Consecutive identical groups are collapsed only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Mapping

# (template relative to queries/, per-run stage suffix, TD engine)
ANALYSIS_STAGES = (
    ("marts/session_events.sql", "sessions", "hive"),
    ("marts/order_history.sql", "history", "hive"),
    ("marts/order_links.sql", "links", "hive"),
    ("marts/order_paths.sql", "paths", "hive"),
    ("marts/order_views.sql", "views", "hive"),
    ("aggregate/summary.sql", "summary", "presto"),
    ("aggregate/pairs.sql", "pairs", "presto"),
    ("qa/release.sql", "qa_release", "presto"),
)

OUTPUT_SCHEMAS = {
    "paths": (
        ("time", "BIGINT"), ("run_id", "STRING"), ("order_key", "STRING"),
        ("window_days", "BIGINT"), ("purchase_time", "BIGINT"), ("customer_key", "STRING"),
        ("order_key_quality", "STRING"), ("purchase_source", "STRING"),
        ("order_amount", "DECIMAL(18,2)"), ("currency", "STRING"),
        ("purchase_completeness", "STRING"), ("customer_status", "STRING"),
        ("observed_order_index", "BIGINT"), ("order_index", "BIGINT"),
        ("history_complete_before_order", "BOOLEAN"), ("link_method", "STRING"),
        ("identity_ambiguous", "BOOLEAN"), ("web_linked", "BOOLEAN"),
        ("linked_event_count", "BIGINT"), ("entry_session", "STRING"),
        ("landing_path", "STRING"), ("channel", "STRING"), ("source", "STRING"),
        ("medium", "STRING"), ("campaign", "STRING"), ("entry_before_window", "BOOLEAN"),
        ("session_left_censored", "BOOLEAN"), ("interest_product_key", "STRING"),
        ("interest_basis", "STRING"), ("interest_tie", "BOOLEAN"),
        ("distinct_view_products", "BIGINT"), ("browse_type", "STRING"),
        ("purchase_product_count", "BIGINT"), ("purchase_outcome", "STRING"),
        ("unclassified_reason", "STRING"), ("view_product_sequence_json", "STRING"),
        ("sequence_steps", "BIGINT"), ("sequence_has_ties", "BOOLEAN"),
    ),
    "views": (
        ("time", "BIGINT"), ("run_id", "STRING"), ("order_key", "STRING"),
        ("window_days", "BIGINT"), ("product_key", "STRING"), ("first_view_time", "BIGINT"),
        ("last_view_time", "BIGINT"), ("view_count", "BIGINT"), ("first_order_known", "BOOLEAN"),
    ),
    "summary": (
        ("time", "BIGINT"), ("run_id", "STRING"), ("window_days", "BIGINT"),
        ("channel", "STRING"), ("customer_status", "STRING"), ("interest_key", "STRING"),
        ("purchase_outcome", "STRING"), ("browse_type", "STRING"), ("currency", "STRING"),
        ("order_count", "BIGINT"), ("order_amount_sum", "DECIMAL(38,2)"),
        ("amount_known_count", "BIGINT"), ("unique_customers", "BIGINT"),
    ),
    "pairs": (
        ("time", "BIGINT"), ("run_id", "STRING"), ("pair_type", "STRING"),
        ("window_days", "BIGINT"), ("channel", "STRING"), ("customer_status", "STRING"),
        ("product_a", "STRING"), ("product_b", "STRING"), ("joint_orders", "BIGINT"),
        ("antecedent_orders", "BIGINT"), ("consequent_orders", "BIGINT"),
        ("universe_orders", "BIGINT"), ("support", "DOUBLE"), ("confidence", "DOUBLE"),
        ("reverse_confidence", "DOUBLE"), ("lift", "DOUBLE"), ("low_support", "BOOLEAN"),
    ),
    "qa_release": (
        ("time", "BIGINT"), ("run_id", "STRING"), ("check_id", "STRING"),
        ("scope", "STRING"), ("severity", "STRING"), ("actual", "DOUBLE"),
        ("expected", "DOUBLE"), ("status", "STRING"), ("message", "STRING"),
    ),
    "publish": (
        ("time", "BIGINT"), ("run_id", "STRING"), ("state_sequence", "BIGINT"),
        ("status", "STRING"), ("logical_session", "STRING"), ("data_end", "BIGINT"),
        ("config_digest", "STRING"), ("source_snapshot", "STRING"), ("schema_version", "BIGINT"),
        ("publish_requested", "BOOLEAN"), ("message", "STRING"),
    ),
}

_TOKEN = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def render_template(path: str | Path, values: Mapping[str, object]) -> str:
    """Replace only simple named tokens, failing closed for missing values.

    Values are already SQL expressions/quoted literals/validated identifiers;
    this is not an SQL escaping API. In particular RUN_ID is SQL-quoted.
    """
    text = Path(path).read_text(encoding="utf-8")
    missing = sorted(set(_TOKEN.findall(text)) - values.keys())
    if missing:
        raise ValueError("Missing SQL template values: " + ", ".join(missing))
    rendered = _TOKEN.sub(lambda match: str(values[match.group(1)]), text)
    if "{{" in rendered or "}}" in rendered:
        raise ValueError("Unresolved or malformed SQL template expression")
    return rendered


def build_analysis_values(config: dict) -> dict:
    """Build SQL-ready tokens; runtime dates are numeric Digdag epoch exports.

    Required runtime exports (all fixed for the complete run):
    session_id: Digdag's decimal built-in identifier (safe table suffix).
    session_date: YYYY-MM-DD logical date in project.timezone.
    analysis_start / analysis_end: unquoted integer UTC epoch seconds.
    config_digest: lowercase hexadecimal configuration digest.
    source_snapshot: stable, SQL-literal-safe snapshot identifier (no quotes or
    backslashes); compiler must validate/escape it before runtime interpolation.

    WINDOW_VALUES and LOOKBACK_MAX are compile-time literals. WEB_SCAN_START is
    derived from analysis_start minus maximum lookback and session context.
    The old *_id_match_confirmed flags remain accepted aliases of member_link /
    order_link so the existing project example and config contract stay usable.
    """
    def required(path):
        current = config
        for part in path.split('.'):
            if not isinstance(current, dict) or part not in current:
                raise ValueError('Missing config key: ' + path)
            current = current[part]
        return current

    def integer(path, minimum=1):
        value = required(path)
        if type(value) is not int or value < minimum:
            raise ValueError(path + ' must be an integer >= ' + str(minimum))
        return value

    def boolean(path, alias=None):
        try:
            value = required(path)
        except ValueError:
            if alias is None:
                raise
            value = required(alias)
        if type(value) is not bool:
            raise ValueError(path + ' must be a boolean')
        return 'true' if value else 'false'

    def identifier(path):
        value = required(path)
        if not isinstance(value, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', value):
            raise ValueError(path + ' must be a lowercase TD identifier')
        return value

    ndb = identifier('project.normalization_database')
    mdb = identifier('project.mart_database')
    windows = required('run.lookback_days')
    if (not isinstance(windows, list) or not windows
            or any(type(value) is not int or value <= 0 for value in windows)
            or len(set(windows)) != len(windows)):
        raise ValueError('run.lookback_days must contain unique positive integers')
    # analysis_days controls the workflow-exported analysis_start; still require
    # it here rather than silently manufacturing a default report horizon.
    integer('run.analysis_days')
    context = integer('run.session_context_days', minimum=0)
    timezone = required('project.timezone')
    if not isinstance(timezone, str) or not timezone:
        raise ValueError('project.timezone must be a nonempty string')
    timezone = {'Asia/Tokyo': 'JST', 'Etc/UTC': 'UTC'}.get(timezone, timezone)
    return {
        'NDB': ndb, 'MDB': mdb, 'STAGE': mdb + '.gp_s_${session_id}_',
        'RUN_ID': "'${session_id}'", 'END': 'CAST(${analysis_end} AS BIGINT)',
        'ANALYSIS_START': 'CAST(${analysis_start} AS BIGINT)',
        'WEB_SCAN_START': '(CAST(${analysis_start} AS BIGINT) - ' + str((max(windows) + context) * 86400) + ')',
        'WINDOW_VALUES': ' UNION ALL '.join('SELECT CAST(' + str(value) + ' AS BIGINT) AS window_days' for value in windows),
        'LOOKBACK_MAX': str(max(windows)),
        'SESSION_TIMEOUT': str(integer('identity.session_timeout_seconds')),
        'LIFETIME_HISTORY': boolean('history.lifetime_purchase_history_confirmed'),
        'MEMBER_LINK': boolean('identity.member_link', 'identity.member_id_match_confirmed'),
        'ORDER_LINK': boolean('identity.order_link', 'identity.order_id_match_confirmed'),
        'SESSION_ENRICH': boolean('identity.same_session_unique_enrichment'),
        'MIN_SUPPORT': str(integer('qa.minimum_pair_orders')),
        'CONFIG_DIGEST': "'${config_digest}'", 'PUBLISH': boolean('run.publish'),
        'TIMEZONE': "'" + timezone.replace("'", "''") + "'",
        'LOGICAL_SESSION': "'${session_date}'", 'SOURCE_SNAPSHOT': "'${source_snapshot}'",
    }


def decode_sequence(value: str) -> list[dict]:
    """Decode sequence keys without turning a tied group into ordered arrows."""
    result = []
    for step in json.loads(value):
        result.append({
            "time": step["time"],
            "products": [bytes.fromhex(key).decode("utf-8") for key in step["products_utf8_hex"]],
            "order_known": step["order_known"],
        })
    return result
