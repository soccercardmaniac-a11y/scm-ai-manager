"""Offline bulk proxy bids. Temporary SQLite + signed member endpoint and fake Sapo."""
from concurrent.futures import ThreadPoolExecutor
import json
import unittest
import uuid
from unittest.mock import patch

import scm_auctions as sales
from scm_identity import Stop
from scm_ledger import Ledger
from scm_nonpayment import TERMS
import test_scm_auctions as fixture
import test_scm_contact as members
from test_scm_partner import sign
from test_scm_phone import A, B, NUMBER, OWNER, MEMBER


def batch(*pairs, price=120000):
    return dict(op='offerBatch', key=str(uuid.uuid4()), price=price, terms=TERMS,
                items=[dict(lot=lot, version=v) for lot,v in pairs])


class Bulk(unittest.TestCase):
    post = members.BidderContacts.post
    customer = members.BidderContacts.customer
    publish = fixture.Auctions.publish
    submit = fixture.Auctions.submit

    def setUp(self):
        members.BidderContacts.setUp(self)
        self.stop = self.t + 300
        self.customer(email='member@example.org', number=NUMBER)
        self.publish(lot='card', opening=0)
        self.cmd = batch((self.lot,0), ('card',0))

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def apply(self, command, cid=A, clock=None):
        with self.db.tx() as tx:
            return sales.place_batch(tx, cid, command, clock or self.db.now)

    def test_signed_partial_results_positions_and_privacy(self):
        self.publish(lot='tie')
        self.publish(lot='moved')
        for lot,price in [('card',345678), ('tie',120000), ('moved',678901)]:
            self.submit(B, fixture.offer(price,0,lot))
        cmd = batch(('card',1), (self.lot,0), ('moved',0), ('missing',0), ('tie',1))
        reply = self.client.post(MEMBER, json=dict(cmd,proof=sign(A)))
        self.assertEqual(reply.status_code,200)
        data = reply.json()
        self.assertTrue(data['verified'] and data['email']['present'] and data['phone']['present'])
        self.assertEqual(data['offerResults'],[
            dict(lot='card',accepted=True),
            dict(lot=self.lot,accepted=True),
            dict(lot='moved',accepted=False,error='price'),
            dict(lot='missing',accepted=False,error='closed'),
            dict(lot='tie',accepted=True)])
        self.assertNotIn('345678',reply.text)
        self.assertNotIn('678901',reply.text)
        by_id = {x['id']:x for x in data['lots']}
        self.assertEqual([(by_id[k]['leading'],by_id[k]['price'],by_id[k]['myMax'])
                          for k in [self.lot,'card','tie','moved']],
                         [(True,10000,120000),(False,130000,120000),(False,120000,120000),(False,5001,None)])
        self.assertEqual(self.post(A,'view')['lots'],data['lots'])
        public = self.post(None,'view')
        self.assertNotIn('offerResults', public)
        for item in public['lots']:
            self.assertTrue({'myMax','cid','leading','orderId','leader'}.isdisjoint(item))
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT COUNT(*) AS n FROM scma_offer_terms WHERE terms=?', TERMS)['n'],3)
            for table in ('scma_member','scma_hold','scma_intent','scma_event','scma_winpay'):
                self.assertIsNone(tx.one('SELECT 1 FROM '+table))

    def test_raise_while_winning_and_skip_lower_max(self):
        self.submit(A, fixture.offer(130000,0,self.lot))
        self.submit(A, fixture.offer(40000,0,'card'))
        reply = self.post(A, **batch((self.lot,1),('card',1)))
        self.assertEqual(reply['offerResults'], [
            dict(lot=self.lot,accepted=False,error='price'), dict(lot='card',accepted=True)])
        self.assertEqual({x['id']:(x['myMax'],x['bids'],x['price']) for x in reply['lots']},
                         {self.lot:(130000,1,10000),'card':(120000,1,1000)})

    def test_contact_identity_owner_and_rollout_guards(self):
        self.post(None, status=401, **self.cmd)
        self.assertEqual(self.post(OWNER, status=403, **self.cmd)['error'], 'owner_bid')
        self.customer(email=None, number=NUMBER)
        self.assertEqual(self.post(A, status=403, **self.cmd)['error'], 'email_required')
        self.t += 46
        self.customer(email='member@example.org')
        self.assertEqual(self.post(A, status=403, **self.cmd)['error'], 'phone_required')
        self.t += 46
        self.customer(email='member@example.org', number=NUMBER)
        with patch('scm_nonpayment.blocked',return_value=True):
            self.assertEqual(self.post(A, status=403, **self.cmd)['error'],'auction_banned')
        with patch.object(self.db,'live',False):
            self.post(A, status=503, **self.cmd)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_offer'))
            self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_batch'))

    def test_only_valid_rows_survive_seller_and_relist_checks(self):
        self.publish(lot='review')
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_partner(cid,active) VALUES(?,1)', A)
            tx.do('INSERT INTO scma_partner_lot(lot,cid) VALUES(?,?)', self.lot,A)
        with patch('scm_nonpayment.conflict', side_effect=lambda tx,key:key=='review'):
            results = self.post(A, **batch((self.lot,0),('card',0),('review',0)))['offerResults']
        self.assertEqual(results, [dict(lot=self.lot,accepted=False,error='owner_bid'),
                                   dict(lot='card',accepted=True),
                                   dict(lot='review',accepted=False,error='review')])
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT lot FROM scma_sale_offer'), [dict(lot='card')])

    def test_duplicate_id_and_invalid_shape_reject_before_any_bid(self):
        valid = self.cmd['items'][0]
        for bad in [dict(key='invalid'),dict(price=True),dict(price=0),dict(price=sales.LIMIT+1),
                    dict(terms='other'),dict(items=[]),dict(items=None),dict(items=[valid,valid]),
                    dict(items=[valid,None]),dict(items=[valid,dict(lot='bad?',version=0)]),
                    dict(items=[valid,dict(lot='card',version=-1)]),
                    dict(items=[valid,dict(lot='card',version=True)]),
                    dict(items=[valid,dict(lot='card',version=0,price=1)]),
                    dict(items=[dict(lot='id%d'%n,version=0) for n in range(21)]),
                    dict(cid=B),dict(op='offer')]:
            with self.subTest(bad=bad), self.assertRaises(Stop):
                self.apply(dict(self.cmd,**bad))
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_offer'))
            self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_batch'))

    def test_mixed_replay_survives_restart_and_stays_bound_to_request(self):
        self.publish(lot='later', start=self.t+10)
        req = batch(('later',0), ('card',0))
        first = self.post(A, **req)
        self.assertEqual(first['offerResults'][0]['error'],'closed')
        self.t += 11
        self.submit(B, fixture.offer(250000,1,'card'))
        self.db = self.engine.db = Ledger(self.db.path, '', clock=lambda:self.t)
        self.db.bid_mode = self.db.live = True
        self.customer(email='member@example.org', number=NUMBER)
        again = self.post(A, **dict(req,key=req['key'].upper()))
        self.assertEqual(first['offerResults'],again['offerResults'])
        self.assertFalse(next(i for i in again['lots'] if i['id']=='card')['leading'])
        for change in [dict(price=300000),dict(items=list(reversed(req['items']))),
                       dict(items=[dict(lot='later',version=1),req['items'][1]])]:
            with self.assertRaisesRegex(Stop,'duplicate'):
                self.apply(dict(req,**change))
        with self.assertRaisesRegex(Stop,'duplicate'):
            self.submit(A,dict(self.offer,key=req['key']))
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT lot FROM scma_sale_offer WHERE cid=?',A),[dict(lot='card')])
        self.submit(A,self.offer)
        with self.assertRaisesRegex(Stop,'duplicate'):
            self.apply(dict(req,key=self.offer['key']))

    def test_all_rejected_remain_rejected_when_later_open(self):
        self.publish(lot='soon', start=self.t+10)
        req = batch(('soon',0))
        first = self.apply(req)
        self.assertEqual(first, [dict(lot='soon',accepted=False,error='closed')])
        self.t += 20
        self.assertEqual(self.apply(req),first)
        self.assertEqual(self.apply(req,B),[dict(lot='soon',accepted=True)])
        self.assertEqual(self.apply(batch(('soon',1),price=140000)),[dict(lot='soon',accepted=True)])

    def test_serialized_retry_and_two_buyers_competing_same_revision(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            retries = list(pool.map(lambda who:self.apply(self.cmd,who), [A,B,A,B]))
        self.assertEqual(retries[:2],retries[2:])
        self.assertEqual(sorted(sum(row['accepted'] for row in r) for r in retries[:2]),[0,2])
        with self.db.tx() as tx:
            for table in ['scma_sale_offer','scma_sale_bid','scma_sale_batch','scma_offer_terms']:
                self.assertEqual(tx.one('SELECT COUNT(*) n FROM '+table)['n'],2)

    def test_deadline_rechecked_per_item_and_settlement(self):
        clock = iter([self.stop-1,self.stop,self.stop])
        results = self.apply(self.cmd, clock=lambda:next(clock))
        self.assertTrue(results[0]['accepted'])
        self.assertEqual(results[1]['error'],'closed')
        self.t = self.stop+600
        rows = {x['id']:x for x in self.db.snapshot(A)['lots']}
        self.assertEqual(rows['card']['status'],'empty')
        self.assertEqual(rows[self.lot]['due'],10000)

    def test_savepoint_reverts_only_failed_item_and_internal_error_aborts_everything(self):
        original=sales._apply_offer
        def fail_second(tx,cid,request,t):
            original(tx,cid,request,t)
            if request['lot']=='card':
                raise Stop(reason)
        with patch.object(sales,'_apply_offer',side_effect=fail_second):
            reason = 'changed'
            with self.assertRaisesRegex(Stop,reason):
                self.apply(self.cmd)
            with self.db.tx() as tx:
                self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_batch'))
                self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_offer'))
            reason = 'price'
            outcome=self.apply(self.cmd)
        self.assertEqual(outcome[1]['error'],'price')
        with self.db.tx() as tx:
            for table in ['scma_sale_offer','scma_sale_bid','scma_offer_terms']:
                self.assertEqual(tx.rows('SELECT lot FROM '+table),[dict(lot=self.lot)])
            self.assertEqual(tx.one("SELECT bids,leader FROM scma_sale WHERE lot='card'"),dict(bids=0,leader=None))

    def test_max_size_challenge_and_http_bounds(self):
        lots = ['SCM-%044d'%i for i in range(20)]
        for key in lots:
            self.publish(lot=key)
        payload = dict(batch(*[(k,0) for k in lots]),proof=sign(A))
        # Standard compact JSON fits for short IDs. A formatted body with the
        # longest IDs and a real signed challenge needs the batch-only limit.
        raw = json.dumps(payload,indent=2)
        self.assertGreater(len(raw),2048)
        headers = {'content-type':'application/json'}
        result = self.client.post(MEMBER, content=raw, headers=headers)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()['offerResults'],[dict(lot=k,accepted=True) for k in lots])
        for content in [json.dumps(dict(payload,op='view'),indent=2),raw+(' '*4096)]:
            self.assertEqual(self.client.post(MEMBER,content=content,headers=headers).status_code,413)
        for _ in range(4):
            self.post(A,**self.cmd)
        self.assertEqual(self.post(A,status=429,**self.cmd)['error'],'slow')
