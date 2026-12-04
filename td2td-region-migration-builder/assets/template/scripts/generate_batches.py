#!/usr/bin/env python3
"""Generate independent, conservatively bounded TD migration workflows. No network I/O."""
import argparse
import hashlib
from datetime import datetime
import json
# All task estimates use integer arithmetic.
import re
import shutil
import sys
from pathlib import Path

TASK_LIMIT = 1000
SAFE_BUDGET = 900
FIXED_TASK_ALLOWANCE = 100
TASKS_PER_TABLE_ALLOWANCE = 24
DEFAULT_BATCH_SIZE = 25
MAX_BATCH_SIZE = (SAFE_BUDGET - FIXED_TASK_ALLOWANCE) // TASKS_PER_TABLE_ALLOWANCE
IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]{0,254}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")

WORKFLOW = '''# Independent session: do not call every batch from a parent workflow.
timezone: Asia/Tokyo

_export:
  migration:
    !include : config/common.yml
  batch:
    !include : config/batches/{batch_id}.yml

+approval_guard:
  if>: ${{!migration.transfer_enabled || !migration.source_frozen_confirmed || !migration.destination_empty_confirmed || !migration.connector_destination_confirmed || migration.source_region != 'us01' || migration.destination_region != 'jp01'}}
  _do:
    fail>: "Transfer is disabled or prerequisites are unconfirmed. Review config/common.yml and the approved scope."

+show_batch:
  echo>: "migration=${{migration.migration_id}} batch=${{batch.batch_id}} tables=${{batch.targets.length}} connection=${{migration.result_connection}} source=${{migration.source_account_id}}/us01 destination=${{migration.destination_account_id}}/jp01"

+initialize_log:
  td>: queries/initialize_log.sql
  engine: hive
  database: ${{migration.log_database}}
  insert_into: td2td_result_log
  job_retry: 0

+tables:
  for_each>:
    target: ${{batch.targets}}
  _do:
    +migrate_table:
      call>: tasks/migrate_table.dig
'''

TABLE_TASKS = '''# Internal subworkflow. Do not run directly; target is supplied by a batch.
+read_state:
  td>: queries/read_state.sql
  engine: hive
  database: ${migration.log_database}
  store_last_results: true
  job_retry: 0

+route:
  if>: ${td.last_results.success_count > 0}
  _do:
    +skip_completed:
      echo>: "SKIP completed ${target.source_database}.${target.source_table} -> ${target.destination_database}.${target.destination_table}"
  _else_do:
    +unresolved_guard:
      if>: ${td.last_results.started_count > 0}
      _do:
        fail>: "STARTED without success: do NOT resend. Reconcile the destination and job history using the recovery runbook."

    +write_started:
      td>: queries/write_started.sql
      engine: hive
      database: ${migration.log_database}
      insert_into: td2td_result_log
      job_retry: 0

    +send_data:
      td>: queries/send_data.sql
      engine: hive
      database: ${target.source_database}
      result_connection: ${migration.result_connection}
      result_settings:
        user_database_name: ${target.destination_database}
        user_table_name: ${target.destination_table}
        mode: append
      job_retry: 0

    +write_success:
      td>: queries/write_success.sql
      engine: hive
      database: ${migration.log_database}
      insert_into: td2td_result_log
      job_retry: 0

    +verify_success:
      td>: queries/verify_success.sql
      engine: hive
      database: ${migration.log_database}
      store_last_results: true
      job_retry: 0

    +completion_guard:
      if>: ${td.last_results.success_count < 1}
      _do:
        fail>: "No count-matched completion checkpoint is visible. Stop and reconcile; do NOT resend."
'''

