"""All tests are offline and use temporary files or explicitly fictitious fixtures."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import audit_state as a
import export_report as x


def inventory():
    return a.read_json(ROOT / 'examples/inventory.json')


def initial():
    state = a.new_state('fictitious-account', 'fictitious-region')
    a.import_inventory(state, inventory())
    return state


def demo():
    return a.read_json(ROOT / 'examples/demo_snapshot.json')


def patch(state, stage='sample', status='complete', **changes):
    t = state['tables'][0]
    result = dict(target=state['target'], database=t['database'], name=t['name'], table_id=t['table_id'],
                  schema_fingerprint=t['schema_fingerprint'], stage=stage, status=status, evidence=['synthetic:test'])
    result.update(changes)
    return result


class StateTests(unittest.TestCase):
    def test_demo_valid_and_truthful_partial_count(self):
        state = demo(); a.validate(state)
        self.assertEqual(a.summary(state)['completed_tables'], 1)
        self.assertEqual(a.summary(state, ['demo_beta'])['completed_tables'], 0)
        self.assertEqual(a.summary(state)['known_present_tables'], 2)

    def test_resume_same_inventory_keeps_progress(self):
        state = demo(); previous = deepcopy(state['tables'])
        a.import_inventory(state, inventory())
        for before, after in zip(previous, state['tables']):
            self.assertEqual(before['columns'], after['columns'])
            self.assertEqual(before['stages']['classification'], after['stages']['classification'])
        self.assertTrue(x.fresh_test(state, a.read_json(ROOT / 'examples/metadata-update.json')['collections']['engine_tests']['items'][0]))

    def test_recreated_table_invalidates_all_downstream(self):
        state = demo(); incoming = inventory(); incoming['tables'][0]['table_id'] = 'fictitious-recreated'
        a.import_inventory(state, incoming); a.validate(state)
        t = state['tables'][0]
        self.assertTrue(all(t['stages'][s]['status'] == 'unknown' for s in a.STAGES[1:]))
        self.assertEqual(t['columns'][1]['tags'], [])
        self.assertEqual(t['columns'][1]['classification']['status'], 'unknown')
        self.assertEqual(a.summary(state)['completed_tables'], 0)
        self.assertEqual(state['collections']['engine_tests']['items'][0]['status'], 'not_run')

    def test_schema_change_invalidates_even_same_id(self):
        state = demo(); incoming = inventory(); old = state['tables'][0]['schema_fingerprint']
        incoming['tables'][0]['columns'][1]['type'] = 'array<string>'
        a.import_inventory(state, incoming)
        self.assertNotEqual(state['tables'][0]['schema_fingerprint'], old)
        self.assertEqual(state['tables'][0]['stages']['verification']['status'], 'unknown')
        self.assertEqual(state['tables'][0]['verification'], [])

    def test_schema_revert_does_not_revive_old_engine_test(self):
        state = demo(); incoming = inventory(); incoming['tables'][0]['columns'][1]['type'] = 'long'
        a.import_inventory(state, incoming); a.import_inventory(state, inventory())
        self.assertFalse(x.fresh_test(state, state['collections']['engine_tests']['items'][0]))

    def test_account_and_region_mismatch(self):
        for field in ('account_id', 'region'):
            state = initial(); incoming = inventory(); incoming['target'][field] = 'fictitious-other'
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                a.import_inventory(state, incoming)
            p = patch(state); p['target'] = dict(state['target'], **{field: 'fictitious-other'})
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                a.update(state, p)

    def test_partial_and_error_inventory_do_not_remove_missing_tables(self):
        for status in ('partial', 'error'):
            state = demo(); incoming = inventory(); incoming['tables'] = []; incoming['status'] = status
            a.import_inventory(state, incoming); a.validate(state)
            self.assertTrue(all(t['present'] for t in state['tables']))
            self.assertEqual(state['inventory']['status'], status)

    def test_complete_inventory_marks_missing_table_stale(self):
        state = demo(); incoming = inventory(); incoming['tables'] = incoming['tables'][1:]
        a.import_inventory(state, incoming); a.validate(state)
        self.assertFalse(state['tables'][0]['present'])
        self.assertEqual(a.summary(state)['known_present_tables'], 1)
        self.assertEqual(state['tables'][0]['columns'][1]['tags'], [])

    def test_database_filter_does_not_remove_other_db(self):
        state = demo(); beta = deepcopy(state['tables'][1]); incoming = inventory(); incoming['tables'] = []
        a.import_inventory(state, incoming, ['demo_alpha'])
        self.assertEqual(state['tables'][1], beta)
        self.assertFalse(state['tables'][0]['present'])
        self.assertEqual(state['inventory']['databases'], ['demo_alpha'])
        with self.assertRaisesRegex(ValueError, 'outside'):
            a.update(state, dict(patch(initial()), database='demo_beta', name='events'), ['demo_alpha'])

    def test_stale_patch_rejected(self):
        state = initial()
        for field in ('table_id', 'schema_fingerprint'):
            with self.assertRaisesRegex(ValueError, 'Stale'):
                a.update(state, patch(state, **{field: 'fictitious-stale'}))

    def test_unknown_is_not_clear_and_incomplete_cannot_finish(self):
        state = initial()
        self.assertEqual(state['tables'][0]['columns'][0]['classification']['status'], 'unknown')
        with self.assertRaisesRegex(ValueError, 'Incomplete column'):
            a.update(state, patch(state)); a.validate(state)
        state = initial()
        p = patch(state, 'classification', 'pending', columns=[{'name':'time','classification':dict(a.mark('clear',['synthetic:bad-clear']),candidates=[])}])
        with self.assertRaisesRegex(ValueError, 'Clear requires'):
            a.update(state, p); a.validate(state)

    def test_partial_column_error_remains_pending(self):
        state = initial()
        p = patch(state, status='error', columns=[{'name':'time','sample':a.mark('complete',['synthetic:ok'])}, {'name':'contact_token','sample':a.mark('error',['synthetic:error'])}])
        a.update(state, p); a.validate(state)
        self.assertEqual(a.summary(state)['stages']['sample']['error'], 1)
        self.assertEqual(a.summary(state)['completed_tables'], 0)

    def test_upstream_update_invalidates_downstream_and_observations(self):
        state = demo()
        a.update(state, patch(state, 'sample', 'pending'))
        self.assertEqual(state['tables'][0]['stages']['verification']['status'], 'unknown')
        self.assertEqual(state['tables'][0]['columns'][1]['classification']['status'], 'unknown')
        self.assertFalse(x.fresh_test(state, state['collections']['engine_tests']['items'][0]))

    def test_failed_verification_cannot_count_complete(self):
        state = demo(); state['tables'][0]['verification'][0]['status'] = 'fail'
        with self.assertRaisesRegex(ValueError, 'Incomplete verification'):
            a.summary(state)

    def test_raw_fields_rejected_at_multiple_levels(self):
        for location in ('column', 'sample', 'candidate', 'root'):
            state = demo()
            dest = {'root':state, 'column':state['tables'][0]['columns'][1], 'sample':state['tables'][0]['columns'][1]['sample'],
                    'candidate':state['tables'][0]['columns'][1]['classification']['candidates'][0]}[location]
            dest['raw_samples'] = ['FORBIDDEN_RAW_VALUE']
            with self.assertRaisesRegex(ValueError, 'Unsupported fields'):
                a.validate(state)

    def test_atomic_save_preserves_existing_on_failed_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'audit.json'; state = demo(); a.save(path, state, initial=True)
            before = path.read_bytes(); state['tables'][0]['stages']['sample']['status'] = 'error'
            with self.assertRaises(ValueError):
                a.save(path, state)
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(FileExistsError):
                a.save(path, demo(), initial=True)
            self.assertEqual(path.read_bytes(), before)

    def test_collection_updates_invalidate_observations_without_new_tests(self):
        state=demo(); collection=deepcopy(state['collections']['assignments'])
        a.update(state, {'target':state['target'],'collections':{'assignments':collection}})
        self.assertEqual(state['collections']['engine_tests']['items'][0]['status'],'not_run')
        self.assertEqual(a.summary(state)['completed_tables'],0)
        a.validate(state)

    def test_verification_patch_preserves_passed_engine_observations(self):
        state=demo()
        a.update(state,patch(state,'verification','complete',items=deepcopy(state['tables'][0]['verification'])))
        self.assertTrue(x.fresh_test(state,state['collections']['engine_tests']['items'][0]))
        self.assertEqual(a.summary(state)['completed_tables'],1)

    def test_failed_engine_test_invalidates_completion(self):
        state=demo(); tests=deepcopy(state['collections']['engine_tests']); tests['items'][0]['status']='fail'
        a.update(state,{'target':state['target'],'collections':{'engine_tests':tests}})
        self.assertEqual(a.summary(state)['completed_tables'],0)
        state=demo(); state['collections']['engine_tests']['items'][0]['status']='fail'
        with self.assertRaisesRegex(ValueError,'bound engine tests'):
            a.validate(state)

    def test_collected_rules_must_explicitly_include_array(self):
        state=demo(); del state['collections']['policies']['items'][0]['rules']
        with self.assertRaisesRegex(ValueError,'explicit rules'):
            a.validate(state)

    def test_duplicate_or_unevidenced_db_grants_rejected(self):
        state=demo(); grants=state['collections']['database_permissions']['items']; grants.append(deepcopy(grants[0]))
        with self.assertRaisesRegex(ValueError,'Duplicate database_permissions'):
            a.validate(state)
        state=demo(); state['collections']['database_permissions']['items'][0]['evidence']=[]
        with self.assertRaisesRegex(ValueError,'require evidence'):
            a.validate(state)

    def test_writer_lock_rejects_concurrent_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'audit.json'
            with a.lock(path):
                with self.assertRaises(FileExistsError):
                    with a.lock(path):
                        pass
            self.assertFalse(Path(str(path) + '.lock').exists())

    def test_cli_resume_validate_pending_account_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'audit.json'
            common = ['--state',str(path),'--account','fictitious-account','--region','fictitious-region']
            def run(command, *extra):
                return subprocess.run([sys.executable,'-B','-I',str(ROOT/'scripts/audit_state.py'),command]+common+list(extra),capture_output=True,text=True)
            self.assertEqual(run('init').returncode, 0)
            self.assertEqual(run('import-inventory','--input',str(ROOT/'examples/inventory.json')).returncode, 0)
            result = run('pending','--database','demo_alpha'); self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)['pending'][0]['stage'], 'sample')
            self.assertEqual(run('update','--input',str(ROOT/'examples/sample-update.json')).returncode, 0)
            self.assertEqual(run('validate').returncode, 0)
            before = path.read_bytes()
            self.assertNotEqual(run('update','--input',str(ROOT/'examples/inventory.json')).returncode, 0)
            self.assertEqual(path.read_bytes(), before)
            self.assertNotEqual(run('report','--account','fictitious-other').returncode, 0)


class ReportTests(unittest.TestCase):
    def test_no_clobber_and_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'audit.xlsx'; tables = x.build_tables(demo())
            self.assertEqual(x.write_xlsx(path,tables), path.resolve())
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                x.write_xlsx(path,tables)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(x.write_xlsx(path,tables,True).name,'audit_v002.xlsx')
            self.assertEqual(x.write_xlsx(path,tables,True).name,'audit_v003.xlsx')

    def test_formula_injection_xml_controls_and_all_parts_parse(self):
        state = demo(); payloads = ['=1+1','+cmd','-1+1','@SUM(A1:A2)','\t=1+1','\x00bad\x0b\ud800text￾']
        state['unresolved'] = payloads
        with tempfile.TemporaryDirectory() as tmp:
            path = x.write_xlsx(Path(tmp)/'audit.xlsx',x.build_tables(state))
            with ZipFile(path) as z:
                for name in z.namelist():
                    parsed = ET.fromstring(z.read(name))
                    self.assertFalse(parsed.findall('.//{*}f'))
                xml = z.read('xl/worksheets/sheet10.xml').decode()
                for payload in payloads[:5]:
                    self.assertIn(payload, xml)
                self.assertIn('badtext',xml); self.assertNotIn('\x00',xml)
                self.assertNotIn('vbaProject', ' '.join(z.namelist()))

    def test_scope_none_masked_view_and_effective_unknown(self):
        tables = dict(x.build_tables(demo()))
        rules = tables['ポリシールール'][1:]
        self.assertEqual([r[7] for r in rules],['database','database','unscoped'])
        self.assertEqual([r[9] for r in rules],['Masked','None','View'])
        matrix = tables['利用者×タグ×DB'][1:]
        self.assertTrue(all(r[7] == 'unknown' for r in matrix))
        alpha = next(r for r in matrix if r[:4] == ['fictitious-user-a','demo-contact','demo_alpha','tag'])
        beta = next(r for r in matrix if r[:4] == ['fictitious-user-a','demo-contact','demo_beta','tag'])
        self.assertIn('Masked',alpha[6]); self.assertNotIn('None',alpha[6])
        self.assertEqual(alpha[11:13], ['query','Masked']); self.assertEqual(beta[11:13], ['edit','None'])
        self.assertIn('fictitious-policy-a/rule[1]',alpha[14])
        self.assertIn('Masked',alpha[8])
        self.assertTrue(any(r[3] == 'untagged' for r in matrix))
        self.assertTrue(any(r[3] == 'time_exception' for r in matrix))

    def test_uncollected_assignments_never_mean_denied(self):
        state = demo(); state['collections']['assignments'] = dict(a.mark(),items=[])
        matrix = dict(x.build_tables(state))['利用者×タグ×DB'][1:]
        self.assertTrue(all(r[7] == 'unknown' and r[4] == 'unknown' for r in matrix))
        self.assertTrue(all('unknown' in r[6] for r in matrix))

    def test_except_rule_is_represented_without_inferred_access(self):
        state = demo(); rule = state['collections']['policies']['items'][0]['rules'][0]
        rule.update(tags=['fictitious-other-tag'], **{'except':True}); rule.pop('stated_access')
        tables = dict(x.build_tables(state))
        self.assertTrue(tables['ポリシールール'][1][5])
        row = next(r for r in tables['利用者×タグ×DB'][1:] if r[:3] == ['fictitious-user-a','demo-contact','demo_alpha'])
        self.assertIn('unknown',row[6]); self.assertEqual(row[7],'unknown')

    def test_stale_test_not_reported_as_current_result(self):
        state = demo(); test = state['collections']['engine_tests']['items'][0]
        test['schema_fingerprint'] = 'fictitious-stale'
        tables = dict(x.build_tables(state))
        row = next(r for r in tables['利用者×タグ×DB'][1:] if r[:3] == ['fictitious-user-a','demo-contact','demo_alpha'])
        self.assertEqual(row[8],'not_run/unknown')
        self.assertEqual(tables['検証'][-1][10], 'stale/incomplete/not_pass')

    def test_snapshot_raw_samples_rejected_not_copied(self):
        state = demo(); state['tables'][0]['columns'][1]['sample']['values'] = ['FORBIDDEN_RAW_VALUE']
        with self.assertRaises(ValueError):
            x.build_tables(state)
        self.assertEqual(x.cell({'values':['FORBIDDEN_RAW_VALUE']}),'')

    def test_expectation_admin_owner_and_time_are_not_computed(self):
        state=demo(); rows=dict(x.build_tables(state))['利用者×タグ×DB'][1:]
        admin=next(r for r in rows if r[:3]==['fictitious-user-b','demo-contact','demo_alpha'])
        self.assertEqual(admin[12],'要確認(Admin/Owner)')
        time=next(r for r in rows if r[0]=='fictitious-user-a' and r[3]=='time_exception')
        self.assertEqual(time[12],'要確認(time例外)')
        state['collections']['users']['items'][0]['owner']=True
        row=dict(x.build_tables(state))['利用者×タグ×DB'][1]
        self.assertEqual(row[12],'要確認(Admin/Owner)')

    def test_expectation_uncollected_inputs_unknown(self):
        for collection in ('users','tags','policies','assignments','database_permissions'):
            state=demo(); state['collections'][collection]['status']='unknown'
            expected, _, reason, _=x.expectation(state,state['collections']['users']['items'][0],'demo-contact','tag','demo_alpha',{})
            self.assertEqual(expected,'Unknown'); self.assertIn(collection,reason)
        state=demo(); policies={p['policy_id']:p for p in state['collections']['policies']['items']}
        policies['fictitious-policy-a']['rules_status']='unknown'
        result=x.expectation(state,state['collections']['users']['items'][0],'demo-contact','tag','demo_alpha',policies)
        self.assertEqual(result[0],'Unknown'); self.assertIn('fictitious-policy-a',result[2])

    def test_expectation_multi_policy_max_and_unscoped_rule(self):
        state=demo(); state['collections']['assignments']['items'].append({'user_id':'fictitious-user-a','policy_id':'fictitious-policy-b','evidence':['synthetic:multi']})
        rows=dict(x.build_tables(state))['利用者×タグ×DB'][1:]
        for db in ('demo_alpha','demo_beta'):
            row=next(r for r in rows if r[:3]==['fictitious-user-a','demo-contact',db])
            self.assertEqual(row[12],'View'); self.assertEqual(row[7],'unknown')
            self.assertIn('fictitious-policy-b/rule[1]',row[14])

    def test_except_includes_untagged_and_no_match_is_none(self):
        rows=dict(x.build_tables(demo()))['利用者×タグ×DB'][1:]
        alpha=next(r for r in rows if r[:3]==['fictitious-user-a','未タグ','demo_alpha'])
        beta=next(r for r in rows if r[:3]==['fictitious-user-a','未タグ','demo_beta'])
        self.assertEqual(alpha[12],'None'); self.assertEqual(beta[12],'View')

    def test_missing_db_permission_and_unknown_masking_are_unknown(self):
        state=demo(); state['collections']['database_permissions']['items']=[]
        rows=dict(x.build_tables(state))['利用者×タグ×DB'][1:]
        self.assertEqual(rows[0][12],'Unknown'); self.assertEqual(rows[0][11],'unknown')
        state=demo(); state['collections']['policies']['items'][0]['rules'][0]['masking']='unrecognized'
        self.assertEqual(dict(x.build_tables(state))['利用者×タグ×DB'][1][12],'Unknown')

    def test_db_none_is_independent_and_limits_expectation(self):
        state=demo(); state['collections']['users']['items'][1]['admin']=False
        rows=dict(x.build_tables(state))['利用者×タグ×DB'][1:]
        row=next(r for r in rows if r[:3]==['fictitious-user-b','demo-contact','demo_beta'])
        self.assertEqual(row[11:13],['none','None']); self.assertIn('View',row[13])
        row=next(r for r in rows if r[:3]==['fictitious-user-b','demo-contact','demo_alpha'])
        self.assertEqual(row[12],'View')

    def test_no_unknown_object_can_create_formula_or_raw_content(self):
        xml = x.sheet_xml([['=HYPERLINK("invalid")', {'raw_sample':'FORBIDDEN_RAW_VALUE'}]])
        self.assertNotIn('FORBIDDEN_RAW_VALUE',xml)
        self.assertEqual(len(ET.fromstring(xml).findall('.//{*}f')),0)


if __name__ == '__main__':
    unittest.main()
