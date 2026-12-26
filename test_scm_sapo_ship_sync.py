"""External fulfillment tests. No credential, live shipment, Sapo or SPX request."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import re
import threading
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scm_identity import Stop, ADMIN
import scm_sapo_ship_sync as sync
import test_scm_shipping as fixture


CODE = 'SPXVN000001ABC'


class Sync(TestCase):
    def setUp(self):
        self.case = fixture.Parcels()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.f = self.case.f
        self.engine, self.db, self.api = self.f.engine, self.f.db, self.f.api
        self.orders = {str(o['id']):o for o in (self.case.now,self.f.source)}
        for oid,o in self.orders.items():
            o['fulfillments'] = []
            for n,l in enumerate(o['line_items']):
                l.update(id=int(oid)*10+n,fulfillment_service='manual')
        # Exercise an actual signed preview, with one immediate order and four
        # independent auction Stack lots that share a single receipt.
        self.pack = self.case.act('preview',ids=['o601'])['binding']
        with self.db.tx() as tx:
            for cmd in sync.SCHEMA.split(';'):
                if cmd.strip(): tx.do(cmd)
        self.posts = []
        self.enterContext(patch.object(self.api,'post',side_effect=self.post))

    def record(self,oid,**changes):
        o = self.orders[oid]
        fields = dict(order_id=int(oid),tracking_number=CODE,tracking_company=sync.CARRIER,
                      service='manual',status='success',line_items=deepcopy(o['line_items']))
        fields.update(changes)
        o.update(fulfillments=[fields],fulfillment_status='fulfilled',closed_on='closed')

    def post(self,url,json,timeout):
        match = re.fullmatch(re.escape(ADMIN)+r'orders/([0-9]+)/fulfillments\.json',url)
        self.assertIsNotNone(match)
        oid = match.group(1)
        self.posts.append((oid,deepcopy(json)))
        self.record(oid)
        return SimpleNamespace(status_code=201)

    def queue(self,code=CODE):
        with self.db.tx() as tx:
            return sync.enqueue(tx,self.pack,fixture.USER,self.orders,code,self.db.now())

    def check(self):
        return sync.sync(self.engine,self.pack)

    def test_one_external_code_applies_once_per_whole_order(self):
        self.assertEqual(self.queue()['pending'],2)
        self.assertFalse(self.posts)
        self.assertEqual(self.queue()['pending'],2)
        self.assertEqual(self.check(),dict(total=2,synced=2,pending=0,review=0,items=[
            dict(order='#501',state='synced',reason=''),dict(order='#601',state='synced',reason='')]))
        self.assertEqual([oid for oid,_ in self.posts],['501','601'])
        for oid,data in self.posts:
            self.assertEqual(data,dict(fulfillment=dict(
                service='manual',tracking_number=CODE,tracking_company='SPX Express',
                tracking_url='https://spx.vn/track?'+CODE,notify_customer=False,
                line_items=[dict(id=i['id'],quantity=i['quantity']) for i in self.orders[oid]['line_items']])))
        self.assertEqual(self.queue()['synced'],2)
        self.f.t += 900
        sync.reconcile(self.engine)
        self.check()
        self.assertEqual(len(self.posts),2)
        with self.db.tx() as tx:
            rows = json.dumps(tx.rows('SELECT * FROM scma_sapo_ship_sync'))
            self.assertNotRegex(rows,r'An|0905111345|shipping_address|customer|Đường')
            self.assertIsNone(tx.one('SELECT sent FROM scma_pack WHERE id=?',self.pack)['sent'])
            self.assertFalse(tx.one('SELECT 1 FROM scma_outbound'))
            self.assertFalse(tx.one("SELECT 1 FROM scma_partner_stack WHERE state<>'kept'"))

    def test_never_upsert_existing_or_conflicting_fulfillment(self):
        self.queue()
        self.record('601',tracking_number='SPX_OTHER')
        self.record('501')
        self.assertEqual([i['state'] for i in self.check()['items']],['synced','review'])
        self.assertFalse(self.posts)
        self.orders['601'].update(fulfillments=[],closed_on=None,fulfillment_status=None)
        self.assertEqual(self.check()['review'],1)
        self.assertFalse(self.posts)
        self.record('601')
        self.assertEqual(self.check()['synced'],2)
        self.assertFalse(self.posts)

    def test_timeout_after_commit_only_gets_reads_never_another_post(self):
        self.queue()
        def timed_out(*args,**kw):
            self.post(*args,**kw)
            raise TimeoutError('No response')
        self.api.post.side_effect=timed_out
        first = self.check()
        self.assertEqual(first['pending'],2)
        self.f.t += 20
        sync.reconcile(self.engine)
        self.assertEqual(self.check()['synced'],2)
        self.assertEqual(self.api.post.call_count,2)

    def test_ambiguous_error_never_retries_write_even_when_order_stays_open(self):
        self.queue()
        self.api.post.side_effect=TimeoutError('secret provider data')
        self.assertEqual(self.check()['pending'],2)
        for _ in range(6):
            self.f.t += 999
            sync.reconcile(self.engine)
        state = self.check()
        self.assertEqual(state['review'],2)
        self.assertEqual({i['reason'] for i in state['items']},{'sapo_unknown'})
        self.assertEqual(self.api.post.call_count,2)
        self.assertNotIn('secret',str(state))

    def test_denied_or_unsupported_review_without_customer_retry(self):
        self.queue()
        self.api.post.side_effect=[SimpleNamespace(status_code=403),SimpleNamespace(status_code=422)]
        state = self.check()
        self.assertEqual([r['reason'] for r in state['items']],['sapo_access','sapo_refused'])
        self.f.t += 600
        sync.reconcile(self.engine)
        self.assertEqual(self.check()['review'],2)
        self.assertEqual(self.api.post.call_count,2)

    def test_read_failure_recovers_without_touching_unseen_orders(self):
        self.queue()
        with patch.object(self.api,'read',side_effect=ConnectionError('private')):
            self.assertEqual(self.check()['pending'],2)
            self.assertFalse(self.api.post.called)
        self.f.t += 20
        sync.reconcile(self.engine)
        self.assertEqual(self.check()['synced'],2)
        self.assertEqual(len(self.posts),2)

    def test_opaque_order_projection_needs_explicit_fulfillment_read(self):
        self.queue()
        for o in self.orders.values():o.pop('fulfillments')
        read=self.api.read
        def full(c,path):
            if path.endswith('/fulfillments.json'):
                return dict(fulfillments=[])
            return read(c,path)
        with patch.object(self.api,'read',side_effect=full):
            self.assertEqual(self.check()['synced'],2)

    def test_changed_source_or_cancelled_payment_is_not_fulfilled(self):
        for key,value in [('financial_status','pending'),('refunds',[{}]),('cancelled_on','cancelled'),
                          ('closed_on','closed'),('fulfillment_status','partial'),('customer_id','88'),
                          ('total_price',1),('line_items',[]),('test',True),('source_name','pos'),
                          ('shipping_address',{'address1':'Khác'}),('paid_on','not a receipt')]:
            with self.subTest(key=key):
                self.queue()
                with patch.dict(self.orders['501'],{key:value}),patch.dict(self.orders['601'],{key:value}):
                    self.assertEqual(self.check()['review'],2)
                self.assertFalse(self.api.post.called)
                with self.db.tx() as tx:tx.do('DELETE FROM scma_sapo_ship_sync')

    def test_line_ids_quantities_and_manual_mode_required(self):
        self.queue()
        self.orders['501']['line_items'][0]['id']=888
        self.orders['601']['line_items'][0]['quantity']=2
        self.assertEqual(self.check()['review'],2)
        self.assertFalse(self.api.post.called)
        with self.db.tx() as tx:tx.do('DELETE FROM scma_sapo_ship_sync')
        self.orders['501']['line_items'][0].pop('id')
        self.orders['601']['line_items'][0]['fulfillment_service']='external'
        self.assertEqual(self.queue()['review'],2)
        self.assertEqual(self.check()['review'],2)
        self.assertFalse(self.api.post.called)

    def test_partial_stack_is_never_fulfilled_whole(self):
        with self.db.tx() as tx:
            tx.do("""DELETE FROM scma_pack_item WHERE pack=? AND item=(
                SELECT item FROM scma_pack_item WHERE pack=? AND item LIKE 'k%' LIMIT 1)""",self.pack,self.pack)
        self.assertEqual(self.queue()['items'][0]['reason'],'partial')
        self.assertEqual(self.check()['review'],1)
        self.assertEqual([oid for oid,_ in self.posts],['601'])

    def test_conflicting_or_partial_tracking_is_not_success(self):
        self.queue()
        self.record('601',tracking_company='Other courier')
        self.record('501',line_items=self.orders['501']['line_items'][:1])
        self.assertEqual([r['reason'] for r in self.check()['items']],['partial','wrong_tracking'])
        self.assertFalse(self.api.post.called)

    def test_unknown_receipt_wrong_customer_and_changed_tracking(self):
        with self.assertRaises(Stop),self.db.tx() as tx:
            sync.enqueue(tx,self.pack,'333',self.orders,CODE,self.db.now())
        with self.assertRaises(Stop):self.queue('bad#url?')
        self.queue()
        with self.assertRaises(Stop):self.queue('SPXDIFFERENT')
        self.assertFalse(self.api.post.called)

    def test_concurrent_workers_claim_at_most_once(self):
        self.queue()
        first=threading.Event()
        release=threading.Event()
        def slow(*args,**kw):
            first.set()
            release.wait(3)
            return self.post(*args,**kw)
        self.api.post.side_effect=slow
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(self.check)
            self.assertTrue(first.wait(2))
            b=pool.submit(self.check)
            release.set()
            a.result()
            b.result()
        self.assertEqual(self.check()['synced'],2)
        self.assertCountEqual([oid for oid,_ in self.posts],['501','601'])

    def test_external_label_to_sapo_and_scm_handoff_remain_separate(self):
        data = dict(action='register',confirm='register',binding=self.pack,tracking=CODE,ids=['o601'])
        registered = self.case.act('directSPX',**data)
        self.assertEqual(registered['sync']['synced'],2)
        self.assertEqual(self.case.act('directSPX',**data),registered)
        self.assertEqual(len(self.posts),2)
        self.assertFalse(any(r['state']=='sent' for r in self.case.act()['rows']))
        pack = self.case.act('preview',ids=['o601'])
        self.assertEqual(pack['direct']['sync'],registered['sync'])
        self.assertEqual(pack['direct']['state'],'booked')
        self.assertEqual(pack['tracking'],CODE)
        self.assertTrue(self.case.send(pack,tracking=CODE)['saved'])
        rows = self.case.act()['rows']
        self.assertEqual(len(rows),5)
        self.assertEqual({(r['state'],r['tracking'],r['direct']['sync']['synced']) for r in rows},
                         {('sent',CODE,2)})
        self.assertEqual(self.api.post.call_count,2)
