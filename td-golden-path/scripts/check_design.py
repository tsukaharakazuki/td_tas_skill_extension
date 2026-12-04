#!/usr/bin/env python3
"""Offline design checks, not a TD SQL/WF or complete JSON Schema validator."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def validate_shape(value, schema, path='$'):
    """Validate the subset of JSON Schema used by our structural schema."""
    errors = []
    actual = ('null' if value is None else 'boolean' if isinstance(value, bool)
              else 'integer' if isinstance(value, int) else 'number' if isinstance(value, float)
              else 'string' if isinstance(value, str) else 'array' if isinstance(value, list)
              else 'object' if isinstance(value, dict) else 'unknown')
    allowed = schema.get('type', [])
    allowed = [allowed] if isinstance(allowed, str) else allowed
    if allowed and actual not in allowed and not (actual == 'integer' and 'number' in allowed):
        return [f'{path}: expected {allowed}, got {actual}']
    if 'const' in schema and (value != schema['const'] or type(value) is not type(schema['const'])):
        errors.append(f'{path}: value must be {schema["const"]!r}')
    if 'enum' in schema and value not in schema['enum']:
        errors.append(f'{path}: invalid enum {value!r}')
    if actual == 'object':
        properties = schema.get('properties', {})
        errors += [f'{path}.{k}: missing' for k in schema.get('required', []) if k not in value]
        if schema.get('additionalProperties') is False:
            errors += [f'{path}.{k}: unknown property' for k in value if k not in properties]
        for key, val in value.items():
            if key in properties:
                errors += validate_shape(val, properties[key], f'{path}.{key}')
    if actual == 'array':
        if len(value) < schema.get('minItems', 0):
            errors.append(f'{path}: too few items')
        if len(value) > schema.get('maxItems', float('inf')):
            errors.append(f'{path}: too many items')
        if schema.get('uniqueItems') and len({json.dumps(x, sort_keys=True) for x in value}) != len(value):
            errors.append(f'{path}: duplicate items')
        for index, item in enumerate(value):
            errors += validate_shape(item, schema.get('items', {}), f'{path}[{index}]')
    if actual in ('integer', 'number'):
        if value < schema.get('minimum', float('-inf')) or value > schema.get('maximum', float('inf')):
            errors.append(f'{path}: numeric bounds')
    if actual == 'string':
        if len(value) < schema.get('minLength', 0):
            errors.append(f'{path}: string too short')
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            errors.append(f'{path}: invalid pattern')
    return errors


def validate_plan(plan):
    """Structural rules for the generated-workflow plan (design checks only, not TD validation)."""
    errors = []
    if plan.get('executable') is not False or plan.get('schedule_enabled') is not False:
        errors.append('Design plan must not be executable or scheduled')
    tasks = plan['tasks']
    ids = [t['id'] for t in tasks]
    if len(set(ids)) != len(ids):
        errors.append('Duplicate task IDs')
    kinds = {'echo', 'ddl', 'create', 'gate', 'delete', 'insert', 'release_delete', 'release_insert', 'publish'}
    gate_seen = {'stage': False, 'release': False}
    for task in tasks:
        name = task['id']
        if task['kind'] not in kinds:
            errors.append(f'{name}: unknown kind {task["kind"]}')
        if task['engine'] not in ('control', 'hive', 'presto'):
            errors.append(f'{name}: invalid engine')
        if task['kind'] == 'echo' and task['engine'] != 'control':
            errors.append(f'{name}: echo must use control engine')
        if task['kind'] in ('delete', 'insert', 'release_delete', 'release_insert', 'publish', 'create') and task['engine'] == 'control':
            errors.append(f'{name}: SQL task cannot use control engine')
        if task['kind'] == 'delete' and task['engine'] != 'presto':
            errors.append(f'{name}: deletes must use the Trino/presto engine')
        if task['kind'] == 'insert' and task['engine'] != 'hive':
            errors.append(f'{name}: normalized inserts use Hive in this design')
        if task['kind'] == 'gate':
            gate_seen['stage' if task.get('qa_table') in ('qa_stage', 'qa_normalized') else 'release'] = True
        if task['kind'] in ('delete', 'insert') and not gate_seen['stage']:
            errors.append(f'{name}: normalized writes must follow a stage gate')
        if task['kind'] in ('release_delete', 'release_insert', 'publish') and not gate_seen['release']:
            errors.append(f'{name}: release writes must follow the release gate')
    if tasks[-1]['kind'] != 'publish':
        errors.append('publish must be the final task')
    if {t['kind'] for t in tasks if t['kind'] == 'publish'} != {'publish'}:
        errors.append('exactly one publish task is required')
    expected = {'gp_web_events', 'gp_orders', 'gp_order_items'}
    normalized = {t['target'] for t in tasks if t['kind'] in ('delete', 'insert') and t.get('database') == 'ndb'}
    if normalized != expected:
        errors.append('Normalized write targets differ from the contract')
    if plan.get('optional_reports_outside_daily_workflow') != ['frequency_f1_f2', 'frequency_f4_f5', 'cluster_suggestions', 'action_suggestions']:
        errors.append('Optional analysis scope differs from design')
    return errors


def check(root=ROOT):
    errors = []
    config_dir = root / 'templates/project/config'
    example = json.loads((config_dir / 'project.example.json').read_text())
    schema = json.loads((config_dir / 'config-schema.json').read_text())
    errors += validate_shape(example, schema)
    errors += validate_plan(json.loads((root / 'templates/project/workflow.plan.json').read_text()))
    if example['release_stage'] != 'design' or example['run']['publish'] is not False:
        errors.append('Example must remain design-only and unpublished')
    entry = json.loads((root / 'marketplace-entry.json').read_text())
    if entry['name'] != 'td-golden-path' or entry['skills'] != ['./td-golden-path'] or entry['source'] != './':
        errors.append('Marketplace entry path mismatch')
    for file in root.rglob('*.md'):
        for match in re.finditer(r'(?<!!)\[[^\]\n]+\]\(([^)]+)\)', file.read_text()):
            link = match.group(1).split('#', 1)[0]
            if not link or re.match(r'^[a-z]+:', link) or link.startswith('/'):
                continue
            if not (file.parent / link).exists():
                errors.append(f'{file.relative_to(root)}: missing link {link}')
    skill = (root / 'SKILL.md').read_text()
    if not skill.startswith('---\nname: td-golden-path\ndescription: Use when'):
        errors.append('Skill frontmatter mismatch')
    if len(skill.splitlines()) > 200:
        errors.append('Skill entry exceeds 200 lines')
    html = (root / 'examples/dashboard-design.html').read_text()
    if re.search(r'<script[^>]+src\s*=', html, re.I):
        errors.append('External JavaScript is forbidden')
    if 'Prepared by Treasure Data' not in html or 'Treasure Work' not in html or '架空' not in html:
        errors.append('Missing branding or mock disclosure')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    errors = check(args.root)
    for error in errors:
        print('FAIL:', error)
    if errors:
        return 1
    print('PASS: config structure, design DAG gates, document links, Skill metadata and static HTML rules')
    print('NOT VERIFIED: generated Digdag, TD SQL, live data, deployment, execution or operational readiness')
    return 0


if __name__ == '__main__':
    sys.exit(main())
