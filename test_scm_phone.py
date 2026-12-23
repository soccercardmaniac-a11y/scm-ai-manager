"""Phone proof tests with temporary ledgers, in-process HTTP and a fake Sapo provider."""
from collections import OrderedDict
import json
import os
import unittest
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_auctions
import scm_desk
import scm_identity
import scm_phone as phone
from scm_identity import HOST, Stop
from scm_ledger import Ledger, Engine
import test_scm_desk as staff
from test_scm_desk import KEY, OWNER, cmd, proof
from test_scm_winpay import Fake

A, B = '974201', '974202'
NUMBER, OTHER = '0900123456', '0834222333'
MEMBER = '/scm/auction/v1'


class PhonePolicy(unittest.TestCase):
    def setUp(self):
        staff.Desk.setUp(self)
        self.enterContext(patch.dict(os.environ, SCM_BID_PHONE_VERIFY='1'))

    def member(self, cid, op, **args):
        return phone.member(self.db, KEY, cid, dict(op=op, **args))['phone']

    def request(self, cid=A, number=NUMBER):
        return self.member(cid, 'phoneRequest', phone=number)['pending']['id']

    def issue(self, token):
        return phone.issue(self.db, KEY, OWNER, dict(id=token, confirm='phoneIssue'))

    def confirm(self, cid, token, code):
        return self.member(cid, 'phoneConfirm', id=token, code=code)

    def restart(self):
        self.db = Ledger(self.db.path, '', clock=lambda: self.t)

    def test_mobile_number_validation_and_repeated_request(self):
        for number in ['+84 900 123 456', '(090) 012.34-56', NUMBER]:
            self.assertEqual(phone.normalize(number), NUMBER)
        for number in ['', None, 900123456, True, '0123456789', '090012345', '09001234567',
                       '+84900123456x', NUMBER+'\n', '090012345６', ' ' * 31 + NUMBER]:
            with self.subTest(number=number):
                self.assertRaisesRegex(Stop, 'phone_invalid', self.request, A, number)
        original = self.request()
        self.assertEqual(self.request(A, '+84 900 123 456'), original)
        self.assertRaisesRegex(Stop, 'phone_wait', self.confirm, A, original, '000000')
        ticket = self.issue(original)
        self.assertEqual(self.request(), original)
        self.assertRaisesRegex(Stop, 'changed', self.issue, original)
        self.assertTrue(self.confirm(A, original, ticket['code'])['verified'])
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, A, original, ticket['code'])
        self.assertRaisesRegex(Stop, 'changed', self.request, A, OTHER)

    def test_retry_limit_commits_on_failure_and_survives_restart(self):
        token = self.request()
        code = self.issue(token)['code']
        wrong = '111111' if code != '111111' else '222222'
        for n in range(phone.ATTEMPTS - 1):
            self.assertRaisesRegex(Stop, 'phone_code', self.confirm, A, token, wrong)
            with self.db.tx() as tx:
                self.assertEqual(tx.one('SELECT attempts FROM scma_phone_request WHERE id=?', token)['attempts'], n+1)
        self.restart()
        self.assertRaisesRegex(Stop, 'phone_attempts', self.confirm, A, token, wrong)
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, A, token, code)
        self.assertRaisesRegex(Stop, 'phone_wait', self.request)
        with self.db.tx() as tx:
            self.assertFalse(phone.status(tx, A, self.t)['verified'])
            self.assertIsNone(phone.status(tx, A, self.t)['pending'])

    def test_request_and_code_expire_at_exact_boundary(self):
        token = self.request()
        self.t += phone.REQUEST_LIFE
        self.assertRaisesRegex(Stop, 'changed', self.issue, token)
        fresh = self.request()
        self.assertNotEqual(fresh, token)
        ticket = self.issue(fresh)
        self.assertEqual(ticket['expires'], self.t + 300)
        self.t = ticket['expires']
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, A, fresh, ticket['code'])
        with self.db.tx() as tx:
            self.assertFalse(phone.queue(tx, self.t))
        latest = self.request()
        ticket = self.issue(latest)
        self.t = ticket['expires'] - 1
        self.assertTrue(self.confirm(A, latest, ticket['code'])['verified'])

    def test_same_number_cannot_be_verified_twice(self):
        token = self.request()
        self.assertTrue(self.confirm(A, token, self.issue(token)['code'])['verified'])
        self.t += 60
        second = self.request(B, '+84 900 123 456')
        self.assertRaisesRegex(Stop, 'phone_in_use', self.confirm, B, second, self.issue(second)['code'])
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT cid FROM scma_phone'), [{'cid': A}])
            self.assertIsNone(phone.status(tx, B, self.t)['pending'])

    def test_cooldown_per_account_and_per_number_and_daily_limit(self):
        first = self.request()
        issued = self.issue(first)
        self.t += 59
        self.restart()
        self.assertRaisesRegex(Stop, 'phone_wait', self.request, B, NUMBER)
        self.assertRaisesRegex(Stop, 'phone_wait', self.request, A, OTHER)
        self.t += 1
        self.request(A, OTHER)
        self.assertRaisesRegex(Stop, 'phone_expired', self.confirm, A, first, issued['code'])
        for i in range(4):
            self.t += 60
            self.request(A, '090099900'+str(i))
        self.t += 60
        self.assertRaisesRegex(Stop, 'slow', self.request, A, '0900999555')
        self.t = staff.T + 86400
        self.assertTrue(self.request(A, '0900999555'))


