#!/usr/bin/env python3
"""Offline tests for the read-only release checker. No live network requests."""
from datetime import datetime, timezone
import io
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('security_updates', PLUGIN / 'scripts/check-security-updates.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)
NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)


def inventory():
    return {'version_checked_at': '2026-12-03T22:26:00+00:00',
            'source_patch_applied_on': '2026-12-04',
            'last_vulnerability_audit': {'reviewed_on': '2026-12-04', 'counts': {'high': 0}},
            'npm': [{'name': 'tar', 'adopted': '8.1.2', 'latest': '8.1.2',
                     'latest_released_at': '2026-12-03T20:35:34Z'}],
            'node': [{'major': '24', 'minimum': 'v24.22.3', 'latest': 'v24.23.0',
                      'latest_released_at': '2026-11-30'}]}


class SecurityUpdateTests(unittest.TestCase):
    def test_offline_does_not_request_network_or_claim_audit(self):
        with patch.object(checker, 'fetch_json', side_effect=AssertionError('Unexpected network')):
            report, code = checker.check(inventory(), now=NOW)
        self.assertEqual(code, 0)
        self.assertEqual(report['check_type'], 'versions_only_not_a_vulnerability_audit')
        self.assertEqual(report['runtime_installed_at'], None)
        self.assertIn('No vulnerability/signature audit was re-run.', checker.markdown(report))

    def test_online_difference_is_review_not_a_cve_verdict(self):
        def get(url):
            if 'nodejs.org' in url:
                return [{'version': 'v24.24.0', 'date': '2026-12-04'}]
            return {'dist-tags': {'latest': '8.2.0'}, 'time': {'8.2.0': '2026-12-04T00:00:00Z'}}
        with patch.object(checker, 'fetch_json', side_effect=get):
            report, code = checker.check(inventory(), online=True, now=NOW)
        self.assertEqual(code, 1)
        self.assertEqual(report['npm'][0]['status'], 'latest_differs_review_required')
        self.assertEqual(report['node'][0]['latest'], 'v24.24.0')

    def test_failed_latest_fetch_is_unknown_not_snapshot_success(self):
        with patch.object(checker, 'fetch_json', side_effect=OSError('Simulated offline')):
            report, code = checker.check(inventory(), online=True, now=NOW)
        self.assertEqual(code, 2)
        self.assertEqual(report['npm'][0]['latest'], None)
        self.assertEqual(report['npm'][0]['status'], 'unknown')
        self.assertEqual(report['node'][0]['latest'], None)

    def test_unknown_package_is_rejected_before_any_network(self):
        data = inventory()
        data['npm'][0]['name'] = '@private-example/internal-package'
        with patch.object(checker, 'fetch_json') as network:
            with self.assertRaises(ValueError):
                checker.check(data, online=True, now=NOW)
            network.assert_not_called()

    def test_stale_snapshot_is_incomplete_not_safe(self):
        data = inventory()
        data['version_checked_at'] = '2026-11-01T00:00:00+00:00'
        report, code = checker.check(data, now=NOW)
        self.assertTrue(report['snapshot_stale'])
        self.assertEqual(code, 2)

    def test_runtime_does_not_read_keys_execute_config_or_query_private_names(self):
        with tempfile.TemporaryDirectory(prefix='tdx-version-tests-') as folder:
            root = Path(folder)
            runtime = root / 'runtime'
            runtime.mkdir()
            lock = {'packages': {'node_modules/tar': {'version': '8.1.2'},
                                 'node_modules/@private-example/never-send': {'version': '1.0.0'}}}
            (runtime / 'package-lock.json').write_text(json.dumps(lock))
            (root / 'tdx_key.txt').write_text('DO_NOT_READ_OR_SEND')
            (root / 'tdx_setup.conf').write_text('INSTALLED_AT=2026-12-03T22:00:00Z\nNODE_VERSION=v24.23.0\nIGNORED=$(touch never-execute)\n')
            original_read = Path.read_text
            reads = []
            def read(path, *args, **kwargs):
                reads.append(path.name)
                return original_read(path, *args, **kwargs)
            def get(url):
                self.assertNotIn('private', url)
                if 'nodejs.org' in url:
                    return [{'version': 'v24.23.0', 'date': '2026-11-30'}]
                return {'dist-tags': {'latest': '8.1.2'}, 'time': {'8.1.2': '2026-12-03T20:35:34Z'}}
            with patch.object(checker, 'fetch_json', side_effect=get), patch.object(Path, 'read_text', read):
                report, code = checker.check(inventory(), online=True, runtime=runtime, now=NOW)
            self.assertEqual(code, 0)
            self.assertEqual(report['runtime_installed_at'], '2026-12-03T22:00:00+00:00')
            self.assertNotIn('tdx_key.txt', reads)
            self.assertFalse((root / 'never-execute').exists())
            self.assertEqual(json.loads((runtime / 'package-lock.json').read_text()), lock)

    def test_responses_are_size_bounded(self):
        with patch.object(checker, 'MAX_BYTES', 8), patch.object(checker, 'urlopen', return_value=io.BytesIO(b'x' * 20)):
            with self.assertRaises(ValueError):
                checker.fetch_json('https://registry.npmjs.org/tar')

    def test_node_only_release_change_also_requires_review(self):
        def get(url):
            if 'nodejs.org' in url:
                return [{'version': 'v24.24.0', 'date': '2026-12-04', 'security': True}]
            return {'dist-tags': {'latest': '8.1.2'}, 'time': {'8.1.2': '2026-12-03T20:35:34Z'}}
        with patch.object(checker, 'fetch_json', side_effect=get):
            report, code = checker.check(inventory(), online=True, now=NOW)
        self.assertEqual(code, 1)
        self.assertEqual(report['counts']['node_releases_changed'], 1)
        self.assertEqual(report['node'][0]['latest_security_version'], 'v24.24.0')

    def test_readme_versions_match_inventory(self):
        data = json.loads((PLUGIN / 'references/security-inventory.json').read_text())
        lines = (PLUGIN / 'README.md').read_text().splitlines()
        for row in data['npm']:
            if row['name'] in ('npm', '@treasuredata/tdx'):
                continue
            line = next(line for line in lines if line.startswith('| `' + row['name'] + '` |'))
            self.assertIn(row['adopted'], line, row['name'])
            self.assertIn(row['latest'], line, row['name'])
            self.assertIn(row['latest_released_at'][:10], line, row['name'])

    def test_runtime_reports_top_level_version_not_nested_copy(self):
        with tempfile.TemporaryDirectory(prefix='tdx-version-tests-') as folder:
            runtime = Path(folder) / 'runtime'
            runtime.mkdir()
            lock = {'packages': {'node_modules/chalk': {'version': '6.0.1'},
                                 'node_modules/ora/node_modules/chalk': {'version': '5.6.2'},
                                 'node_modules/tar': {'version': '8.1.9'}}}
            (runtime / 'package-lock.json').write_text(json.dumps(lock))
            versions, _, _ = checker.runtime_versions(runtime)
            self.assertEqual(versions['chalk'], '6.0.1')
            self.assertEqual(versions['tar'], '8.1.9')

    def test_snapshot_matches_actual_override_policy(self):
        data = json.loads((PLUGIN / 'references/security-inventory.json').read_text())
        policy = json.loads((PLUGIN / 'tdx-runtime-package.json').read_text())
        rows = {row['name']: row for row in data['npm']}
        for name, version in policy['overrides'].items():
            self.assertEqual(rows[name]['adopted'], version)
            self.assertEqual(rows[name]['security_patch_applied_on'], '2026-12-17')
        self.assertEqual(rows['@treasuredata/tdx']['adopted'], data['default_tdx'])
        self.assertEqual(set(rows), checker.PUBLIC_NPM_NAMES)


if __name__ == '__main__':
    unittest.main(verbosity=2)
