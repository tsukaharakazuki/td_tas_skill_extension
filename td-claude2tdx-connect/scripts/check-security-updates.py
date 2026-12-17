#!/usr/bin/env python3
"""Read-only release comparison, NOT a vulnerability audit or an updater.

Offline by default. --online requests only fixed public npm names and Node's
release index, never credentials, private package names or TD APIs.
Exit 0: no version difference; 1: version differs (review, not proof of a CVE);
2: partial/unknown data, stale snapshot, or an input error.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote
from urllib.request import Request, urlopen

PUBLIC_NPM_NAMES = frozenset((
    '@treasuredata/tdx', 'npm', 'tar', 'cross-spawn', '@fastify/cors',
    '@modelcontextprotocol/sdk', '@napi-rs/keyring', '@types/json-bigint',
    'chalk', 'cli-table3', 'commander', 'dotenv', 'fastify', 'ignore',
    'json-bigint', 'jsonc-parser', 'ora', 'prompts', 'semver', 'string-width',
    'undici', 'yaml', 'zod',
))
PLUGIN = Path(__file__).resolve().parents[1]
# npm's own version history is large; still cap every public response.
MAX_BYTES = 64 * 1024 * 1024


def fetch_json(url):
    request = Request(url, headers={'User-Agent': 'TreasureWork-security-check/1.0'})
    with urlopen(request, timeout=25) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Response too large')
    return json.loads(data)


def latest_npm(name):
    if name not in PUBLIC_NPM_NAMES:
        raise ValueError('Only the fixed public package allowlist may be queried')
    data = fetch_json('https://registry.npmjs.org/' + quote(name, safe='@'))
    version = data['dist-tags']['latest']
    return version, data['time'][version]


def runtime_versions(runtime):
    root = Path(runtime).expanduser().resolve()
    lock = json.loads((root / 'package-lock.json').read_text(encoding='utf-8'))
    packages = lock.get('packages')
    if not isinstance(packages, dict):
        raise ValueError('A package-lock v2/v3 packages map is required')
    versions = {}
    for name in PUBLIC_NPM_NAMES - {'npm'}:
        # The top-level copy is the version this runtime imports. Nested copies
        # (e.g. an older chalk under another package) are reported only when no
        # top-level copy exists, so they do not look like a pinned-version drift.
        top = packages.get('node_modules/' + name)
        if isinstance(top, dict) and top.get('version'):
            versions[name] = str(top['version'])
            continue
        values = {str(record['version']) for path, record in packages.items()
                  if (path == 'node_modules/' + name or path.endswith('/node_modules/' + name))
                  and isinstance(record, dict) and record.get('version')}
        versions[name] = ', '.join(sorted(values)) if values else None
    installed_at = None
    node_version = None
    config = root.parent / 'tdx_setup.conf'
    if config.is_file():
        # Read only allowlisted fields. Do not source config or read tdx_key.txt.
        for line in config.read_text(encoding='utf-8').splitlines():
            if line.startswith('INSTALLED_AT='):
                try:
                    value = line.partition('=')[2]
                    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
                    if parsed.tzinfo is not None:
                        installed_at = parsed.isoformat()
                except ValueError:
                    pass
            elif line.startswith('NODE_VERSION='):
                value = line.partition('=')[2]
                if re.fullmatch(r'v?\d+\.\d+\.\d+', value):
                    node_version = value
    return versions, installed_at, node_version


def check(inventory, online=False, runtime=None, now=None):
    now = now or datetime.now(timezone.utc)
    checked_at = datetime.fromisoformat(inventory['version_checked_at'].replace('Z', '+00:00'))
    if checked_at.tzinfo is None:
        raise ValueError('Snapshot timestamp must include a timezone')
    errors = []
    rows = []
    adopted = None
    installed_at = None
    installed_node = None
    if runtime:
        adopted, installed_at, installed_node = runtime_versions(runtime)
    names = [row['name'] for row in inventory['npm']]
    if any(name not in PUBLIC_NPM_NAMES for name in names) or len(names) != len(set(names)):
        raise ValueError('Inventory contains unknown or duplicate package names')
    live = {}
    if online:
        def load(name):
            try:
                return name, latest_npm(name), None
            except Exception as exc:
                return name, None, type(exc).__name__
        with ThreadPoolExecutor(max_workers=4) as executor:
            for name, value, error in executor.map(load, names):
                live[name] = value
                if error:
                    errors.append(name + ': latest version unavailable (' + error + ')')
    for entry in inventory['npm']:
        row = dict(entry)
        if adopted is not None:
            # npm is not in the application's dependency lock. Do not pretend
            # the snapshot's npm is the currently installed package manager.
            row['adopted'] = adopted.get(row['name']) if row['name'] != 'npm' else None
        if online:
            value = live.get(row['name'])
            row['latest'], row['latest_released_at'] = value if value else (None, None)
        if not row.get('adopted') or not row.get('latest'):
            row['status'] = 'unknown'
        elif row['adopted'] == row['latest']:
            row['status'] = 'same_version'
        else:
            row['status'] = 'latest_differs_review_required'
        rows.append(row)
    node = [dict(row) for row in inventory['node']]
    for row in node:
        row['snapshot_latest'] = row['latest']
        row['release_changed_since_snapshot'] = False
        if 'security_announcement_date' in row:
            row['security_announcement_date_as_of_snapshot'] = row.pop('security_announcement_date')
    if online:
        try:
            releases = fetch_json('https://nodejs.org/dist/index.json')
            for row in node:
                relevant = [item for item in releases
                            if item['version'].split('.')[0] == 'v' + row['major']]
                match = relevant[0]
                security = next((item for item in relevant if item.get('security')), None)
                row.update(latest=match['version'], latest_released_at=match['date'],
                           release_changed_since_snapshot=match['version'] != row['snapshot_latest'],
                           latest_security_version=security['version'] if security else None,
                           latest_security_released_at=security['date'] if security else None)
        except Exception as exc:
            errors.append('Node release index unavailable (' + type(exc).__name__ + ')')
            for row in node:
                row.update(latest=None, latest_released_at=None)
    stale = not online and (now - checked_at > timedelta(days=7) or checked_at - now > timedelta(days=1))
    unknown = sum(row['status'] == 'unknown' for row in rows)
    differences = sum(row['status'] == 'latest_differs_review_required' for row in rows)
    report = {
        'check_type': 'versions_only_not_a_vulnerability_audit',
        'checked_at': now.isoformat(), 'mode': 'online' if online else 'offline_snapshot',
        'snapshot_checked_at': inventory['version_checked_at'], 'snapshot_stale': stale,
        'adopted_source': 'runtime_lock' if runtime else 'documented_test_bundle',
        'runtime_installed_at': installed_at, 'runtime_node_at_install': installed_node,
        'source_patch_applied_on': inventory['source_patch_applied_on'],
        'last_vulnerability_audit_NOT_rerun': inventory['last_vulnerability_audit'],
        'counts': {'latest_differs': differences, 'unknown': unknown,
                   'node_releases_changed': sum(row['release_changed_since_snapshot'] for row in node)},
        'npm': rows, 'node': node, 'errors': errors,
        'platform_checks': 'OS tools / SaaS / vendor backports require the README manual checklist',
        'warning': 'No packages, files, profiles, schedules or remote systems were modified. '
                   'A matching version is not proof of safety; a difference is not proof of a vulnerability.',
    }
    needs_review = differences or report['counts']['node_releases_changed']
    exit_code = 2 if errors or unknown or stale else (1 if needs_review else 0)
    return report, exit_code


def markdown(report):
    lines = ['# Security version check (NOT a vulnerability audit)', '',
             '- Mode: ' + report['mode'], '- Checked: ' + report['checked_at'],
             '- Snapshot: ' + report['snapshot_checked_at'],
             '- Adopted versions: ' + report['adopted_source'],
             '- Runtime installed at: ' + str(report['runtime_installed_at'] or 'unverified / not supplied'),
             '- No vulnerability/signature audit was re-run.', '',
             '| Package | Adopted | Latest | Latest published (UTC) | Result |',
             '|---|---|---|---|---|']
    for row in report['npm']:
        lines.append('| {name} | {adopted} | {latest} | {latest_released_at} | {status} |'.format(
            **{key: value if value is not None else 'unverified' for key, value in row.items()}))
    lines += ['', '| Node LTS line | Required minimum | Latest | Latest published |', '|---|---|---|---|']
    for row in report['node']:
        lines.append('| {major} | {minimum} | {latest} | {latest_released_at} |'.format(**row))
    if report['snapshot_stale']:
        lines += ['', '**Snapshot is stale: re-check online and review official security advisories.**']
    if report['errors']:
        lines += ['', '## Unverified'] + ['- ' + error for error in report['errors']]
    lines += ['', report['platform_checks'], '', report['warning']]
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--online', action='store_true', help='query only the fixed public npm/Node sources')
    parser.add_argument('--runtime', help='runtime directory containing package-lock.json; never reads API keys')
    parser.add_argument('--json', action='store_true', help='print JSON instead of Markdown')
    args = parser.parse_args(argv)
    try:
        inventory = json.loads((PLUGIN / 'references/security-inventory.json').read_text(encoding='utf-8'))
        report, code = check(inventory, online=args.online, runtime=args.runtime)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        # Do not echo file/config contents, credentials or arbitrary remote error text.
        print('Security version check failed (' + type(exc).__name__ + '); no safety verdict.', file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else markdown(report))
    return code


if __name__ == '__main__':
    sys.exit(main())
