"""Offline signup and signed-in OTP tests with a temporary ledger and mock eOTP/Sapo."""
from collections import OrderedDict
from contextlib import nullcontext
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_identity
from scm_identity import HOST, Stop
from scm_ledger import Ledger, Engine
import scm_phone
import scm_signup as signup
import scm_sms
import test_scm_desk as staff
from test_scm_desk import KEY, OWNER, proof
from test_scm_ledger import iso


EMAIL, NUMBER, CODE = 'tester@example.invalid', '0900123456', '041322'
OTHER = '0834567890'
A, B = '987321', '987322'


class Fixture:
    def setUp(self):
        staff.Desk.setUp(self)
        self.enterContext(patch.dict(os.environ, SCM_BID_PHONE_VERIFY='1', SCM_EOTP_ENABLED='1', SCM_EOTP_DAILY_LIMIT='20',
                                     SCM_EOTP_API_KEY='eo_live_'+'x'*16, SCM_EOTP_SECRET_KEY='eo_sec_'+'y'*32))
        self.engine.provider = SimpleNamespace(client=lambda: nullcontext(), read=Mock())
        self.engine.public = lambda: self.db.snapshot()
        self.engine.handle = lambda cid, data: Engine.handle(self.engine, cid, data)
        self.db.live = self.db.bid_mode = True
        self.remote = {}
        self.transport = Mock(side_effect=self.vendor)
        def respond(request):
            reply = self.transport(request.url.path.rsplit('/', 1)[-1], json.loads(request.content),
                                   request.headers.get('X-Request-Id'))
            if reply is None:
                raise httpx.ReadTimeout('mock timeout')
            return httpx.Response(reply[0], json=reply[1])
        client = lambda **kw: httpx.Client(transport=httpx.MockTransport(respond), **kw)
        self.enterContext(patch.object(scm_sms, 'httpx', SimpleNamespace(Client=client, Timeout=httpx.Timeout)))

    def vendor(self, op, body, trace=None):
        self.assertEqual(body['country_code'], '84')
        if op == 'send':
            self.assertEqual(body['channel'], 'sms')
            self.assertIs(body['sandbox'], False)
            # The budget reservation is visible on a separate connection before sending.
            with self.db.tx() as tx:
                self.assertIsNotNone(tx.one('SELECT 1 FROM scma_otp_budget WHERE id=?', trace))
            remote = f'{len(self.remote)+1:032x}'
            self.remote[remote] = body['phone']
            return 200, dict(ok=True, request_id=remote, status='queued', expires_in=300,
                             phone_e164='+84'+body['phone'][1:], code_type='digits')
        self.assertEqual(op, 'verify')
        self.assertEqual(self.remote[body['request_id']], body['phone'])
        if body['code'] != CODE:
            return 400, dict(ok=False, error='wrong_code')
        return 200, dict(ok=True, verified=True)

    def send(self, email=EMAIL, number=NUMBER):
        return signup.action(self.db, KEY, dict(op='signupRequest', email=email, phone=number))

    def confirm(self, token, code=CODE):
        return signup.action(self.db, KEY, dict(op='signupConfirm', id=token, code=code))

    def enrolled(self):
        self.confirm(self.send()['id'])
        return self.t

    def profile(self, cid=A, **changes):
        profile = dict(id=int(cid), email=EMAIL.upper(), phone='+84 900 123 456', created_on=iso(self.t))
        profile.update(changes)
        self.engine.provider.read.return_value = dict(customer=profile)

    def verified(self, cid=A):
        with self.db.tx() as tx:
            return scm_phone.status(tx, cid, self.t)['verified']