SHARED_FILES = (
    "tasks/migrate_table.dig",
    "queries/initialize_log.sql", "queries/read_state.sql",
    "queries/write_started.sql", "queries/send_data.sql", "queries/write_success.sql", "queries/verify_success.sql",
    "queries/discovery/metadata_probe.sql", "queries/discovery/tables.sql",
    "queries/discovery/columns.sql", "queries/reports/progress.sql",
    "README.md", "QA.md", "references/recovery.md", "references/metadata.md", "references/sources.md",
    "scripts/generate_batches.py", "scripts/build_inventory.py", "scripts/check_yaml.rb",
    "tests/test_generate_batches.py", "tests/test_inventory.py",
    "config/plan.example.json", "config/metadata_fields.example.json",
)


def check_token(value, label, pattern=TOKEN):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{label}: unsupported identifier/token {value!r}")
    return value


def validate_plan(plan):
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    common = plan.get("migration")
    targets = plan.get("targets")
    if not isinstance(common, dict) or not isinstance(targets, list) or not targets:
        raise ValueError("migration object and non-empty targets array are required")
    common = dict(common)
    allowed = {"migration_id", "source_region", "source_account_id", "destination_region", "destination_account_id",
               "result_connection", "log_database", "transfer_enabled", "source_frozen_confirmed",
               "destination_empty_confirmed", "connector_destination_confirmed"}
    if set(common) - allowed:
        raise ValueError("Unknown migration fields: " + ", ".join(sorted(set(common) - allowed)))
    for field in ("migration_id", "source_account_id", "destination_account_id", "result_connection"):
        check_token(common.get(field), f"migration.{field}")
    check_token(common.get("log_database"), "migration.log_database", IDENTIFIER)
    if common.get("source_region") != "us01" or common.get("destination_region") != "jp01":
        raise ValueError("This template only supports source us01 -> destination jp01")
    for flag in ("transfer_enabled", "source_frozen_confirmed", "destination_empty_confirmed", "connector_destination_confirmed"):
        if not isinstance(common.get(flag), bool):
            raise ValueError(f"migration.{flag} must be a JSON boolean")
    if common["transfer_enabled"]:
        if not all(common[flag] for flag in ("source_frozen_confirmed", "destination_empty_confirmed", "connector_destination_confirmed")):
            raise ValueError("Enabled transfer requires all three prerequisite confirmations")
        if not all(re.fullmatch(r"[0-9]+", common[f]) for f in ("source_account_id", "destination_account_id")):
            raise ValueError("Enabled transfer requires numeric account IDs")
        if common["result_connection"].upper().startswith("REPLACE"):
            raise ValueError("Replace the example connector before enabling transfer")
    normalized = []
    sources, destinations = set(), set()
    for i, original in enumerate(targets):
        if not isinstance(original, dict):
            raise ValueError(f"targets[{i}] must be an object")
        target = {field: check_token(original.get(field), f"targets[{i}].{field}", IDENTIFIER)
                  for field in ("source_database", "source_table", "destination_database", "destination_table")}
        src = (target["source_database"], target["source_table"])
        dst = (target["destination_database"], target["destination_table"])
        if src in sources or dst in destinations:
            raise ValueError(f"Duplicate source or destination at targets[{i}]; one table per transfer only")
        if (src[0] == common["log_database"] and src[1] == "td2td_result_log"):
            raise ValueError("Do not migrate the active control log table")
        if dst[1] == "td2td_result_log":
            raise ValueError("Destination name td2td_result_log is reserved for control logs")
        sources.add(src)
        destinations.add(dst)
        canonical = json.dumps([common["migration_id"], common["source_account_id"], *src,
                                common["destination_account_id"], *dst], separators=(",", ":"))
        target["transfer_key"] = hashlib.sha256(canonical.encode()).hexdigest()[:32]
        # Input metadata is documentation only; never interpolate raw timestamps into SQL.
        last_import = original.get("last_import_at_jst")
        if last_import is not None:
            if not isinstance(last_import, str):
                raise ValueError(f"targets[{i}].last_import_at_jst must be an ISO datetime string or null")
            try:
                datetime.fromisoformat(last_import.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"targets[{i}].last_import_at_jst must be a valid ISO datetime, never an expression") from exc
        target["last_import_at_jst"] = last_import
        normalized.append(target)
    return common, normalized


