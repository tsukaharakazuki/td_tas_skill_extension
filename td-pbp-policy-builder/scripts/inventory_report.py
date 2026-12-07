#!/usr/bin/env python3
"""Summarize a PBP inventory offline. Does not create or change TD permissions."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pbp_model import CATEGORIES, SPEC, controls
from policy_api import canonical
from export_workbook import write_xlsx
from inventory_fetch import load_snapshot, validate_snapshot

LIMITATIONS = [
    '取得した時点のポリシー設定と割当の棚卸しです。利用ログの監査や実効権限の完全な判定ではありません。',
    '未指定は拒否ではありません。既定許可・他ポリシー・直接権限・ユーザー種別・フォルダ継承・Workflow実行用キーを別途確認してください。',
    '割当0人は未使用や削除可能の証明ではありません。AIコネクタでの参照・将来の割当等も確認し、自動削除しません。',
    '同じ明示定義でも安全に統合できるとは限りません。名称・用途・所有者・参照元を確認し、自動統合しません。',
    '対象リソース名の自動解決、ユーザー直接権限の収集、PIIの実値表示試験は行っていません。IDを名称や安全性へ推測変換しません。',
    '一覧と各詳細の取得は原子的なスナップショットではありません。取得中の変更や割当人数の差は再確認してください。',
]


def serial(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def section(policy, name):
    value = policy['sections'][name]
    return value['data'] if value['status'] == 'ok' else None


def digest(snapshot):
    return hashlib.sha256(serial(snapshot).encode('utf-8')).hexdigest()


def grant_info(resource, grant):
    spec = SPEC['resources'].get(resource)
    operation = grant.get('operation')
    valid_op = isinstance(operation, str) and spec and operation in spec['operations']
    known = bool(valid_op and set(grant) <= {'operation', *spec['fields']})
    if known:
        required = spec.get('required', []) + spec.get('required_by_operation', {}).get(operation, [])
        known = all(isinstance(grant.get(k), str) and bool(grant[k].strip()) for k in required)
        known = known and all(isinstance(v, str) for v in grant.values())
    if not known:
        return 'unrecognized', '要手動確認（未対応の種別・値・条件）', False
    return spec['category'], spec['label'] + ' — ' + spec['operations'][operation], True


def analyze(snapshot):
    validate_snapshot(snapshot)
    policies = snapshot['policies']
    findings = []
    summaries = []
    grants = []
    duplicate_groups = defaultdict(list)
    user_policies = defaultdict(list)

    def flag(policy, code, message):
        findings.append({'policy_id': policy['id'], 'policy_name': policy['name'], 'code': code, 'message': message})

    for policy in policies:
        permissions = section(policy, 'permissions')
        columns = section(policy, 'column_permissions')
        users = section(policy, 'users')
        for name in ('permissions', 'column_permissions', 'users'):
            if policy['sections'][name]['status'] != 'ok':
                flag(policy, 'section_unavailable', name + 'が未取得です。権限なし・割当0人とは扱いません。')
        if users is not None:
            if len(users) == 0:
                flag(policy, 'zero_assignments', '取得時点の割当0人。未使用や削除可能の判定ではありません。')
            for user in users:
                user_policies[user['user_id']].append(policy['id'])
            if policy['user_count'] is not None and policy['user_count'] != len(users):
                flag(policy, 'assignment_count_mismatch', '一覧の割当人数と詳細取得人数が異なります。取得中の変更・取得漏れを確認してください。')
        categories = set()
        unsupported = False
        permission_count = 0
        if permissions is not None:
            for resource, entries in permissions.items():
                for grant in entries:
                    category, label, recognized = grant_info(resource, grant)
                    categories.add(category)
                    unsupported |= not recognized
                    permission_count += 1
                    grants.append({'policy_id': policy['id'], 'policy_name': policy['name'], 'category': category,
                                   'resource': resource, 'operation': grant.get('operation'),
                                   'label': label, 'recognized': recognized, 'grant': grant})
                    if not recognized:
                        flag(policy, 'unrecognized_permission', resource + 'に未対応の値・条件があります。原データを保持し、意味を推測しません。')
                        continue
                    op = grant['operation']
                    # These are explicit configuration indicators, not vulnerability judgments.
                    broad = (resource == 'Databases' and op == 'manage'
                             or resource == 'Authentications' and op in ('full', 'use')
                             or resource in ('WorkflowProject', 'MasterSegmentConfigs', 'Journeys', 'TrafficControls')
                             or resource == 'Segmentation' and op == 'full'
                             or resource == 'LlmProject' and op == 'full')
                    if broad:
                        flag(policy, 'broad_scope', label + '。全体・複数対象への設定が業務に必要か確認してください。')
                    if resource == 'Databases' and op == 'download' or resource == 'Destinations' or resource == 'LlmProject' and op.startswith('publish_'):
                        flag(policy, 'export_or_publish', label + '。データ持ち出し・公開の用途と承認を確認してください。')
                    if resource in ('WorkflowProject', 'WorkflowProjectLevel') and op in ('run', 'edit'):
                        flag(policy, 'workflow_execution', label + '。処理の実行用キー・外部送信・本番への影響を別途確認してください。')
                    if resource in ('MasterSegmentColumn', 'MasterSegmentAllColumns'):
                        flag(policy, 'audience_visibility', label + '。PII指定でもActivation出力は可能です。Clear/PII/Blockedと既定値・他ポリシーを確認してください。')
                    if resource == 'RawDataAccess':
                        flag(policy, 'raw_data', label + '。AIプロジェクト権限・元データの列制御は別途確認してください。')
            if not permission_count:
                flag(policy, 'no_explicit_grants', '通常権限に明示設定がありません。既定許可や列制御もあるため、無権限とは判定しません。')
        if columns is not None:
            if columns:
                categories.add('column')
            for rule in columns:
                scope = rule.get('scope')
                if scope is not None and not (isinstance(scope, dict) and scope.get('type') == 'db'
                        and isinstance(scope.get('names'), list) and scope['names']
                        and all(isinstance(x, str) for x in scope['names'])):
                    flag(policy, 'unrecognized_column', '未対応の列スコープです。原データを確認してください。')
                    unsupported = True
                if set(rule) - {'tags', 'except', 'masking', 'scope'} or not isinstance(rule.get('tags'), list) or not all(isinstance(x, str) for x in rule.get('tags', [])):
                    flag(policy, 'unrecognized_column', '未対応の列ルール構造です。原データを確認してください。')
                    unsupported = True
                if rule.get('except') is True:
                    flag(policy, 'column_complement', '列タグの「指定以外を許可」があります。denyではなく、未タグ・将来追加のタグも対象になり得ます。')
                elif rule.get('except') is not None and type(rule['except']) is not bool:
                    flag(policy, 'unrecognized_column', 'exceptの型が未対応です。原データを確認してください。')
                    unsupported = True
                if rule.get('masking') == 'hash':
                    flag(policy, 'column_masking', 'ハッシュによる列マスクがあります。他のViewやDB Full/Editとの組合せを確認してください。匿名化の保証ではありません。')
                elif rule.get('masking') is not None:
                    flag(policy, 'unrecognized_column', '未対応のマスク方式です。原データを確認してください。')
                    unsupported = True
            if permissions is not None and not unsupported:
                signature = serial(canonical({'permissions': {k: v for k, v in permissions.items() if v},
                                              'column_permissions': columns}))
                duplicate_groups[signature].append(policy['id'])
        state = '取得済み' if all(s['status'] == 'ok' for s in policy['sections'].values()) else '一部未取得'
        summaries.append({'id': policy['id'], 'name': policy['name'], 'description': policy['description'],
                          'collection_state': state, 'categories': sorted(categories),
                          'explicit_grant_count': permission_count if permissions is not None else None,
                          'column_rule_count': len(columns) if columns is not None else None,
                          'users_listed_count': policy['user_count'],
                          'users_observed_count': len(users) if users is not None else None,
                          'assignments_status': policy['sections']['users']['status']})
    duplicates = [ids for ids in duplicate_groups.values() if len(ids) > 1]
    by_id = {p['id']: p for p in policies}
    for ids in duplicates:
        for policy_id in ids:
            flag(by_id[policy_id], 'same_explicit_definition', '明示した通常権限と列ルールが同じポリシーがあります（ID ' + ', '.join(ids) + '）。自動統合はしません。')
    shared = [{'user_id': user_id, 'policy_ids': ids} for user_id, ids in sorted(user_policies.items()) if len(ids) > 1]
    for row in shared:
        for policy_id in row['policy_ids']:
            flag(by_id[policy_id], 'multiple_assignments', 'ユーザーID ' + row['user_id'] + 'に複数ポリシーが割当済みです。制限が広い許可で緩和されないか確認してください。')
    counts = {
        'policies_listed': len(policies),
        'fully_collected_policies': sum(s['collection_state'] == '取得済み' for s in summaries),
        'partially_collected_policies': sum(s['collection_state'] != '取得済み' for s in summaries),
        'confirmed_zero_assignment_policies': sum(s['users_observed_count'] == 0 for s in summaries),
        'observed_distinct_users': len(user_policies),
        'users_with_multiple_observed_policies': len(shared),
        'same_explicit_definition_groups': len(duplicates),
        'policies_with_broad_scope': len({f['policy_id'] for f in findings if f['code'] == 'broad_scope'}),
    }
    return {'schema_version': 1, 'kind': 'pbp_inventory_report', 'target': snapshot['target'],
            'source': snapshot['source'], 'collection': snapshot['collection'], 'snapshot_sha256': digest(snapshot),
            'counts': counts, 'policies': summaries, 'grants': grants, 'findings': findings,
            'same_explicit_definition_groups': duplicates, 'users_with_multiple_policies': shared,
            'limitations': LIMITATIONS}


def text(value):
    return '' if value is None else value if isinstance(value, str) else serial(value)


def tables(snapshot, report):
    rows = [['項目', '内容'], ['資料', 'PBP既存ポリシー棚卸し（変更なし）'],
            ['リージョン', snapshot['target']['region']], ['アカウントID', snapshot['target']['account_id']],
            ['取得開始', snapshot['collection']['started_at']], ['取得終了', snapshot['collection']['finished_at']],
            ['取得元', snapshot['source']], ['スナップショットSHA-256', report['snapshot_sha256']]]
    labels = {'policies_listed': '取得一覧のポリシー数', 'fully_collected_policies': '詳細を取得できたポリシー数',
              'partially_collected_policies': '一部詳細が未取得', 'confirmed_zero_assignment_policies': '割当0人を確認',
              'observed_distinct_users': '確認できた利用者ID数', 'users_with_multiple_observed_policies': '複数割当の利用者ID数',
              'same_explicit_definition_groups': '同じ明示定義のグループ数', 'policies_with_broad_scope': '全体・複数対象の設定あり'}
    rows += [[labels[k], str(v)] for k, v in report['counts'].items()]
    rows += [['制約', value] for value in LIMITATIONS] + [['作成支援', 'Treasure Work']]
    policies = [['ID', 'ポリシー名', '説明', '取得状況', '設定分野', '明示権限件数', '列ルール数', '一覧の割当人数', '確認できた割当人数']]
    for p in report['policies']:
        policies.append([p['id'], p['name'], p['description'], p['collection_state'],
                         ', '.join(CATEGORIES.get(c, '要手動確認') for c in p['categories']),
                         *['未取得' if p[k] is None else str(p[k]) for k in
                           ('explicit_grant_count', 'column_rule_count', 'users_listed_count', 'users_observed_count')]])
    matrix = [['分野', '設定項目', 'API種別', '操作'] + [p['name'] + ' (ID ' + p['id'] + ')' for p in snapshot['policies']]]
    for control in controls():
        row = [CATEGORIES[control['category']], control['label'], control['resource'], control['operation']]
        for p in snapshot['policies']:
            perms = section(p, 'permissions')
            if perms is None:
                row.append('未取得（不明）')
            else:
                items = [g for g in perms.get(control['resource'], []) if g.get('operation') == control['operation']]
                row.append('\n'.join(serial(g) for g in items) if items else '未指定（拒否の意味ではない）')
        matrix.append(row)
    details = [['ポリシーID', 'ポリシー名', '分野', '権限の説明', 'API種別', '操作', '取得した条件（JSON）', '解釈']]
    for g in report['grants']:
        details.append([g['policy_id'], g['policy_name'], CATEGORIES.get(g['category'], '要手動確認'), g['label'],
                        g['resource'], text(g['operation']), serial(g['grant']), '対応済み' if g['recognized'] else '要手動確認'])
    columns = [['ポリシーID', 'ポリシー名', '状態', 'タグ', 'except', 'masking', 'DBスコープ', '完全な列ルール（JSON）']]
    users = [['ユーザーID', 'ポリシーID', 'ポリシー名', '状態']]
    for p in snapshot['policies']:
        data = section(p, 'column_permissions')
        if data is None or not data:
            columns.append([p['id'], p['name'], '未取得（不明）' if data is None else '明示ルールなし（既定動作を確認）', '', '', '', '', ''])
        for rule in data or []:
            columns.append([p['id'], p['name'], '取得済み', text(rule.get('tags')), text(rule.get('except')),
                            text(rule.get('masking')), text(rule.get('scope')), serial(rule)])
        data = section(p, 'users')
        if data is None or not data:
            users.append(['', p['id'], p['name'], '未取得（不明）' if data is None else '取得時点で割当0人'])
        for user in data or []:
            users.append([user['user_id'], p['id'], p['name'], '取得時点の割当（直接権限・ユーザー種別は未確認）'])
    checks = [['ポリシーID', 'ポリシー名', '確認項目コード', '説明（問題の確定ではありません）']]
    checks += [[f[k] for k in ('policy_id', 'policy_name', 'code', 'message')] for f in report['findings']]
    sources = [['資料', '参照先'], ['元データ', 'inventory.json（別名の場合は入力JSON）'],
               ['API仕様', SPEC['source']], ['機能の制約', 'references/inventory.md'], ['仕様の参照範囲', 'references/sources.md']]
    result = [('概要', rows, 1), ('ポリシー一覧', policies, 1), ('権限マトリクス', matrix, 1),
              ('権限明細', details, 1), ('カラム制御', columns, 1), ('割当状況', users, 1), ('確認ポイント', checks, 1), ('出典', sources, 1)]
    # Excel has a cell text limit. Full original values remain in snapshot/summary JSON.
    return [(name, [[text(v) if len(text(v)) <= 30000 else text(v)[:29900] +
                    '…（Excelセル上限のため省略。完全な値は元snapshot JSONを参照）' for v in row] for row in data], header)
            for name, data, header in result]


def md_escape(value):
    value = text(value)
    for char in ('&', '<', '>'):
        value = value.replace(char, {'&': '&amp;', '<': '&lt;', '>': '&gt;'}[char])
    for char in ('\\', '`', '*', '_', '[', ']', '|', '#'):
        value = value.replace(char, '\\' + char)
    return value.replace('\n', ' / ').replace('\r', '')


def markdown(report):
    c = report['counts']
    lines = ['# PBP既存ポリシーの状況', '',
             f"対象：{md_escape(report['target']['region'])} / account {md_escape(report['target']['account_id'])}",
             '取得期間：' + md_escape(report['collection']['started_at']) + ' 〜 ' + md_escape(report['collection']['finished_at']),
             '取得元：' + md_escape(report['source']), '',
             f"- 一覧 {c['policies_listed']}件（詳細取得済み {c['fully_collected_policies']}件、一部未取得 {c['partially_collected_policies']}件）",
             f"- 全体・複数対象の設定があるポリシー {c['policies_with_broad_scope']}件（過剰権限の断定ではありません）",
             f"- 割当0人を確認 {c['confirmed_zero_assignment_policies']}件（未使用とは断定しません）",
             f"- 同じ明示定義 {c['same_explicit_definition_groups']}グループ、複数割当の利用者ID {c['users_with_multiple_observed_policies']}件", '',
             '## ポリシー別の概要', '', '| ID | ポリシー名 | 主な設定分野 | 割当人数（確認分） | 詳細取得 |', '|---|---|---|---|---|']
    for p in report['policies']:
        count = '未取得' if p['users_observed_count'] is None else str(p['users_observed_count'])
        lines.append('| ' + ' | '.join(md_escape(v) for v in (p['id'], p['name'], ', '.join(CATEGORIES.get(x, '要手動確認') for x in p['categories']), count, p['collection_state'])) + ' |')
    lines += ['', '## 確認ポイント（自動変更は行いません）', '']
    for f in report['findings']:
        lines.append('- ' + md_escape(f['policy_name']) + '（ID ' + f['policy_id'] + '）：' + md_escape(f['message']))
    if not report['findings']:
        lines.append('- この棚卸しのルールで抽出された項目はありません。安全・無権限を保証する意味ではありません。')
    lines += ['', '## 判定範囲と未確認事項', ''] + ['- ' + v for v in LIMITATIONS]
    lines += ['', 'スナップショットSHA-256：`' + report['snapshot_sha256'] + '`', '', '作成支援：Treasure Work', '']
    return '\n'.join(lines)


def write_private(path, content):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--snapshot', required=True)
    parser.add_argument('--output-dir', required=True, help='A new report subdirectory; never overwrite')
    args = parser.parse_args(argv)
    snapshot = load_snapshot(args.snapshot)
    report = analyze(snapshot)
    output = Path(args.output_dir)
    if not output.parent.is_dir():
        raise ValueError('Parent output directory must already exist')
    output.mkdir(mode=0o700, exist_ok=False)
    write_private(output / 'summary.json', json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    write_private(output / 'summary.md', markdown(report))
    result_tables = tables(snapshot, report)
    write_xlsx(output / 'inventory.xlsx', result_tables)
    (output / 'inventory.xlsx').chmod(0o600)
    payload = {'valueInputOption': 'RAW', 'snapshot_sha256': report['snapshot_sha256'],
               'sheets': [{'title': name, 'header_row': header, 'values': rows} for name, rows, header in result_tables]}
    write_private(output / 'sheets.json', json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'output_dir': str(output.resolve()), 'counts': report['counts'], 'remote_writes': 0}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, TypeError, KeyError):
        print('ERROR: Inventory report was not completed. Check snapshot schema and use a new output directory; no remote changes were made.', file=sys.stderr)
        raise SystemExit(1)
