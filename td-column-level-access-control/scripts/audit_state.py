#!/usr/bin/env python3
"""Offline, resumable column-control audit ledger. No authentication or network calls."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

STAGES = ('inventory', 'sample', 'classification', 'lineage', 'remediation', 'tagging', 'verification')
STATUSES = ('unknown', 'pending', 'in_progress', 'complete', 'error')
COLLECTIONS = ('tags', 'policies', 'users', 'assignments', 'database_permissions', 'engine_tests')
ACCESS = ('View', 'Masked', 'None', 'unknown')
FIELDS = {
    'tags': 'tag_id name evidence',
    'users': 'user_id name user_type roles admin owner direct_permissions_status evidence',
    'assignments': 'user_id policy_id evidence',
    'database_permissions': 'user_id database permission evidence',
    'policies': 'policy_id name rules_status rules evidence',
    'engine_tests': 'user_id tag database table column table_id schema_fingerprint engine result status checked_at evidence',
    'lineage': 'source destination kind status evidence',
    'remediation': 'column action status evidence',
    'verification': 'column scenario expected actual status evidence',
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keys(value, allowed):
    require(isinstance(value, dict), 'Expected an object')
    require(not set(value) - set(allowed.split()), 'Unsupported fields: ' + ', '.join(sorted(set(value) - set(allowed.split()))))


def text(value):
    require(isinstance(value, str) and bool(value.strip()), 'Expected nonempty text')
    return value


def evidence(value):
    require(isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value), 'Evidence must be a list of nonempty references; never raw records')


def mark(status='unknown', refs=None):
    return {'status': status, 'evidence': refs or []}


def check_mark(value, statuses=STATUSES):
    keys(value, 'status evidence')
    require(value.get('status') in statuses, 'Invalid status')
    evidence(value.get('evidence', []))
    if value['status'] in ('complete', 'empty', 'clear', 'candidate'):
        require(bool(value.get('evidence')), 'Completed/clear/candidate status requires evidence references')


def fingerprint(columns):
    return hashlib.sha256(json.dumps([[c['name'], c['type']] for c in columns], ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()


def fresh_columns(columns):
    require(isinstance(columns, list), 'columns must be a list')
    result, names = [], set()
    for c in columns:
        keys(c, 'name type')
        name = text(c.get('name')); text(c.get('type'))
        require(name not in names, 'Duplicate column: ' + name)
        names.add(name)
        result.append(dict(c, sample=mark(), classification=dict(mark(), candidates=[]), tags=[]))
    return result


def bind(data, target):
    require(data.get('target') == target, 'Account/region mismatch (both must exactly match)')


def new_state(account, region):
    return {'format_version': 1, 'target': {'account_id': text(account), 'region': text(region)},
            'revision': 0, 'updated_at': '', 'inventory': dict(mark(), databases=[]), 'tables': [],
            'collections': {name: dict(mark(), items=[]) for name in COLLECTIONS}, 'evidence': [], 'unresolved': []}


def invalidate_tests(state, table):
    for test in state['collections']['engine_tests'].get('items', []):
        if (test.get('database'), test.get('table')) == (table['database'], table['name']):
            test['status'] = 'not_run'  # Preserve evidence but never reuse the observation after invalidation.


def reset_table(table, refs):
    table['stages'] = {s: mark('complete', refs) if s == 'inventory' else mark() for s in STAGES}
    table.update(lineage=[], remediation=[], verification=[])


def import_inventory(state, payload, databases=()):
    keys(payload, 'target status evidence tables')
    bind(payload, state['target'])
    require(payload.get('status') in ('complete', 'partial', 'error'), 'Inventory status must be complete, partial, or error')
    refs = payload.get('evidence', []); evidence(refs)
    require(refs, 'Inventory import requires evidence references')
    require(isinstance(payload.get('tables'), list), 'tables must be a list')
    seen = set()
    for item in payload['tables']:
        keys(item, 'database name table_id columns')
        db, name, tid = (text(item.get(k)) for k in ('database', 'name', 'table_id'))
        identity = (db, name)
        require(identity not in seen, 'Duplicate table in import')
        seen.add(identity)
        columns = fresh_columns(item.get('columns'))
        if databases and db not in databases:
            continue
        fp = fingerprint(columns)
        table = next((t for t in state['tables'] if (t['database'], t['name']) == identity), None)
        if table is None:
            table = dict(database=db, name=name, table_id=tid, schema_fingerprint=fp, columns=columns, present=True)
            reset_table(table, refs); state['tables'].append(table)
        elif (table['table_id'], table['schema_fingerprint'], table['present']) != (tid, fp, True):
            invalidate_tests(state, table)
            table.update(table_id=tid, schema_fingerprint=fp, columns=columns, present=True)
            reset_table(table, refs)
        else:
            table['stages']['inventory'] = mark('complete', refs)
    if payload['status'] == 'complete':
        for table in state['tables']:
            if (not databases or table['database'] in databases) and (table['database'], table['name']) not in seen:
                invalidate_tests(state, table)
                table['present'] = False
                table['columns'] = fresh_columns([{k: c[k] for k in ('name', 'type')} for c in table['columns']])
                reset_table(table, refs); table['stages']['inventory'] = mark('unknown', refs)
    state['inventory'] = dict(mark(payload['status'], refs), databases=list(databases) or ['*'])


def check_items(kind, items):
    require(isinstance(items, list), kind + ' items must be a list')
    seen = set()
    for item in items:
        keys(item, FIELDS[kind]); evidence(item.get('evidence', []))
        for field in FIELDS[kind].split():
            if field in item and field not in ('evidence', 'rules', 'roles', 'admin', 'owner'):
                require(isinstance(item[field], str), field + ' must be text')
        if kind in ('lineage', 'remediation', 'verification'):
            allowed = ('unknown', 'not_run', 'pass', 'fail', 'error', 'not_applicable') if kind == 'verification' else ('unknown', 'pending', 'complete', 'error', 'not_applicable')
            require(item.get('status') in allowed, 'Invalid ' + kind + ' item status')
            if item['status'] in ('complete', 'pass', 'not_applicable'):
                require(item.get('evidence'), 'Completed item requires evidence')
        if kind == 'policies':
            require(item.get('rules_status', 'unknown') in ('unknown', 'collected', 'error'), 'Invalid rules_status')
            require(isinstance(item.get('rules', []), list), 'rules must be a list')
            require(item.get('rules_status') != 'collected' or 'rules' in item, 'Collected rules require explicit rules array (empty allowed)')
            for rule in item.get('rules', []):
                keys(rule, 'rule_id tags except masking scope stated_access evidence')
                evidence(rule.get('evidence', [])); evidence(rule.get('tags', []))
                require(isinstance(rule.get('except', False), bool), 'except must be boolean')
                require(rule.get('stated_access', 'unknown') in ACCESS, 'Invalid stated_access')
                require(isinstance(rule.get('masking', ''), str), 'masking must be text')
                if 'scope' in rule:
                    scope = rule['scope']; keys(scope, 'type names')
                    require(scope.get('type') in ('database', 'unscoped'), 'scope.type must be database or unscoped')
                    evidence(scope.get('names', []))
                    require(bool(scope.get('names')) if scope['type'] == 'database' else not scope.get('names'), 'Invalid scope names')
        if kind == 'database_permissions':
            require(item.get('permission') in ('query', 'edit', 'none', 'unknown'), 'Invalid database permission')
            require(item['permission'] == 'unknown' or item.get('evidence'), 'Known DB permissions require evidence')
        if kind == 'users':
            evidence(item.get('roles', []))
            for flag in ('admin', 'owner'):
                require(flag not in item or isinstance(item[flag], bool), flag + ' must be boolean')
        if kind == 'engine_tests':
            require(item.get('result', 'unknown') in ACCESS, 'Invalid engine-test result')
            require(item.get('status') in ('pass', 'fail', 'not_run', 'error'), 'Invalid engine-test status')
        required = {'tags': ('tag_id', 'name'), 'users': ('user_id',), 'policies': ('policy_id',),
                    'assignments': ('user_id', 'policy_id'), 'database_permissions': ('user_id', 'database', 'permission')}.get(kind, ())
        for field in required:
            text(item.get(field))
        if required:
            identity = tuple(item[field] for field in required if field != 'permission')
            require(identity not in seen, 'Duplicate ' + kind + ' identity'); seen.add(identity)


def update(state, patch, databases=()):
    keys(patch, 'target database name table_id schema_fingerprint stage status evidence columns items collections unresolved')
    bind(patch, state['target'])
    if 'collections' in patch:
        require(not databases, 'Database filters cannot be used for account-wide collection updates')
        keys(patch['collections'], ' '.join(COLLECTIONS))
        if set(patch['collections']) - {'engine_tests'}:
            for table in state['tables']:
                table['stages']['verification'] = mark(); table['verification'] = []
            if 'engine_tests' not in patch['collections']:
                for test in state['collections']['engine_tests'].get('items', []):
                    test['status'] = 'not_run'
        for name, collection in patch['collections'].items():
            keys(collection, 'status evidence items')
            check_mark({k: v for k, v in collection.items() if k != 'items'})
            check_items(name, collection.get('items', []))
            state['collections'][name] = deepcopy(collection)
        for test in state['collections']['engine_tests'].get('items', []):
            if test.get('status') != 'pass':
                for table in state['tables']:
                    if (table['database'], table['name']) == (test.get('database'), test.get('table')):
                        table['stages']['verification'] = mark(); table['verification'] = []
        if 'unresolved' in patch:
            evidence(patch['unresolved']); state['unresolved'] = patch['unresolved']
        return
    table = next((t for t in state['tables'] if t['database'] == patch.get('database') and t['name'] == patch.get('name')), None)
    require(table is not None and table['present'], 'Table missing; import its inventory first')
    require(not databases or table['database'] in databases, 'Table outside database filter')
    require((patch.get('table_id'), patch.get('schema_fingerprint')) == (table['table_id'], table['schema_fingerprint']), 'Stale table ID/schema fingerprint')
    stage = patch.get('stage'); require(stage in STAGES[1:], 'Use import-inventory for inventory changes')
    current = mark(patch.get('status'), patch.get('evidence', [])); check_mark(current)
    for column in patch.get('columns', []):
        allowed = {'sample': 'name sample', 'classification': 'name classification', 'tagging': 'name tags'}
        require(stage in allowed, 'Column patches only allowed for sample, classification, tagging')
        keys(column, allowed[stage])
        dest = next((c for c in table['columns'] if c['name'] == column.get('name')), None)
        require(dest is not None, 'Unknown column')
        for k, v in column.items():
            if k != 'name':
                dest[k] = deepcopy(v)
    if 'items' in patch:
        require(stage in ('lineage', 'remediation', 'verification'), 'items not valid for this stage')
        check_items(stage, patch['items']); table[stage] = deepcopy(patch['items'])
    index = STAGES.index(stage)
    for downstream in STAGES[index + 1:]:
        table['stages'][downstream] = mark()
        if downstream in ('lineage', 'remediation', 'verification'):
            table[downstream] = []
    if stage == 'sample':
        for c in table['columns']:
            c['classification'] = dict(mark(), candidates=[]); c['tags'] = []
    elif stage == 'classification':
        for c in table['columns']:
            c['tags'] = []
    if stage != 'verification':
        invalidate_tests(state, table)
    table['stages'][stage] = current


def validate(state):
    keys(state, 'format_version target revision updated_at inventory tables collections evidence unresolved')
    require(state.get('format_version') == 1, 'Unsupported state format')
    keys(state['target'], 'account_id region')
    for value in state['target'].values():
        text(value)
    require(len(state['target']) == 2, 'Target must include account_id and region')
    keys(state['inventory'], 'status evidence databases')
    require(state['inventory'].get('status') in ('unknown', 'complete', 'partial', 'error'), 'Invalid inventory status')
    evidence(state['inventory'].get('evidence', [])); evidence(state['inventory'].get('databases', []))
    evidence(state.get('evidence', [])); evidence(state.get('unresolved', []))
    keys(state['collections'], ' '.join(COLLECTIONS))
    require(set(state['collections']) == set(COLLECTIONS), 'All collection statuses are required')
    for name, value in state['collections'].items():
        keys(value, 'status evidence items')
        check_mark({k: v for k, v in value.items() if k != 'items'})
        check_items(name, value.get('items', []))
    seen = set()
    for table in state['tables']:
        keys(table, 'database name table_id schema_fingerprint present columns stages lineage remediation verification')
        identity = (text(table['database']), text(table['name']))
        require(identity not in seen, 'Duplicate table'); seen.add(identity)
        text(table['table_id']); require(type(table['present']) is bool, 'present must be boolean')
        require(table['schema_fingerprint'] == fingerprint(table['columns']), 'Schema fingerprint mismatch')
        fresh_columns([{k: c[k] for k in ('name', 'type')} for c in table['columns']])
        keys(table['stages'], ' '.join(STAGES))
        require(set(table['stages']) == set(STAGES), 'All stages required')
        for c in table['columns']:
            keys(c, 'name type sample classification tags')
            check_mark(c['sample'], ('unknown', 'pending', 'complete', 'empty', 'error'))
            classification = c['classification']; keys(classification, 'status evidence candidates')
            check_mark({k: v for k, v in classification.items() if k != 'candidates'}, ('unknown', 'candidate', 'clear', 'error'))
            require(isinstance(classification.get('candidates'), list), 'candidates must be a list')
            for candidate in classification['candidates']:
                keys(candidate, 'tag reason confidence evidence')
                text(candidate.get('tag')); evidence(candidate.get('evidence', []))
                for key in ('reason', 'confidence'):
                    require(key not in candidate or isinstance(candidate[key], str), key + ' must be text')
            if classification['status'] == 'clear':
                require(c['sample']['status'] in ('complete', 'empty') and not classification['candidates'], 'Clear requires completed/empty sample and no candidates')
            if classification['status'] == 'candidate':
                require(bool(classification['candidates']), 'candidate status requires candidates')
            evidence(c['tags'])
        for index, stage in enumerate(STAGES):
            value = table['stages'][stage]; check_mark(value)
            if value['status'] == 'complete':
                require(table['present'], 'Removed table cannot be complete')
                require(all(table['stages'][p]['status'] == 'complete' for p in STAGES[:index]), 'Completed stage has incomplete prerequisites: ' + stage)
                if stage in ('sample', 'classification'):
                    valid = ('complete', 'empty') if stage == 'sample' else ('candidate', 'clear')
                    require(all(c[stage]['status'] in valid for c in table['columns']), 'Incomplete column ' + stage)
                if stage in ('lineage', 'remediation', 'verification'):
                    require(all(r.get('status') in ('complete', 'pass', 'not_applicable') for r in table[stage]), 'Incomplete ' + stage + ' items')
                    if stage == 'verification':
                        require(bool(table[stage]), 'Verification completion requires a check or evidenced not_applicable item')
                        bound = [t for t in state['collections']['engine_tests'].get('items', []) if (t.get('database'), t.get('table'), t.get('table_id'), t.get('schema_fingerprint')) == (table['database'], table['name'], table['table_id'], table['schema_fingerprint'])]
                        require(all(t['status'] == 'pass' for t in bound), 'Incomplete/failed bound engine tests')
        for kind in ('lineage', 'remediation', 'verification'):
            check_items(kind, table[kind])
    return state


def summary(state, databases=()):
    validate(state)
    tables = [t for t in state['tables'] if t['present'] and (not databases or t['database'] in databases)]
    return {'target': state['target'], 'inventory': state['inventory'], 'database_filter': list(databases),
            'known_present_tables': len(tables), 'completed_tables': sum(all(t['stages'][s]['status'] == 'complete' for s in STAGES) for t in tables),
            'stages': {s: {v: sum(t['stages'][s]['status'] == v for t in tables) for v in STATUSES} for s in STAGES},
            'collections': {n: c['status'] for n, c in state['collections'].items()},
            'coverage_note': 'Counts cover known present tables only; scoped/partial inventory is not account-wide completion.'}


def read_json(path):
    with open(path, encoding='utf-8') as file:
        return json.load(file)


@contextmanager
def lock(path):
    lock_path = str(path) + '.lock'
    fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.close(fd)
        yield
    finally:
        os.unlink(lock_path)


def save(path, state, initial=False):
    validate(state)
    state['revision'] += 1; state['updated_at'] = datetime.now(timezone.utc).isoformat()
    path = Path(path)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            json.dump(state, file, ensure_ascii=False, indent=2); file.write('\n'); file.flush(); os.fsync(file.fileno())
        if initial:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('init', 'import-inventory', 'pending', 'update', 'validate', 'report'))
    parser.add_argument('--state', required=True); parser.add_argument('--account', required=True); parser.add_argument('--region', required=True)
    parser.add_argument('--input'); parser.add_argument('--database', action='append', default=[])
    parser.add_argument('--stage', choices=STAGES)
    args = parser.parse_args(argv)
    target = {'account_id': args.account, 'region': args.region}
    if args.command in ('init', 'import-inventory', 'update'):
        with lock(args.state):
            state = new_state(args.account, args.region) if args.command == 'init' else validate(read_json(args.state))
            bind(state, target)
            if args.command != 'init':
                require(args.input, '--input is required'); payload = read_json(args.input)
                (import_inventory if args.command == 'import-inventory' else update)(state, payload, args.database)
            save(args.state, state, initial=args.command == 'init')
    else:
        state = validate(read_json(args.state)); bind(state, target)
    result = summary(state, args.database)
    if args.command == 'pending':
        result['pending'] = [{'database': t['database'], 'name': t['name'], 'table_id': t['table_id'], 'schema_fingerprint': t['schema_fingerprint'],
                              'stage': next((s for s in STAGES if t['stages'][s]['status'] != 'complete'), None),
                              'sample_status': {c['name']: c['sample']['status'] for c in t['columns']}}
                             for t in state['tables'] if t['present'] and (not args.database or t['database'] in args.database)
                             and any(t['stages'][s]['status'] != 'complete' for s in ([args.stage] if args.stage else STAGES))]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr); sys.exit(1)
