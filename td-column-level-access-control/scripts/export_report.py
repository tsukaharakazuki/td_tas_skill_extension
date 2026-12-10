#!/usr/bin/env python3
"""Export an offline audit_state v1 JSON snapshot to a new, macro-free XLSX."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

# Sibling code only; supports python -I /absolute/path/export_report.py.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_state import STAGES, read_json, require, summary, validate

NOTICE = '実効権限は不明。複数ポリシー・roles/admin/owner・直接付与が優先し得ます。DBアクセス権は独立。試験結果は対象列・engine・時点のみ。'


def cell(value):
    """Never serialize arbitrary objects or create formula cells; filter XML 1.0 characters."""
    value = str(value) if isinstance(value, (str, int, float, bool)) else ''
    return ''.join(c for c in value if c in '\t\n\r' or 0x20 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)[:32767]


def refs(item):
    return '\n'.join(item.get('evidence', []))


def items(state, name):
    return state['collections'][name].get('items', [])


def fresh_test(state, test):
    table = next((t for t in state['tables'] if t['present'] and t['database'] == test.get('database') and t['name'] == test.get('table')), None)
    column = next((c for c in table['columns'] if c['name'] == test.get('column')), None) if table else None
    return bool(table and column and test.get('table_id') == table['table_id']
                and test.get('schema_fingerprint') == table['schema_fingerprint']
                and test.get('tag') in column['tags'] and test.get('status') == 'pass'
                and test.get('evidence') and test.get('engine') and test.get('checked_at'))


def expectation(state, user, tag, kind, database, policies):
    """Stated column-rule expectation only, never an effective permission decision."""
    grants = [p for p in items(state, 'database_permissions') if p['user_id'] == user['user_id'] and p['database'] == database]
    db_permission = grants[0]['permission'] if len(grants) == 1 and state['collections']['database_permissions']['status'] == 'complete' else 'unknown'
    if user.get('admin') is True or user.get('owner') is True:
        return '要確認(Admin/Owner)', db_permission, 'Admin/Ownerは列ルールから計算しない', ''
    if kind == 'time_exception':
        return '要確認(time例外)', db_permission, 'timeはタグ見込みと別に検証', ''
    incomplete = [n for n in ('users', 'tags', 'policies', 'assignments', 'database_permissions') if state['collections'][n]['status'] != 'complete']
    if incomplete or user.get('admin') is not False or user.get('owner') is not False or db_permission == 'unknown':
        return 'Unknown', db_permission, '未収集/不明: ' + ', '.join(incomplete + ([] if db_permission != 'unknown' else ['DB権限']) + ([] if user.get('admin') is False and user.get('owner') is False else ['Admin/Owner状態'])), ''
    assigned = [p for p in items(state, 'assignments') if p['user_id'] == user['user_id']]
    missing = [p['policy_id'] for p in assigned if policies.get(p['policy_id'], {}).get('rules_status') != 'collected']
    if missing:
        return 'Unknown', db_permission, '列ルール未収集: ' + ', '.join(missing), ''
    level, sources = 0, [refs(g) for g in grants]
    for assignment in assigned:
        policy = policies[assignment['policy_id']]
        sources.append(policy['policy_id'] + ': rules collected (count=' + str(len(policy['rules'])) + ')')
        for index, rule in enumerate(policy['rules'], 1):
            scope = rule.get('scope', {'type': 'unscoped', 'names': []})
            if scope['type'] == 'database' and database not in scope['names']:
                continue
            matched = (tag not in rule.get('tags', []) if kind == 'tag' else True) if rule.get('except', False) else kind == 'tag' and tag in rule.get('tags', [])
            sources.append(policy['policy_id'] + '/rule[' + str(index) + '] match=' + str(matched) + '\n' + refs(rule))
            if matched:
                masking = rule.get('masking', '')
                if masking not in ('', 'hash'):
                    return 'Unknown', db_permission, '未対応masking: ' + masking, '\n'.join(sources)
                level = max(level, 1 if masking == 'hash' else 2)
    expected = ('None', 'Masked', 'View')[level] if db_permission != 'none' else 'None'
    reason = 'DB権限なし。列ルール単独の見込み=' + ('None', 'Masked', 'View')[level] if db_permission == 'none' else '収集済み明示ルールのみの最大値。実効権限ではない。'
    return expected, db_permission, reason, '\n'.join(sources)


def build_tables(state):
    validate(state); totals = summary(state)
    overview = [['項目', '値'], ['account_id', state['target']['account_id']], ['region', state['target']['region']],
                ['revision', state['revision']], ['updated_at', state['updated_at']],
                ['inventory status', state['inventory']['status']], ['inventory DB scope', ', '.join(state['inventory']['databases'])],
                ['既知・存在テーブル', totals['known_present_tables']], ['全段階完了テーブル', totals['completed_tables']],
                ['集計範囲', totals['coverage_note']], ['権限の注意', NOTICE],
                ['PII', '生サンプルは保存・転記しません。clearは収集済み範囲の分類結果であり、PII不存在の保証ではありません。']]
    columns = [['DB', 'テーブル', 'table_id', 'schema fingerprint', '存在', '列', '型', 'sample status', 'classification', '候補タグ', '理由', 'confidence', '設定タグ', '証跡']]
    tags = [['タグID', 'タグ', 'collection status', '設定箇所（候補とは別）', '証跡']]
    lineage = [['DB', 'テーブル', 'stage status', 'source', 'destination', 'kind', 'status', '証跡']]
    remediation = [['DB', 'テーブル', 'stage status', '列', 'action', 'status', '証跡']]
    policies = [['policy_id', '名称', 'rules status', 'rule_id', 'タグselector', 'except', 'masking', 'scope', '対象DB', 'stated access', '実効権限', '証跡']]
    assignments = [['種別', 'user_id', '名称', 'user_type', 'roles', 'admin', 'owner', 'direct permissions', 'policy_id', 'collection status', '証跡', 'DB', 'DB権限']]
    matrix = [['user_id', 'タグ/例外', 'DB', '種別', '割当収集status', '割当policy IDs（観測）', '対象の明示ルール（推定権限ではない）', '実効権限', '実機検証', '証跡', '注意', 'DB権限', '設定上の見込み', '見込みの理由', '見込みの根拠(policy/rule index)']]
    verification = [['種別', 'user_id', 'タグ', 'DB', 'テーブル', '列', 'engine/scenario', 'expected', 'result/actual', 'status', '鮮度', 'checked_at', '証跡']]
    unresolved = [['種別', '対象', '状態/内容', '証跡']]
    for name, collection in state['collections'].items():
        overview.append(['collection/' + name, collection['status']])
        unresolved.append(['収集', name, collection['status'], refs(collection)])
    for t in state['tables']:
        for stage, value in t['stages'].items():
            unresolved.append(['stage', t['database'] + '.' + t['name'] + '/' + stage, value['status'] if t['present'] else 'removed/stale', refs(value)])
        for c in t['columns']:
            candidates = c['classification']['candidates'] or [{}]
            for candidate in candidates:
                columns.append([t['database'], t['name'], t['table_id'], t['schema_fingerprint'], t['present'], c['name'], c['type'],
                                c['sample']['status'], c['classification']['status'], candidate.get('tag', ''), candidate.get('reason', ''),
                                candidate.get('confidence', ''), ', '.join(c['tags']), '\n'.join(filter(None, [refs(c['sample']), refs(c['classification']), refs(candidate)]))])
        for kind, rows, fields in [('lineage', lineage, ('source', 'destination', 'kind', 'status')),
                                    ('remediation', remediation, ('column', 'action', 'status'))]:
            for record in t[kind] or [{}]:
                rows.append([t['database'], t['name'], t['stages'][kind]['status']] + [record.get(f, '') for f in fields] + [refs(record)])
        for test in t['verification']:
            verification.append(['table check', '', '', t['database'], t['name'], test.get('column', ''), test.get('scenario', ''),
                                 test.get('expected', ''), test.get('actual', ''), test.get('status', 'unknown'), 'stage=' + t['stages']['verification']['status'], '', refs(test)])
    for tag in items(state, 'tags'):
        locations = [t['database'] + '.' + t['name'] + '.' + c['name'] for t in state['tables'] if t['present'] for c in t['columns'] if tag['name'] in c['tags']]
        tags.append([tag['tag_id'], tag['name'], state['collections']['tags']['status'], '\n'.join(locations), refs(tag)])
    if len(tags) == 1:
        tags.append(['', '', state['collections']['tags']['status'], '未収集/0件は権限なしを意味しません', ''])
    policy_map = {p['policy_id']: p for p in items(state, 'policies')}
    for p in policy_map.values():
        for rule in p.get('rules', []) or [{}]:
            scope = rule.get('scope', {'type': 'unscoped', 'names': []})
            policies.append([p['policy_id'], p.get('name', ''), p.get('rules_status', 'unknown'), rule.get('rule_id', ''), ', '.join(rule.get('tags', [])),
                             rule.get('except', False), rule.get('masking', ''), scope['type'] if rule else 'unknown', ', '.join(scope.get('names', [])),
                             rule.get('stated_access', 'unknown'), 'unknown', '\n'.join(filter(None, [refs(p), refs(rule)]))])
    for user in items(state, 'users'):
        assignments.append(['user', user['user_id'], user.get('name', ''), user.get('user_type', 'unknown'), ', '.join(user.get('roles', [])),
                            user.get('admin', 'unknown'), user.get('owner', 'unknown'), user.get('direct_permissions_status', 'unknown'), '', state['collections']['users']['status'], refs(user)])
    for assignment in items(state, 'assignments'):
        assignments.append(['assignment', assignment['user_id'], '', '', '', '', '', '', assignment['policy_id'], state['collections']['assignments']['status'], refs(assignment)])
    for grant in items(state, 'database_permissions'):
        assignments.append(['database_permission', grant['user_id'], '', '', '', '', '', '', '', state['collections']['database_permissions']['status'], refs(grant), grant['database'], grant['permission']])
    databases = sorted({t['database'] for t in state['tables'] if t['present']} | {g['database'] for g in items(state, 'database_permissions')} | {db for p in policy_map.values() for r in p.get('rules', []) for db in r.get('scope', {}).get('names', [])})
    for user in items(state, 'users'):
        assigned = [a for a in items(state, 'assignments') if a['user_id'] == user['user_id']]
        for db in databases:
            for tag, kind in [(t['name'], 'tag') for t in items(state, 'tags')] + [('未タグ', 'untagged'), ('time', 'time_exception')]:
                stated, evidence_refs = [], []
                if kind == 'tag':
                    for assignment in assigned:
                        for rule in policy_map.get(assignment['policy_id'], {}).get('rules', []):
                            scope = rule.get('scope', {'type': 'unscoped', 'names': []})
                            match = tag in rule.get('tags', [])
                            if (not match if rule.get('except', False) else match) and (scope['type'] == 'unscoped' or db in scope.get('names', [])):
                                stated.append(assignment['policy_id'] + '/' + rule.get('rule_id', '?') + ': ' + rule.get('stated_access', 'unknown'))
                                evidence_refs += rule.get('evidence', []) + assignment.get('evidence', [])
                observed = [t for t in items(state, 'engine_tests') if t.get('user_id') == user['user_id'] and t.get('tag') == tag and t.get('database') == db and fresh_test(state, t)] if kind == 'tag' else []
                observation = '\n'.join(t['table'] + '.' + t['column'] + ' [' + t['engine'] + '] ' + t.get('result', 'unknown') for t in observed)
                note = NOTICE if kind == 'tag' else 'タグから推定しない。未タグ列 / time例外を個別確認。' + NOTICE
                matrix.append([user['user_id'], tag, db, kind, state['collections']['assignments']['status'], ', '.join(a['policy_id'] for a in assigned),
                               '\n'.join(stated) or 'unknown（明示ルール未確認/該当観測なし）', 'unknown', observation or 'not_run/unknown',
                               '\n'.join(evidence_refs + [r for t in observed for r in t['evidence']]), note])
                expected, db_permission, reason, rule_evidence = expectation(state, user, tag, kind, db, policy_map)
                matrix[-1].extend([db_permission, expected, reason, rule_evidence])
    for test in items(state, 'engine_tests'):
        verification.append(['engine observation', test.get('user_id', ''), test.get('tag', ''), test.get('database', ''), test.get('table', ''), test.get('column', ''), test.get('engine', ''), '', test.get('result', 'unknown'), test['status'], 'current identity' if fresh_test(state, test) else 'stale/incomplete/not_pass', test.get('checked_at', ''), refs(test)])
    for value in state.get('unresolved', []):
        unresolved.append(['未解決', '', value, ''])
    for value in state.get('evidence', []):
        unresolved.append(['証跡参照', '', '', value])
    for title, rows in [('policy rules', policies), ('users/assignments', assignments), ('user×tag×DB', matrix), ('verification', verification)]:
        if len(rows) == 1:
            unresolved.append(['未収集/空', title, '0行から許可/拒否を推定しない', ''])
    return list(zip(('概要', '列・候補', 'タグ', 'リネージ', '是正', 'ポリシールール', '利用者・割当', '利用者×タグ×DB', '検証', '未解決・証跡'),
                    (overview, columns, tags, lineage, remediation, policies, assignments, matrix, verification, unresolved)))


def col_name(number):
    result = ''
    while number:
        number, remainder = divmod(number - 1, 26); result = chr(65 + remainder) + result
    return result


def sheet_xml(rows):
    require(len(rows) <= 1048576 and max(map(len, rows), default=0) <= 16384, 'Excel worksheet limit exceeded')
    result = ['<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetData>']
    for ri, row in enumerate(rows, 1):
        result.append(f'<row r="{ri}">')
        for ci, value in enumerate(row, 1):
            # inlineStr prevents formula injection, including leading whitespace/control + =,+,-,@.
            result.append(f'<c r="{col_name(ci)}{ri}" t="inlineStr"><is><t xml:space="preserve">{escape(cell(value))}</t></is></c>')
        result.append('</row>')
    result.append('</sheetData></worksheet>')
    return ''.join(result)


def write_xlsx(output, tables, version=False):
    output = Path(output); require(output.suffix.lower() == '.xlsx', 'Output must end in .xlsx')
    fd, temporary = tempfile.mkstemp(prefix='.audit-report-', suffix='.xlsx', dir=output.parent)
    os.close(fd)
    ns = 'http://schemas.openxmlformats.org/package/2006/relationships'
    try:
        with ZipFile(temporary, 'w', ZIP_DEFLATED) as z:
            types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            types += ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, len(tables) + 1)) + '</Types>'
            z.writestr('[Content_Types].xml', types)
            z.writestr('_rels/.rels', f'<Relationships xmlns="{ns}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            z.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + ''.join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, _) in enumerate(tables, 1)) + '</sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{ns}">' + ''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(tables) + 1)) + '</Relationships>')
            for i, (_, rows) in enumerate(tables, 1):
                z.writestr(f'xl/worksheets/sheet{i}.xml', sheet_xml(rows))
        with open(temporary, 'rb') as file:
            os.fsync(file.fileno())
        candidate, revision = output, 1
        while True:
            try:
                os.link(temporary, candidate)
                return candidate.resolve()
            except FileExistsError:
                if not version:
                    raise
                revision += 1; candidate = output.with_name(output.stem + f'_v{revision:03d}.xlsx')
    finally:
        os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', required=True); parser.add_argument('--output', required=True)
    parser.add_argument('--version', action='store_true', help='If occupied, choose the next _v002, _v003, ... filename')
    args = parser.parse_args(argv)
    state = read_json(args.snapshot)
    path = write_xlsx(args.output, build_tables(state), args.version)
    print(json.dumps({'xlsx': str(path), 'sheets': 10, 'revision': state['revision'], 'effective_permissions': 'unknown'}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr); sys.exit(1)