class PhoneHTTP(unittest.TestCase):
    def setUp(self):
        staff.Desk.setUp(self)
        self.db.bid_mode = self.db.live = True
        self.engine.provider = Fake()
        self.engine.public = self.db.snapshot
        self.engine.handle = lambda cid, data: Engine.handle(self.engine, cid, data)
        self.enterContext(patch.object(scm_identity, '_rates', OrderedDict()))
        self.lot = staff.Desk.write(self, 'save', **dict(self.fields, opening=10000))
        staff.Desk.write(self, 'publishSale', id=self.lot, rev=1)
        self.t += 11
        self.offer = cmd('offer', price=300000, version=0, lot=self.lot, terms='responsibility-v1')
        server = FastMCP('phone-test', host='127.0.0.1', stateless_http=True, json_response=True)
        scm_identity.install(server, 'test', KEY, self.info, self.engine)
        scm_desk.install(server, KEY, self.engine, self.info)
        self.client = self.enterContext(TestClient(server.streamable_http_app()))
        self.client.headers["origin"] = HOST

    def post(self, who, op, desk=False, status=200, **args):
        body = dict(op=op, **args)
        if who:
            body['proof'] = proof(who)
        reply = self.client.post(staff.URL if desk else MEMBER, json=body)
        self.assertEqual(reply.status_code, status, (op, reply.status_code, reply.json().get('error')))
        self.assertIn('no-store', reply.headers['cache-control'])
        return reply.json()

    def issue(self, token, code):
        with patch.object(phone.secrets, 'randbelow', return_value=code):
            return self.post(OWNER, 'phoneIssue', True, id=token, confirm='phoneIssue')

    def test_only_owner_can_issue_only_verified_member_can_bid(self):
        self.enterContext(patch.dict(os.environ, SCM_BID_PHONE_VERIFY='1'))
        self.post(None, 'phoneRequest', status=401, phone=NUMBER)
        self.post(OWNER, 'phoneRequest', status=403, phone=NUMBER)
        fake = dict(verified=True, phone=NUMBER, phoneVerified=True)
        self.assertEqual(self.post(A, status=403, **self.offer, **fake)['error'], 'phone_required')
        with self.assertLogs(level='INFO') as logs:
            pending = self.post(A, 'phoneRequest', phone=NUMBER, cid=B)['phone']['pending']
            token = pending['id']
            self.assertEqual((pending['stage'], pending['masked']), ('queued', phone.masked(NUMBER)))
            self.post(B, 'phoneIssue', True, 403, id=token, manager=True, confirm='phoneIssue')
            self.post(A, 'phoneIssue', status=400, id=token, confirm='phoneIssue')
            self.post(OWNER, 'phoneIssue', True, 409, id=token)
            issued = self.issue(token, 47311)
            self.assertEqual((issued['code'], issued['phone']), ('047311', NUMBER))
            self.post(OWNER, 'phoneIssue', True, 409, id=token, confirm='phoneIssue')
            queue = self.post(OWNER, 'overview', True)['phones']
            self.assertEqual((queue[0]['cid'], queue[0]['stage']), (A, 'sent'))
            own = self.post(A, 'view')['phone']
            self.assertFalse(own['verified'])
            self.assertEqual(own['pending']['stage'], 'sent')
            self.assertNotIn('phone', self.post(None, 'view'))
            self.assertNotIn('phone', self.post(OWNER, 'view'))
            self.assertIsNone(self.post(B, 'view')['phone']['pending'])
            self.post(A, status=403, **self.offer)
            with self.db.tx() as tx:
                self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_offer'))
                self.assertIsNone(tx.one('SELECT 1 FROM scma_phone'))
                row = tx.one('SELECT * FROM scma_phone_request')
                self.assertRegex(row['digest'], '^[0-9a-f]{64}$')
                self.assertNotRegex('\n'.join(tx.conn.iterdump()), r'(?<![0-9a-f])047311(?![0-9a-f])')
                audit = tx.rows('SELECT * FROM scma_staff_log')
                self.assertEqual([r['subject'] for r in audit if r['action']=='phoneIssue'], [A])
                limits = tx.rows('SELECT * FROM scma_phone_limit')
            self.assertEqual(self.post(A, 'phoneConfirm', status=409, id=token, code='900001')['error'], 'phone_code')
            confirmed = self.post(A, 'phoneConfirm', id=token, code=issued['code'])['phone']
            self.assertTrue(confirmed['verified'])
            self.assertIsNone(confirmed['pending'])
            self.assertEqual(confirmed['masked'], phone.masked(NUMBER))
            result = self.post(A, **self.offer)
            self.assertTrue(result['lots'][0]['leading'])
            self.assertIsNone(result['wallet'])
            self.assertFalse(self.post(OWNER, 'overview', True)['phones'])
        visible = json.dumps([logs.output, self.info, own, audit, limits, queue, confirmed, result], ensure_ascii=False)
        self.assertNotIn(NUMBER, visible)
        self.assertNotRegex(visible, r'(?<![0-9a-f])047311(?![0-9a-f])')

    def test_confirm_bound_to_signed_customer_and_request(self):
        self.enterContext(patch.dict(os.environ, SCM_BID_PHONE_VERIFY='1'))
        ta = self.post(A, 'phoneRequest', phone=NUMBER)['phone']['pending']['id']
        tb = self.post(B, 'phoneRequest', phone=OTHER)['phone']['pending']['id']
        ca, cb = self.issue(ta, 321111)['code'], self.issue(tb, 322222)['code']
        for token, reason in [(ta, 'phone_expired'), (tb, 'phone_code')]:
            self.assertEqual(self.post(B, 'phoneConfirm', status=409, id=token, code=ca,
                                       customer=A, cid=A)['error'], reason)
        self.assertFalse(self.post(B, 'view')['phone']['verified'])
        self.assertEqual(self.post(B, status=403, **self.offer)['error'], 'phone_required')
        self.assertTrue(self.post(B, 'phoneConfirm', id=tb, code=cb)['phone']['verified'])
        self.assertFalse(self.post(A, 'view')['phone']['verified'])
        self.assertTrue(self.post(A, 'phoneConfirm', id=ta, code=ca)['phone']['verified'])
        self.post(A, 'phoneConfirm', status=409, id=ta, code=ca)

    def test_unverified_existing_winner_can_still_pay(self):
        # Model a sale that closed under the previous 24-hour terms.
        with self.db.tx() as tx:
            scm_auctions.place(tx, A, self.offer, self.t)
            tx.do("UPDATE scma_sale SET status='won',deadline=stop+86400 WHERE lot=?", self.lot)
        self.t = self.fields['stop'] + 13*3600
        self.assertFalse(self.post(A, 'view')['phone']['verified'])
        self.post(B, 'winCheckout', status=409, lot=self.lot)
        checkout = self.post(A, 'winCheckout', lot=self.lot)
        self.assertEqual((checkout['amount'], checkout['paymentHours']), (10000, 24))
        self.assertEqual(self.engine.provider.calls, 1)
        self.assertFalse(self.post(A, 'view')['phone']['verified'])
