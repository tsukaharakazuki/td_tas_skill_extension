"""Studio is the default. Existing login never triggers real-key fallback."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT/'scripts'))
import policy_api as api
import pbp_model as model
import inventory_fetch as inventory
import studio_session as studio


def ready_plan():
    plan = model.load_plan(ROOT/'examples/sample-plan.json')
    plan['roles'] = plan['roles'][:1]
    plan['tests'] = plan['tests'][:2]
    plan['open_questions'] = []
    plan['status'] = 'reviewed'
    plan['roles'][0]['reviewed_categories'] = list(model.CATEGORIES)
    for r in plan['resources']:
        r['verified'] = True
    model.validate_plan(plan, ready=True)
    return plan


class Session:
    supports_writes = False
    supports_columns = False

    def __init__(self, account):
        self.account = account
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method,path,body))
        if method != 'GET':
            raise AssertionError('No write allowed')
        if path == '/v3/user/show':
            return {'id':1, 'administrator':True}
        if path == '/v3/access_control/users/1':
            return {'user_id':1, 'account_id':self.account}
        policy = {'id':7, 'account_id':self.account, 'name':'existing_readonly', 'description':'', 'user_count':0}
        if path == api.POLICIES:
            return [policy]
        if path == api.POLICIES+'/7':
            return policy
        if path.endswith('/permissions'):
            return {'Databases':[{'operation':'query','ids':'1'}]}
        if path.endswith('/users'):
            return []
        raise api.PolicyError('Unavailable structured section')


class AuthModeTests(unittest.TestCase):
    def test_default_is_studio_even_when_api_key_exists(self):
        with patch.dict(os.environ, {'TD_API_KEY':'DO_NOT_USE_KEY'}), patch.object(api,'APIClient',side_effect=AssertionError('No key fallback')):
            client = api.create_client('ap01')
            self.assertIsInstance(client,studio.StudioSessionClient)
            self.assertFalse(client.supports_writes)

    def test_api_key_requires_explicit_selection(self):
        with patch.object(api,'APIClient') as key_client:
            api.create_client('us01', 'api-key')
            key_client.assert_called_once_with('us01')

    def test_failed_studio_does_not_fallback(self):
        with patch.object(studio,'StudioSessionClient',side_effect=api.PolicyError('session unavailable')), patch.object(api,'APIClient') as key_client:
            with self.assertRaises(api.PolicyError):
                api.create_client('ap01')
            key_client.assert_not_called()

    def test_parser_defaults_to_studio(self):
        for command in ('preview','preflight'):
            args = api.parser().parse_args([command,'--plan','irrelevant.json'])
            self.assertEqual(args.auth,'studio')

    def test_default_preview_needs_no_session_or_key(self):
        with patch.object(api,'create_client',side_effect=AssertionError('offline')), contextlib.redirect_stdout(io.StringIO()):
            code = api.main(['preview','--plan',str(ROOT/'examples/sample-plan.json')])
        self.assertEqual(code,0)

    def test_default_preflight_marks_unavailable_columns_as_partial(self):
        plan=ready_plan(); client=Session(plan['target']['account_id'])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'plan.json'; path.write_text(json.dumps(plan))
            out=io.StringIO()
            with patch.object(studio,'StudioSessionClient',return_value=client) as factory, patch.object(api,'APIClient',side_effect=AssertionError('No key')), contextlib.redirect_stdout(out):
                code=api.main(['preflight','--plan',str(path)])
            self.assertEqual(code,0)
            result=json.loads(out.getvalue())
            self.assertEqual(result['status'],'read_only_preflight_partial')
            self.assertEqual(result['auth_mode'],'studio')
            self.assertEqual(result['schema_probes']['column_permissions'],'unavailable_from_structured_session_cli')
            factory.assert_called_once_with('ap01')
            self.assertTrue(all(c[0]=='GET' for c in client.calls))

    def test_default_inventory_saves_session_source_and_honest_missing_columns(self):
        client=Session('123')
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/'inventory.json'
            with patch.object(studio,'StudioSessionClient',return_value=client), patch.object(api,'APIClient',side_effect=AssertionError('No key')), contextlib.redirect_stdout(io.StringIO()):
                code=inventory.main(['--region','ap01','--account-id','123','--output',str(output)])
            self.assertEqual(code,2)
            snapshot=inventory.load_snapshot(output)
            self.assertEqual(snapshot['source'],'studio_session')
            self.assertEqual(snapshot['policies'][0]['sections']['column_permissions']['status'],'unavailable')
            self.assertTrue(all(c[0]=='GET' for c in client.calls))

    def test_default_apply_stops_before_receipt_or_commands_if_writes_unavailable(self):
        plan=ready_plan(); client=Session(plan['target']['account_id'])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'plan.json'; path.write_text(json.dumps(plan))
            receipt=Path(d)/'receipt.json'; approval=Path(d)/'approval.json'
            approval.write_text(json.dumps({'plan_sha256':model.plan_digest(plan),'account_id':plan['target']['account_id'],
                                           'scope':'create_unassigned','approved_at':'2026-12-07T12:00:00+09:00',
                                           'confirmation':'CREATE UNASSIGNED '+plan['target']['account_id']}))
            err=io.StringIO()
            with patch.object(studio,'StudioSessionClient',return_value=client), patch.object(api,'APIClient',side_effect=AssertionError('No key')), contextlib.redirect_stderr(err):
                code=api.main(['apply','--plan',str(path),'--approved-sha256',model.plan_digest(plan),
                               '--confirm-account',plan['target']['account_id'],'--confirm-create-unassigned',
                               '--approval-record',str(approval),'--receipt',str(receipt)])
            self.assertEqual(code,1)
            self.assertFalse(receipt.exists())
            self.assertEqual(client.calls,[])
            self.assertIn('no policy-create operation',err.getvalue())
            self.assertIn('no API key setup',err.getvalue())


if __name__=='__main__':
    unittest.main()