def dump_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def generate(plan, output_dir, template_dir=None, batch_size=DEFAULT_BATCH_SIZE, project="td2td_region_migration"):
    common, targets = validate_plan(plan)
    check_token(project, "project")
    if type(batch_size) is not int or not 1 <= batch_size <= MAX_BATCH_SIZE:
        raise ValueError(f"batch-size must be 1..{MAX_BATCH_SIZE}; task budget is {SAFE_BUDGET} < {TASK_LIMIT}")
    output_dir = Path(output_dir).resolve()
    template_dir = Path(template_dir or Path(__file__).resolve().parents[1]).resolve()
    if output_dir.exists():
        raise FileExistsError(f"Output directory already exists; use a new directory: {output_dir}")
    missing = [rel for rel in SHARED_FILES if not (template_dir / rel).is_file()]
    if missing:
        raise ValueError("Template files missing: " + ", ".join(missing))
    # All validation precedes writing. Never replace an existing project or stale batch configs.
    output_dir.mkdir(parents=True)
    for rel in SHARED_FILES:
        dest = output_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(template_dir / rel, dest)
    dump_json(output_dir / "tdx.json", {"workflow_project": project})
    dump_json(output_dir / "config/common.yml", common)  # JSON is valid YAML 1.2.
    dump_json(output_dir / "config/approved_plan.json", {"migration": common, "targets": targets})
    manifest = {"name": project.replace("_", "-"), "project": project,
                "workflow": "migration_batch_001", "purpose": "US to Tokyo Hive table migration (independent batches)",
                "tags": ["migrations", "templates"]}
    dump_json(output_dir / "manifest.yml", manifest)
    batches = []
    for index, start in enumerate(range(0, len(targets), batch_size), 1):
        batch_id = f"batch_{index:03d}"
        subset = targets[start:start + batch_size]
        config = {"batch_id": batch_id, "targets": subset}
        dump_json(output_dir / f"config/batches/{batch_id}.yml", config)
        workflow_name = f"migration_{batch_id}"
        (output_dir / f"{workflow_name}.dig").write_text(WORKFLOW.format(batch_id=batch_id), encoding="utf-8")
        batches.append({"batch_id": batch_id, "workflow": f"{project}.{workflow_name}", "tables": len(subset),
                        "task_estimate_upper": FIXED_TASK_ALLOWANCE + TASKS_PER_TABLE_ALLOWANCE * len(subset),
                        "config": f"config/batches/{batch_id}.yml"})
    summary = {"migration_id": common["migration_id"], "tables": len(targets), "batch_count": len(batches),
               "batch_size": batch_size, "task_limit": TASK_LIMIT, "safe_budget": SAFE_BUDGET,
               "estimate_formula": "100 + 24 * table_count (conservative estimate, not server-verified)",
               "independent_sessions_required": True, "batches": batches}
    dump_json(output_dir / "batch_manifest.json", summary)
    lines = ["# Independent batch run commands", "", "Do not run all batches from one parent workflow.",
             "Confirm the active Treasure Work account is the approved US source; never override the profile.",
             "Each run requires a fresh dry-run, scope review, and explicit human confirmation.", ""]
    for batch in batches:
        lines.extend([f"## {batch['batch_id']} ({batch['tables']} tables)", "```bash",
                      f"tdx wf run {batch['workflow']} --dry-run", "```",
                      "STOP: review this batch's destinations and counts, then obtain human confirmation.",
                      "Only after approval:", "```bash", f"tdx wf run {batch['workflow']}", "```", ""])
    (output_dir / "RUNBOOK.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--project", default="td2td_region_migration")
    args = parser.parse_args(argv)
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        summary = generate(plan, args.output_dir, batch_size=args.batch_size, project=args.project)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
