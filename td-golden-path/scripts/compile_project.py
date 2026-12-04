#!/usr/bin/env python3
"""Compile a confirmed project.json into a generated Digdag project (offline).

Reads config/project.json, validates it, renders the SQL templates, generates the
QA/replace/release SQL, and writes a .dig plus params.yml and tdx.json (workflow_project
only, no profile or site). It never contacts TD, never pushes and never schedules.
Generated SQL is NOT verified against a TD engine; see VALIDATION.md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import analysis_sql as asql  # noqa: E402
import project_config as pc  # noqa: E402

TEMPLATES = ROOT / "templates/project/queries"
PLAN = ROOT / "templates/project/workflow.plan.json"
SQL_TZ = {"Asia/Tokyo": "JST"}
STAGE_PREFIX = "gp_s_${session_id}_"
_TOKEN = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def _lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _or_null(value, null_sql="CAST(NULL AS STRING)"):
    return value if value not in (None, "") else null_sql


def build_values(config: dict) -> dict:
    """Token values for the normalization templates (SQL-ready strings)."""
    project, web, purchase = config["project"], config["web"], config["purchase"]
    purchase_join = config["source_mode"] == "purchase_join"
    order_ns = purchase["order_namespace"] if purchase_join else web["cv"]["order_namespace"]
    tz = SQL_TZ.get(project["timezone"], project["timezone"])
    internal = [_lit(h) for h in web["internal_hosts"]]
    excluded = [_lit(h) for h in web.get("excluded_referrer_hosts", [])] or ["'__none__'"]
    if web.get("product_id_expr"):
        product_sql = f"CAST(({web['product_id_expr']}) AS STRING)"
    elif web.get("product_path_capture_regex"):
        product_sql = (f"NULLIF(regexp_extract(parse_url(CAST({web['url_expr']} AS STRING), 'PATH'), "
                       f"{_lit(web['product_path_capture_regex'])}, 1), '')")
    else:
        product_sql = "CAST(NULL AS STRING)"
    agg = config.get("purchase", {}).get("order_amount_policy")
    amount_agg = {
        "sum_line_amount": "SUM(l.line_amount)",
        "header_amount": "MAX(l.order_amount)",
        "repeated_order_total": "MAX(l.order_amount)",
        "unavailable": "CAST(NULL AS DECIMAL(18,2))",
    }.get(agg, "CAST(NULL AS DECIMAL(18,2))")
    return {
        "NDB": project["normalization_database"],
        "MDB": project["mart_database"],
        "TZ": tz,
        "WEB_TABLE": web["table"],
        "WEB_NAMESPACE": web["namespace"],
        "WEB_EVENT_TIME_EXPR": web["event_time_expr"],
        "WEB_EVENT_ID_EXPR": web["event_id_expr"],
        "WEB_BROWSER_EXPR": web["browser_id_expr"],
        "WEB_CUSTOMER_EXPR": _or_null(web.get("member_id_expr")),
        "WEB_SESSION_EXPR": _or_null(web.get("session_id_expr")),
        "WEB_URL_EXPR": web["url_expr"],
        "WEB_REFERRER_EXPR": _or_null(web.get("referrer_expr")),
        "WEB_VALID_CONDITION_SQL": web["valid_condition"],
        "PAGEVIEW_CONDITION_SQL": web["pageview_condition"],
        "CV_CONDITION_SQL": web["cv"]["condition"],
        "CV_ORDER_ID_SQL": web["cv"]["order_id_expr"],
        "PRODUCT_KEY_SQL": product_sql,
        "CATEGORY_KEY_SQL": _or_null(web.get("category_id_expr")),
        "INTERNAL_HOSTS_SQL": ", ".join(internal),
        "EXCLUDED_REFERRER_HOSTS_SQL": ", ".join(excluded),
        "CHANNEL_RULE_VERSION": "v1-utm-gclid-referrer",
        "ORDER_NAMESPACE": order_ns,
        "PURCHASE_TABLE": purchase.get("table") or "__NOT_USED__",
        "PURCHASE_TIME_EXPR": purchase.get("purchase_time_expr") or "NULL",
        "PURCHASE_ORDER_ID_EXPR": purchase.get("order_id_expr") or "NULL",
        "PURCHASE_LINE_ID_EXPR": purchase.get("line_id_expr") or "NULL",
        "PURCHASE_CUSTOMER_EXPR": _or_null(purchase.get("customer_id_expr")),
        "PURCHASE_PRODUCT_EXPR": purchase.get("product_id_expr") or "NULL",
        "PURCHASE_QUANTITY_SQL": purchase.get("quantity_expr") or "1",
        "PURCHASE_LINE_AMOUNT_SQL": _or_null(purchase.get("line_amount_expr"), "CAST(NULL AS DECIMAL(18,2))"),
        "PURCHASE_ORDER_AMOUNT_SQL": _or_null(purchase.get("order_amount_expr"), "CAST(NULL AS DECIMAL(18,2))"),
        "PURCHASE_VALID_LINE_SQL": purchase.get("valid_line_condition") or "TRUE",
        "PURCHASE_VALID_ORDER_SQL": purchase.get("valid_order_condition") or "TRUE",
        "CURRENCY": purchase.get("currency") or "JPY",
        "ORDER_AMOUNT_AGG_SQL": amount_agg,
        "HISTORY_COMPLETE_SQL": "TRUE" if config["history"]["lifetime_purchase_history_confirmed"] else "FALSE",
    }


def _check(check_id, scope, actual_sql, severity="hard", expected=0):
    return (
        "SELECT CAST(TO_UNIXTIME(current_timestamp) AS BIGINT) AS time, "
        "'${session_id}' AS run_id, "
        f"'{check_id}' AS check_id, '{scope}' AS scope, '{severity}' AS severity, "
        f"CAST(v.actual AS DOUBLE) AS actual, CAST({expected} AS DOUBLE) AS expected, "
        f"CASE WHEN v.actual = {expected} THEN 'pass' ELSE 'fail' END AS status, "
        f"'{check_id}' AS message FROM ({actual_sql}) v"
    )


def _union(parts: list[str]) -> str:
    return "\nUNION ALL\n".join(parts)


def stage_qa_sql(config: dict, values: dict) -> str:
    s = values["STAGE"]
    checks = [
        _check("web_event_key_null", "web_events", f"SELECT COUNT(*) AS actual FROM {s}web_events WHERE event_key IS NULL"),
        _check("web_event_key_duplicate", "web_events", f"SELECT COUNT(*) - COUNT(DISTINCT event_key) AS actual FROM {s}web_events"),
        _check("web_time_null", "web_events", f"SELECT COUNT(*) AS actual FROM {s}web_events WHERE time IS NULL"),
        _check("web_cv_without_order_id", "web_events",
               f"SELECT COUNT(*) AS actual FROM {s}web_events WHERE event_kind = 'purchase_signal' AND web_order_key IS NULL"),
        _check("orders_key_duplicate", "orders", f"SELECT COUNT(*) - COUNT(DISTINCT order_key) AS actual FROM {s}orders"),
        _check("orders_time_null", "orders", f"SELECT COUNT(*) AS actual FROM {s}orders WHERE time IS NULL"),
        _check("items_key_duplicate", "order_items",
               f"SELECT COUNT(*) AS actual FROM (SELECT order_key, line_key FROM {s}order_items GROUP BY order_key, line_key HAVING COUNT(*) > 1) q"),
        _check("items_orphan_order", "order_items",
               f"SELECT COUNT(*) AS actual FROM {s}order_items i LEFT JOIN {s}orders o ON i.order_key = o.order_key "
               f"WHERE i.order_key IS NOT NULL AND o.order_key IS NULL"),
        _check("items_unmapped_product", "order_items",
               f"SELECT COUNT(*) AS actual FROM {s}order_items WHERE product_key IS NULL", severity="warning"),
    ]
    if config["source_mode"] == "purchase_join":
        checks += [
            _check("lines_key_duplicate", "lines",
                   f"SELECT COUNT(*) AS actual FROM (SELECT line_key FROM {s}lines GROUP BY line_key HAVING COUNT(*) > 1) q"),
            _check("lines_order_missing_for_valid", "lines",
                   f"SELECT COUNT(*) AS actual FROM {s}lines WHERE order_key IS NULL"),
        ]
        if config["purchase"]["order_amount_policy"] == "repeated_order_total":
            checks.append(_check("repeated_order_amount_mismatch", "lines",
                                 f"SELECT COUNT(*) AS actual FROM (SELECT order_key FROM {s}lines GROUP BY order_key "
                                 f"HAVING MIN(order_amount) <> MAX(order_amount)) q"))
    return _union(checks)


def normalized_qa_sql(config: dict, values: dict) -> str:
    s, n, tz = values["STAGE"], values["NDB"], values["TZ"]
    window = "TD_TIME_RANGE(time, '${replace_start}', '${replace_end}', '" + tz + "')"
    pairs = [("web_rows_diff", "web_events", "gp_web_events")]
    pairs.append(("orders_rows_diff", "orders", "gp_orders"))
    pairs.append(("items_rows_diff", "order_items", "gp_order_items"))
    checks = []
    for check_id, stage_name, table in pairs:
        checks.append(_check(
            check_id, stage_name,
            f"SELECT (SELECT COUNT(*) FROM {n}.{table} WHERE {window}) - (SELECT COUNT(*) FROM {s}{stage_name}) AS actual"))
    return _union(checks)


def gate_sql(table: str, values: dict) -> str:
    return (f"SELECT COUNT(*) AS hard_fail_count FROM {table} "
            "WHERE severity = 'hard' AND status <> 'pass'")


def replace_delete_sql(target: str, values: dict) -> str:
    return (f"DELETE FROM {values['NDB']}.{target} "
            f"WHERE TD_TIME_RANGE(time, '${{replace_start}}', '${{replace_end}}', '{values['TZ']}')")


def release_delete_sql(target: str, values: dict) -> str:
    return f"DELETE FROM {values['MDB']}.{target} WHERE run_id = '${{session_id}}'"


def release_copy_sql(source_suffix: str, columns: list[str], values: dict) -> str:
    cols = ",\n  ".join(columns)
    return f"SELECT\n  {cols}\nFROM {values['STAGE']}{source_suffix}"


def _insert_sql(source_suffix: str, values: dict) -> str:
    return f"SELECT * FROM {values['STAGE']}{source_suffix}"


def _resolve_by_mode(sql_key: str, config: dict) -> str:
    purchase_join = config["source_mode"] == "purchase_join"
    if sql_key == "normalize/orders_by_mode.sql":
        return "normalize/orders_purchase.sql" if purchase_join else "normalize/orders_web.sql"
    if sql_key == "normalize/items_by_mode.sql":
        return "normalize/items_purchase.sql" if purchase_join else "normalize/items_web.sql"
    return sql_key


def render_template(relative: str, values: dict) -> str:
    text = (TEMPLATES / relative).read_text(encoding="utf-8")
    missing = sorted(set(_TOKEN.findall(text)) - values.keys())
    if missing:
        raise ValueError(f"{relative}: missing values {', '.join(missing)}")
    rendered = _TOKEN.sub(lambda m: str(values[m.group(1)]), text)
    if "{{" in rendered or "}}" in rendered:
        raise ValueError(f"{relative}: unresolved token")
    return rendered


def _mode_applies(task: dict, config: dict) -> bool:
    when = task.get("when")
    return when is None or when == config["source_mode"]


def _epoch_jst(day: str, tz: str) -> int:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=ZoneInfo(tz)).timestamp())


def _dig_mode_vars(config: dict) -> dict:
    """Digdag _export values for the replacement window and the analysis window."""
    run, tz = config["run"], config["project"]["timezone"]
    if run["mode"] == "daily":
        return {
            "replace_start": "${moment(session_time).subtract(" + str(run["refresh_days"]) + ", 'days').format('YYYY-MM-DD')}",
            "replace_end": "${moment(session_time).format('YYYY-MM-DD')}",
            "analysis_start": "${moment(session_time).startOf('day').subtract(" + str(run["analysis_days"]) + ", 'days').unix()}",
            "analysis_end": "${moment(session_time).startOf('day').unix()}",
        }
    if not run.get("rebuild_start") or not run.get("rebuild_end"):
        raise ValueError("initial/rebuild requires run.rebuild_start and run.rebuild_end")
    return {
        "replace_start": run["rebuild_start"],
        "replace_end": run["rebuild_end"],
        "analysis_start": _epoch_jst(run["rebuild_start"], tz),
        "analysis_end": _epoch_jst(run["rebuild_end"], tz),
    }


def compile_project(config: dict, out: Path) -> dict:
    errors = pc.validate(config)
    if errors:
        raise ValueError("\n".join(errors))
    values = build_values(config)
    analysis = asql.build_analysis_values(config)
    conflicts = sorted(k for k in analysis if k in values and values[k] != analysis[k])
    if conflicts:
        raise ValueError(f"analysis token collision: {conflicts}")
    values.update(analysis)
    values["STAGE"] = f"{config['project']['mart_database']}.{STAGE_PREFIX}"

    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "queries/generated").mkdir(parents=True, exist_ok=True)
    (out / "config").mkdir(parents=True, exist_ok=True)
    tables = {"gp_web_events", "gp_orders", "gp_order_items", "gp_order_paths", "gp_order_views",
              "gp_summary", "gp_pairs", "gp_qa", "gp_runs"}
    stage_sql = {
        "qa_stage": stage_qa_sql(config, values),
        "qa_normalized": normalized_qa_sql(config, values),
    }
    release_map = {
        "gp_order_paths": ("paths", "order_paths"),
        "gp_order_views": ("views", "order_views"),
        "gp_summary": ("summary", "summary"),
        "gp_pairs": ("pairs", "pairs"),
        "gp_qa": ("qa_release", "qa"),
    }
    mode_vars = _dig_mode_vars(config)
    lines = [
        "# GENERATED by scripts/compile_project.py from config/project.json. Do not hand-edit.",
        "# Not verified against a TD engine. Deploy and run only after the approval steps in VALIDATION.md.",
        f"timezone: {config['project']['timezone']}",
        "",
        "!include : config/params.yml",
        "",
        "_export:",
        "  td:",
        f"    database: {values['MDB']}",
        "    engine: presto",
        f"  replace_start: \"{mode_vars['replace_start']}\"",
        f"  replace_end: \"{mode_vars['replace_end']}\"",
        f"  analysis_start: {mode_vars['analysis_start']}",
        f"  analysis_end: {mode_vars['analysis_end']}",
        f"  config_digest: \"{pc.config_digest(config)}\"",
        f"  source_snapshot: \"run_${{session_id}}\"",
        "",
    ]
    task_count = 0
    for task in plan["tasks"]:
        if not _mode_applies(task, config):
            continue
        task_count += 1
        name = task["id"]
        kind = task["kind"]
        engine = task.get("engine", "presto")
        db = values["NDB"] if task.get("database") == "ndb" else values["MDB"]
        block: list[str] = [f"+{name}:"]
        if kind == "echo":
            block += [f"  echo>: \"{name} session=${{session_id}} window=${{replace_start}}..${{replace_end}}\""]
        elif kind == "ddl":
            block += ["  td_ddl>:", f"  create_tables: [{', '.join(repr(t) for t in task['tables'])}]".replace("'", '"'),
                      f"  database: {db}"]
        elif kind == "create":
            suffix = task["output"]
            sql_key = _resolve_by_mode(task["sql"], config)
            if sql_key.endswith(".generated"):
                body = stage_sql[suffix]
                target_file = f"queries/generated/{name}.sql"
                (out / target_file).write_text(body + "\n", encoding="utf-8")
            else:
                target_file = f"queries/{sql_key}"
                body = render_template(sql_key, values)
                dest = out / "queries" / Path(sql_key).name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(body, encoding="utf-8")
                target_file = f"queries/{Path(sql_key).name}"
            block += [f"  td>: {target_file}", f"  engine: {engine}", f"  database: {values['MDB']}",
                      f"  create_table: {STAGE_PREFIX}{suffix}"]
        elif kind == "gate":
            table_suffix = task["qa_table"]
            gate_file = f"queries/generated/{name}.sql"
            table_ref = f"{values['STAGE']}{table_suffix}"
            if table_suffix == "qa_release":
                table_ref = f"{values['STAGE']}qa_release"
            (out / gate_file).write_text(gate_sql(table_ref, values) + "\n", encoding="utf-8")
            block += [f"  td>: {gate_file}", f"  engine: {engine}", f"  database: {values['MDB']}",
                      "  store_last_results: true",
                      f"+{name}_stop:", "  if>: ${td.last_results.hard_fail_count > 0}", "  _do:",
                      f"    +fail:", f"      fail>: \"hard QA failure at {name}; stopped before the next write\""]
        elif kind == "delete":
            target = task["target"]
            file_name = f"queries/generated/{name}.sql"
            (out / file_name).write_text(replace_delete_sql(target, values) + "\n", encoding="utf-8")
            block += [f"  td>: {file_name}", f"  engine: {engine}", f"  database: {db}"]
        elif kind == "insert":
            target = task["target"]
            file_name = f"queries/generated/{name}.sql"
            (out / file_name).write_text(_insert_sql(task["source"], values) + "\n", encoding="utf-8")
            block += [f"  td>: {file_name}", f"  engine: {engine}", f"  database: {db}",
                      f"  insert_into: {target}"]
        elif kind == "release_delete":
            file_name = f"queries/generated/{name}.sql"
            (out / file_name).write_text(release_delete_sql(task["target"], values) + "\n", encoding="utf-8")
            block += [f"  td>: {file_name}", f"  engine: {engine}", f"  database: {db}"]
        elif kind == "release_insert":
            file_name = f"queries/generated/{name}.sql"
            source = task["source"]
            columns = [c for c, _ in asql.OUTPUT_SCHEMAS[release_map[task["target"]][0]]]
            (out / file_name).write_text(release_copy_sql(source, columns, values) + "\n", encoding="utf-8")
            block += [f"  td>: {file_name}", f"  engine: {engine}", f"  database: {db}",
                      f"  insert_into: {task['target']}"]
        elif kind == "publish":
            body = render_template(task["sql"], values)
            file_name = "queries/publish.sql"
            (out / file_name).parent.mkdir(parents=True, exist_ok=True)
            (out / file_name).write_text(body, encoding="utf-8")
            block += [f"  td>: {file_name}", f"  engine: {engine}", f"  database: {db}",
                      f"  insert_into: {task['target']}"]
        else:
            raise ValueError(f"unknown task kind {kind}")
        lines += block + [""]
    dig_path = out / "golden_path.dig"
    dig_path.write_text("\n".join(lines), encoding="utf-8")

    # Keep no profile/site: only the workflow project pointer.
    (out / "tdx.json").write_text(json.dumps({"workflow_project": "golden_path"}, indent=2) + "\n", encoding="utf-8")
    params = {
        "ndb": values["NDB"], "mdb": values["MDB"], "tz": config["project"]["timezone"],
        "source_mode": config["source_mode"], "schema_version": config["schema_version"],
        "config_digest": pc.config_digest(config), "publish": bool(config["run"]["publish"]),
    }
    (out / "config/params.yml").write_text(json.dumps(params, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Static handoff instructions only: never execute tests, collect logs or send reports here.
    # Actual customer results stay under reports/acceptance/, outside these regenerable docs.
    docs = out / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    for name in ("STUDIO_TEST_REQUEST.md", "TEST_REPORT.template.md", "TEST_SUMMARY.example.json"):
        text = (ROOT / "templates/project/docs" / name).read_text(encoding="utf-8")
        (docs / name).write_text(text, encoding="utf-8")
    guide = (ROOT / "references/studio-testing.md").read_text(encoding="utf-8")
    (docs / "STUDIO_TEST_GUIDE.md").write_text(guide, encoding="utf-8")
    return {"tasks": task_count, "dig": str(dig_path), "digest": params["config_digest"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    try:
        result = compile_project(config, args.out)
    except ValueError as error:
        print("FAIL:\n" + str(error))
        return 1
    print(f"Generated {result['tasks']} tasks; digest {result['digest'][:12]}; NOT deployed, NOT executed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
