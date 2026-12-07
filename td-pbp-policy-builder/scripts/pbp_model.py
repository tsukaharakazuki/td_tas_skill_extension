#!/usr/bin/env python3
"""Shared offline PBP plan validation. Python standard library only."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / 'assets' / 'permission-spec.json').read_text(encoding='utf-8'))
CATEGORIES = SPEC['categories']
# Official Japan notation is ap01 or co.jp; jp01 is not documented.
REGIONS = ('us01', 'ap01', 'co.jp', 'eu01', 'ap02')


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def load_plan(path):
    path = Path(path)
    if path.stat().st_size > 8_000_000:
        raise ValueError('Plan exceeds 8 MB')
    plan = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_object,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Non-finite JSON number')))
    validate_plan(plan)
    return plan


def plan_digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def controls():
    for resource, spec in SPEC['resources'].items():
        for operation, label in spec['operations'].items():
            yield {'id': resource + '.' + operation, 'category': spec['category'],
                   'resource': resource, 'operation': operation,
                   'label': spec['label'] + ' — ' + label, 'source': SPEC['source']}


def risky_control(resource, operation):
    return (operation in ('full', 'manage', 'owner_manage', 'download', 'view_pii',
                          'publish_internal_integration', 'publish_external_integration')
            or resource in ('ProfilesApiToken', 'RawDataAccess', 'Destinations',
                            'WorkflowRestrictedOperators')
            or resource.startswith('Workflow') and operation in ('run', 'edit')
            or resource == 'Databases' and operation in ('edit', 'import'))


def selected(role, resource, operation):
    return [p for p in role['permissions'].get(resource, []) if p['operation'] == operation]


def selection_text(role, resource, operation):
    grants = selected(role, resource, operation)
    if not grants:
        return '未指定（既定・他の許可に注意）'
    values = []
    for grant in grants:
        scope = ', '.join(k + '=' + str(v) for k, v in grant.items() if k != 'operation')
        values.append('設定する' + (' / ' + scope if scope else ' / 全体または機能単位'))
    return '\n'.join(values)


def _keys(obj, allowed, label):
    if not isinstance(obj, dict):
        raise ValueError(label + ' must be an object')
    unknown = set(obj) - set(allowed)
    if unknown:
        raise ValueError(label + ' unknown fields: ' + ', '.join(sorted(unknown)))


def _text(value, label, empty=False):
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise ValueError(label + ' must be a nonempty string')
    if any(ord(c) < 32 and c not in '\t\n\r' for c in value):
        raise ValueError(label + ' contains control characters')
    if len(value) > 30000:
        raise ValueError(label + ' exceeds cell-safe limit')


def _texts(value, label):
    if not isinstance(value, list):
        raise ValueError(label + ' must be a list')
    for item in value:
        _text(item, label)


def _id(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]*', value):
        raise ValueError(label + ' must be a positive numeric ID string')


def _resource(plan, kind, value, by_name=False):
    field = 'name' if by_name else 'id'
    return any(r.get('kind') == kind and r.get(field) == value
               and r.get('verified') is True and bool(r.get('evidence', '').strip())
               for r in plan.get('resources', []))


def validate_plan(plan, ready=False):
    _keys(plan, ('schema_version', 'title', 'created_at', 'target', 'status',
                 'open_questions', 'roles', 'resources', 'tests', 'notes'), 'plan')
    if type(plan.get('schema_version')) is not int or plan['schema_version'] != 1:
        raise ValueError('schema_version must be 1')
    for field in ('title', 'created_at'):
        _text(plan.get(field), field)
    if plan.get('status') not in ('draft', 'reviewed'):
        raise ValueError('status must be draft or reviewed')
    target = plan.get('target')
    _keys(target, ('region', 'account_id', 'environment', 'evidence'), 'target')
    if target.get('region') not in REGIONS:
        raise ValueError('Unverified region; supported regions: ' + ', '.join(REGIONS))
    _id(target.get('account_id'), 'target.account_id')
    if target.get('environment') not in ('sandbox', 'production'):
        raise ValueError('environment must be sandbox or production')
    _text(target.get('evidence', ''), 'target.evidence', empty=True)
    _texts(plan.get('open_questions', []), 'open_questions')
    _texts(plan.get('notes', []), 'notes')
    if ready and (plan['status'] != 'reviewed' or plan.get('open_questions')
                  or not target.get('evidence')):
        raise ValueError('Ready plan requires reviewed status, target evidence and no open questions')
    if not isinstance(plan.get('resources', []), list):
        raise ValueError('resources must be a list')
    resource_keys = set()
    for r in plan.get('resources', []):
        _keys(r, ('kind', 'id', 'name', 'verified', 'evidence'), 'resource')
        for f in ('kind', 'id', 'name'):
            _text(r.get(f), 'resource.' + f)
        if type(r.get('verified')) is not bool:
            raise ValueError('resource.verified must be boolean')
        _text(r.get('evidence', ''), 'resource.evidence', empty=True)
        identity = (r['kind'], r['id'])
        if identity in resource_keys:
            raise ValueError('Duplicate inventory resource')
        resource_keys.add(identity)
    if not isinstance(plan.get('roles'), list) or not 1 <= len(plan['roles']) <= 100:
        raise ValueError('roles must contain 1..100 roles')
    names, role_keys = set(), set()
    for role in plan['roles']:
        _keys(role, ('key', 'name', 'user_type', 'description', 'use_case', 'permissions',
                     'column_permissions', 'reviewed_categories', 'requirements', 'risks',
                     'risk_acknowledgements', 'manual_steps', 'assignments'), 'role')
        for field in ('key', 'name', 'description', 'use_case'):
            _text(role.get(field), 'role.' + field)
        if not re.fullmatch(r'[a-z0-9_-]+', role['key']):
            raise ValueError('role.key must be a slug')
        if role['key'] in role_keys or role['name'] in names:
            raise ValueError('Duplicate role key or policy name')
        names.add(role['name']); role_keys.add(role['key'])
        if role.get('user_type') not in ('restricted', 'administrator', 'owner'):
            raise ValueError('Unknown user_type')
        for f in ('reviewed_categories', 'requirements', 'risks', 'risk_acknowledgements', 'manual_steps'):
            _texts(role.get(f, []), 'role.' + f)
        if set(role.get('reviewed_categories', [])) - set(CATEGORIES):
            raise ValueError('Unknown reviewed category')
        if ready and (role['user_type'] != 'restricted' or role.get('manual_steps')
                      or set(role.get('reviewed_categories', [])) != set(CATEGORIES)):
            raise ValueError('Ready requires restricted user design, all categories reviewed, no manual steps')
        permissions = role.get('permissions')
        _keys(permissions, SPEC['resources'], 'permissions')
        for resource, grants in permissions.items():
            spec = SPEC['resources'][resource]
            if not isinstance(grants, list):
                raise ValueError(resource + ' must be an array')
            seen = set()
            for grant in grants:
                _keys(grant, ['operation'] + spec['fields'], resource)
                operation = grant.get('operation')
                if operation not in spec['operations']:
                    raise ValueError(resource + ': unknown operation')
                fields = list(spec.get('required', [])) + spec.get('required_by_operation', {}).get(operation, [])
                for f in fields:
                    _text(grant.get(f), resource + '.' + f)
                if resource in ('Databases', 'Authentications', 'LlmProject'):
                    if any(f in grant and f not in fields for f in spec['fields']):
                        raise ValueError(resource + ': selector does not limit this global operation')
                # Even schema-optional selectors are required by this safer builder.
                for f, v in grant.items():
                    if f != 'operation':
                        _text(v, resource + '.' + f)
                if operation == 'blocked_only_for_migration_purpose':
                    raise ValueError('Migration-only column operation is not supported by this builder')
                for field, kind in spec.get('references', {}).items():
                    if field not in grant:
                        continue
                    if field == 'ids':
                        if not re.fullmatch(r'[1-9][0-9]*(\s*,\s*[1-9][0-9]*)*', grant[field]):
                            raise ValueError(resource + '.ids must be comma-separated numeric IDs, not names')
                        values = [s.strip() for s in grant[field].split(',')]
                        if len(set(values)) != len(values):
                            raise ValueError('Duplicate IDs')
                    else:
                        values = [grant[field]]
                        if field != 'name':
                            _id(grant[field], resource + '.' + field)
                    for value in values:
                        if ready and not _resource(plan, kind, value, field == 'name'):
                            raise ValueError('Unverified resource ' + kind + ':' + value)
                if 'column_identifiers' in grant:
                    identifiers = grant['column_identifiers'].split(',')
                    for ident in identifiers:
                        if not re.fullmatch(r'[1-9][0-9]*\$(attribute|behavior)\.[^,\s]+', ident):
                            raise ValueError('Invalid column_identifiers; use exact inventory identifiers')
                        if ready and not _resource(plan, 'audience_column', ident):
                            raise ValueError('Unverified audience column')
                serial = json.dumps(grant, sort_keys=True)
                if serial in seen:
                    raise ValueError('Duplicate permission grant')
                seen.add(serial)
                control_id = resource + '.' + operation
                if ready and risky_control(resource, operation) and control_id not in role.get('risk_acknowledgements', []):
                    raise ValueError('Risk acknowledgement required: ' + control_id)
        if 'column_permissions' in role:
            rules = role['column_permissions']
            if not isinstance(rules, list):
                raise ValueError('column_permissions must be a list')
            for rule in rules:
                _keys(rule, ('tags', 'except', 'masking', 'scope'), 'column rule')
                _texts(rule.get('tags'), 'column.tags')
                if len(set(rule['tags'])) != len(rule['tags']):
                    raise ValueError('Duplicate column tags')
                if 'except' in rule and type(rule['except']) is not bool:
                    raise ValueError('column except must be boolean')
                if 'masking' in rule and rule['masking'] != 'hash':
                    raise ValueError('Only documented hash masking is supported')
                if 'except' in rule and 'masking' in rule:
                    raise ValueError('Do not combine except and masking in one rule')
                if not rule['tags'] and ready:
                    raise ValueError('Empty-tag special rules require manual review; not supported for API creation')
                scope = rule.get('scope')
                if scope is not None:
                    _keys(scope, ('type', 'names'), 'scope')
                    if scope.get('type') != 'db':
                        raise ValueError('scope.type must be db')
                    _texts(scope.get('names'), 'scope.names')
                    if not 1 <= len(scope['names']) <= 100 or len(set(scope['names'])) != len(scope['names']):
                        raise ValueError('scope requires 1..100 unique database names')
                    for name in scope['names']:
                        if not re.fullmatch(r'[0-9a-z_]{3,128}', name):
                            raise ValueError('Invalid scoped database name')
                        if ready and not _resource(plan, 'database', name, True):
                            raise ValueError('Unverified scoped database')
                for tag in rule['tags']:
                    if ready and not _resource(plan, 'column_tag', tag):
                        raise ValueError('Unverified column tag')
        if ready and any(rule.get('masking') for rule in role.get('column_permissions', [])):
            if any(g['operation'] in ('manage', 'edit', 'owner_manage')
                   for g in permissions.get('Databases', [])):
                raise ValueError('Masking design must not combine with database Full/Edit/Own management; review bypass risk')
        assignments = role.get('assignments', [])
        if not isinstance(assignments, list):
            raise ValueError('assignments must be a list')
        for a in assignments:
            _keys(a, ('user_id', 'email', 'existing_policies', 'notes'), 'assignment')
            _id(a.get('user_id'), 'assignment.user_id')
            _text(a.get('email', ''), 'assignment.email', empty=True)
            _texts(a.get('existing_policies', []), 'assignment.existing_policies')
            _text(a.get('notes', ''), 'assignment.notes', empty=True)
    tests = plan.get('tests', [])
    if not isinstance(tests, list):
        raise ValueError('tests must be a list')
    for t in tests:
        _keys(t, ('role', 'scenario', 'expected', 'actual', 'evidence'), 'test')
        if t.get('role') not in role_keys:
            raise ValueError('test.role must reference a role key')
        _text(t.get('scenario'), 'test.scenario')
        if t.get('expected') not in ('allow', 'deny') or t.get('actual') not in ('not_run', 'pass', 'fail'):
            raise ValueError('Invalid test expectation or result')
        _text(t.get('evidence', ''), 'test.evidence', empty=True)
        if ready and t['actual'] == 'fail':
            raise ValueError('Failing acceptance test blocks creation')
    if ready:
        for key in role_keys:
            if {t['expected'] for t in tests if t['role'] == key} != {'allow', 'deny'}:
                raise ValueError('Each role needs both allow and deny acceptance scenarios (not_run is honest before assignment)')