class Signup(Fixture, unittest.TestCase):
    def test_account_claim_binds_both_fields_and_consumes_once(self):
        result = self.send('  '+EMAIL.upper()+' ', '+84 900 123 456')
        self.assertEqual(result['expires'], self.t+300)
        self.assertNotIn(next(iter(self.remote)), json.dumps(result))
        token = result['id']
        self.assertRaisesRegex(Stop, 'phone_code', self.confirm, token, '987654')
        approved = self.confirm(token)
        self.assertTrue(approved['confirmed'])
        self.assertEqual(approved['expires'], self.t+900)
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, token)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_otp'))
            self.assertIsNone(tx.one('SELECT 1 FROM scma_phone'))
            self.assertNotIn(EMAIL, '\n'.join(tx.conn.iterdump()).lower())
            self.assertNotRegex('\n'.join(tx.conn.iterdump()), r'(?<![0-9a-f])041322(?![0-9a-f])')
        self.t += 30
        self.profile()
        signup.claim(self.engine, KEY, A)
        self.assertTrue(self.verified())
        self.assertEqual(self.engine.provider.read.call_args.args[1], 'customers/'+A+'.json')
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_enrollment'))
            self.assertEqual(tx.one('SELECT phone FROM scma_phone WHERE cid=?', A)['phone'], NUMBER)
        self.profile(B)
        signup.claim(self.engine, KEY, B)
        self.assertFalse(self.verified(B))

    def test_claim_rejects_wrong_or_incomplete_sapo_profile_and_wrong_signup_window(self):
        verified_at = self.enrolled()
        self.profile('99321',created_on=iso(verified_at+60))
        signup.claim(self.engine,KEY,'99321')
        self.assertFalse(self.verified('99321'))
        self.t += 1200
        for n, changes in enumerate([
            dict(id=17), dict(email='another@example.invalid'), dict(phone=OTHER),
            dict(phone=None), dict(email=None), dict(created_on=None),
            dict(created_on=iso(verified_at-1)), dict(created_on=iso(verified_at+900)),
        ]):
            cid = str(90001+n)
            self.profile(cid, **changes)
            signup.claim(self.engine, KEY, cid)
            self.assertFalse(self.verified(cid))
        self.engine.provider.read.side_effect = TimeoutError('mock')
        signup.claim(self.engine, KEY, B)
        self.assertFalse(self.verified(B))
        self.engine.provider.read.side_effect = None
        # A later login is valid when the Sapo account was created within the original window.
        self.profile(A, created_on=iso(verified_at+899))
        signup.claim(self.engine, KEY, A)
        self.assertTrue(self.verified(A))

    def test_unclaimed_verification_expires(self):
        at = self.enrolled()
        self.t += signup.CLAIM_LIFE
        self.profile(A, created_on=iso(at+10))
        signup.claim(self.engine, KEY, A)
        self.assertFalse(self.verified(A))
        with self.db.tx() as tx:
            signup.clean(tx, self.t)
            self.assertIsNone(tx.one('SELECT 1 FROM scma_enrollment'))

    def test_cooldown_and_daily_bounds_persist_across_restart(self):
        first = self.send()
        self.t += 59
        self.db = self.engine.db = Ledger(self.db.path, '', clock=lambda:self.t)
        self.db.live = self.db.bid_mode = True
        self.assertRaisesRegex(Stop, 'phone_wait', self.send, EMAIL.upper(), OTHER)
        self.assertRaisesRegex(Stop, 'phone_wait', self.send, 'other@example.invalid', '+84900123456')
        self.assertEqual(self.transport.call_count, 1)
        self.t += 1
        for n in range(5):
            self.send(EMAIL, '090022233'+str(n))
            self.t += 60
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, first['id'])
        self.assertRaisesRegex(Stop, 'slow', self.send, EMAIL, OTHER)
        self.assertEqual(self.transport.call_count, 6)
        self.t = staff.T+86400
        self.assertTrue(self.send()['id'])

    def test_timeout_still_reserves_daily_budget_and_no_second_send(self):
        with patch.dict(os.environ, SCM_EOTP_DAILY_LIMIT='1'):
            self.transport.side_effect = None
            self.transport.return_value = None
            self.assertRaisesRegex(Stop, 'sms_unavailable', self.send)
            with self.db.tx() as tx:
                self.assertIsNone(tx.one('SELECT 1 FROM scma_otp'))
                self.assertEqual(tx.one('SELECT COUNT(*) n FROM scma_otp_budget')['n'], 1)
            self.t += 86399
            self.assertRaisesRegex(Stop, 'sms_unavailable', self.send, 'other@example.invalid', OTHER)
            self.assertEqual(self.transport.call_count, 1)
            self.t += 1
            self.transport.side_effect = self.vendor
            self.assertTrue(self.send()['id'])

    def test_expiry_and_attempt_bounds(self):
        token = self.send()['id']
        self.assertRaisesRegex(Stop, 'phone_code', self.confirm, token, '1')
        self.assertEqual(self.transport.call_count, 1)
        for _ in range(4):
            self.assertRaisesRegex(Stop, 'phone_code', self.confirm, token, '123456')
        self.assertRaisesRegex(Stop, 'phone_attempts', self.confirm, token, '123456')
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, token)
        self.t += 60
        second = self.send()
        self.t = second['expires']
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, second['id'])
        self.assertEqual(self.transport.call_count, 7)
        self.assertFalse(self.verified())

    def test_failed_vendor_verification_never_enrolls_or_claims(self):
        token = self.send()['id']
        self.transport.side_effect = None
        for response in [None, (200,dict(ok=True, verified=True, sandbox=True))]:
            self.transport.return_value = response
            self.assertRaisesRegex(Stop, 'sms_unavailable', self.confirm, token)
        self.profile()
        signup.claim(self.engine, KEY, A)
        self.assertFalse(self.verified())
        self.engine.provider.read.assert_not_called()

    def test_concurrent_confirmation_and_late_provider_result(self):
        token = self.send()['id']
        def slow_verification(*args):
            # The provider reply arrives after the local expiry. Neither this
            # request nor a concurrent replay may leave a usable enrollment.
            self.assertRaisesRegex(Stop, 'phone_wait', self.confirm, token)
            self.t += 300
            return 200, dict(ok=True, verified=True)
        self.transport.side_effect = slow_verification
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, token)
        self.assertEqual(self.transport.call_count, 2)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_enrollment'))


class SignupHTTP(Fixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(scm_identity, '_rates', OrderedDict()))
        app = FastMCP('signup-test', host='127.0.0.1', stateless_http=True, json_response=True)
        scm_identity.install(app, 'test', KEY, self.info, self.engine)
        self.client = self.enterContext(TestClient(app.streamable_http_app()))
        self.client.headers['origin'] = HOST

    def post(self, op, cid=None, ok=True, **data):
        if cid:
            data['proof'] = proof(cid)
        reply = self.client.post('/scm/auction/v1', json=dict(data, op=op))
        self.assertIn('no-store', reply.headers['cache-control'])
        self.assertEqual(reply.is_success, ok, (op, reply.status_code, reply.json().get('error')))
        if not ok:
            self.assertIn(reply.status_code, (400,401,403,409,429,503))
        return reply.json()

    def test_anonymous_signup_claims_only_after_authenticated_profile(self):
        requested = self.post('signupRequest', email=EMAIL, phone=NUMBER)
        token = requested['id']
        self.assertNotIn(next(iter(self.remote)), json.dumps(requested))
        self.post('phoneConfirm', A, ok=False, id=token, code=CODE)
        self.post('signupConfirm', ok=False, id=token, code='654321')
        result = self.post('signupConfirm', id=token, code=CODE)
        self.assertTrue(result['confirmed'])
        self.assertFalse(self.verified())
        self.assertNotIn('phone', self.post('view'))
        self.t += 5
        self.profile(B, phone=OTHER)
        self.assertFalse(self.post('view', B, phone=NUMBER, email=EMAIL)['phone']['verified'])
        self.profile(A)
        signed = self.post('view', A)['phone']
        self.assertTrue(signed['verified'])
        self.assertEqual(signed['masked'], scm_phone.masked(NUMBER))
        self.assertNotIn(NUMBER, json.dumps(signed))

    def test_signed_challenge_is_account_bound_and_never_returned_as_signup(self):
        self.post('phoneRequest', ok=False, phone=NUMBER)
        self.post('phoneRequest', OWNER, ok=False, phone=NUMBER)
        requested = self.post('phoneRequest', A, phone=NUMBER)
        token = requested['phone']['pending']['id']
        self.assertNotIn(next(iter(self.remote)), json.dumps(requested))
        self.assertNotIn(NUMBER, json.dumps(requested))
        self.assertFalse(requested['phone']['verified'])
        self.post('signupConfirm', ok=False, id=token, code=CODE)
        self.post('phoneConfirm', B, ok=False, id=token, code=CODE)
        self.post('phoneConfirm', OWNER, ok=False, id=token, code=CODE)
        self.assertEqual(self.transport.call_count, 1)
        verified = self.post('phoneConfirm', A, id=token, code=CODE, remote='f'*32, phone=OTHER)
        self.assertTrue(verified['phone']['verified'])
        self.assertEqual(verified['phone']['masked'], scm_phone.masked(NUMBER))
        self.assertEqual(self.transport.call_count, 2)
        self.assertFalse(self.verified(B))
        self.post('phoneConfirm', A, ok=False, id=token, code=CODE)
        self.assertEqual(self.transport.call_count, 2)

    def test_invalid_input_or_disabled_service_never_sends(self):
        for values in [dict(email='bad', phone=NUMBER),dict(email=EMAIL, phone='wrong')]:
            self.post('signupRequest', ok=False, **values)
        with patch.dict(os.environ, SCM_EOTP_ENABLED='0'):
            self.post('signupRequest', ok=False, email=EMAIL, phone=NUMBER)
        with patch.object(self.db, 'bid_mode', False):
            self.post('signupRequest', ok=False, email=EMAIL, phone=NUMBER)
        with patch.object(self.engine, 'ready', return_value=False):
            self.post('signupRequest', ok=False, email=EMAIL, phone=NUMBER)
        self.transport.assert_not_called()

    def test_anonymous_request_limit_before_cost(self):
        for _ in range(12):
            self.post('signupRequest', ok=False, email='invalid', phone=NUMBER)
        self.assertEqual(self.post('signupRequest', ok=False, email=EMAIL, phone=NUMBER)['error'], 'slow')
        self.transport.assert_not_called()
