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
        self.ids = ['h501','o601']
        self.pack = self.case.act('preview',ids=self.ids)['binding']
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
        data = dict(action='register',confirm='register',binding=self.pack,tracking=CODE,ids=self.ids)
        registered = self.case.act('directSPX',**data)
        self.assertEqual(registered['sync']['synced'],2)
        self.assertEqual(self.case.act('directSPX',**data),registered)
        self.assertEqual(len(self.posts),2)
        self.assertFalse(any(r['state']=='sent' for r in self.case.act()['rows']))
        pack = self.case.act('preview',ids=self.ids)
        self.assertEqual(pack['direct']['sync'],registered['sync'])
        self.assertEqual(pack['direct']['state'],'booked')
        self.assertEqual(pack['tracking'],CODE)
        self.assertTrue(self.case.send(pack,ids=self.ids,tracking=CODE)['saved'])
        rows = self.case.act()['rows']
        self.assertEqual(len(rows),5)
        self.assertEqual({(r['state'],r['tracking'],r['direct']['sync']['synced']) for r in rows},
                         {('sent',CODE,2)})
        self.assertEqual(self.api.post.call_count,2)

    def test_mixed_success_and_429_are_independent_and_never_reposted(self):
        self.queue()
        def selective(url,**kw):
            if '/501/' in url:return SimpleNamespace(status_code=429)
            return self.post(url,**kw)
        self.api.post.side_effect=selective
        before=self.check()
        self.assertEqual((before['pending'],before['synced']),(1,1))
        for _ in range(7):
            self.f.t+=300
            sync.reconcile(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(sync.status(tx,self.pack)['review'],1)
        self.record('501')
        self.f.t+=300
        sync.reconcile(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(sync.status(tx,self.pack)['synced'],2)
        self.assertEqual(self.api.post.call_count,2)

    def test_no_unverified_repost_when_previously_synced_label_disappears(self):
        self.queue()
        self.assertEqual(self.check()['synced'],2)
        self.orders['501'].update(fulfillments=[],closed_on=None,fulfillment_status=None)
        self.f.t+=21
        sync.reconcile(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(sync.status(tx,self.pack)['items'][0],
                             dict(order='#501',state='review',reason='wrong_tracking'))
        self.record('501')
        self.assertEqual(self.check()['synced'],2)
        self.assertEqual(self.api.post.call_count,2)

    def test_long_prewrite_read_outage_recovers_automatically(self):
        self.queue()
        with patch.object(self.api,'read',side_effect=ConnectionError()):
            for _ in range(9):
                sync.reconcile(self.engine)
                self.f.t+=300
        self.assertFalse(self.api.post.called)
        sync.reconcile(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(sync.status(tx,self.pack)['synced'],2)
        self.assertEqual(self.api.post.call_count,2)

    def test_pinned_anchor_never_falls_back_to_manual(self):
        with self.db.tx() as tx:
            sync.enqueue(tx,self.pack,fixture.USER,self.orders,CODE,self.db.now(),integrated_anchor='601')
        # Even if the event log and the anchor row disappear, a sibling
        # cannot use a disappeared carrier booking to authorize a new write.
        with self.db.tx() as tx:
            tx.do("DELETE FROM scma_sapo_ship_sync WHERE oid='601'")
        self.assertEqual(self.check()['review'],1)
        self.assertFalse(self.api.post.called)

    def test_manual_fulfillment_must_still_match_its_sealed_receipt(self):
        self.queue()
        self.assertEqual(self.check()['synced'],2)
        self.orders['501']['fulfillments'][0]['line_items'][0]['variant_id']=77777
        self.orders['601']['line_items'][0]['quantity']=5
        self.f.t+=21
        sync.reconcile(self.engine)
        with self.db.tx() as tx:
            self.assertEqual([r['reason'] for r in sync.status(tx,self.pack)['items']],['partial','changed'])
        self.assertEqual(self.api.post.call_count,2)

    def test_paid_stack_fee_is_excluded_but_every_physical_item_is_synced(self):
        self.case.act('release',ids=self.ids,confirm='release',binding=self.pack)
        with patch.object(self.api,'post',type(self.api).post.__get__(self.api)):
            shipment=self.f.paid()
        selection=['s'+shipment]
        parcel=self.case.act('preview',ids=selection)
        self.assertEqual(parcel['orders'],['#501'])
        result=self.case.act('directSPX',action='register',confirm='register',
                             binding=parcel['binding'],tracking=CODE,ids=selection)
        self.assertEqual(result['sync']['synced'],1)
        self.assertEqual([oid for oid,_ in self.posts],['501'])
        self.assertEqual(len(self.posts[0][1]['fulfillment']['line_items']),4)

    def test_background_recovery_runs_before_scanning_and_takes_no_action_while_offline(self):
        observed=[]
        def recover(engine):
            self.assertIs(engine,self.engine)
            observed.append('recover')
            self.queue()
        with patch('scm_desk.ready',side_effect=[False,True]),patch('scm_shipping.recover_sapo',side_effect=recover),\
             patch('scm_spx_direct.recover',side_effect=ConnectionError(),create=True),\
             patch.object(sync.Queue,'get',side_effect=[sync.Empty(),InterruptedError()]):
            with self.assertRaises(InterruptedError):sync.worker(self.engine)
        self.assertEqual(observed,['recover'])
        with self.db.tx() as tx:
            self.assertEqual(sync.status(tx,self.pack)['synced'],2)
        self.assertEqual(len(self.posts),2)

    def test_live_worker_receives_post_commit_wake_up_without_waiting_for_network(self):
        first=threading.Event()
        def wait_for_request(*a,**kw):
            first.set()
            return original(*a,**kw)
        original=sync.Queue.get
        with patch('scm_desk.ready',return_value=True),patch('scm_shipping.recover_sapo'),\
             patch('scm_spx_direct.recover',create=True),patch.object(sync.Queue,'get',wait_for_request):
            task=threading.Thread(target=sync.worker,args=(self.engine,),daemon=True)
            task.start()
            try:
                self.assertTrue(first.wait(3))
                self.queue()
                with patch.object(sync,'_post',wraps=sync._post) as post:
                    self.assertEqual(self.check()['total'],2)
                    for _ in range(100):
                        with self.db.tx() as tx:progress=sync.status(tx,self.pack)
                        if progress['synced']==2:break
                        threading.Event().wait(.01)
                    self.assertEqual(progress['synced'],2)
                    self.assertEqual(post.call_count,2)
            finally:
                requests=self.engine._sapo_sync_requests
                self.engine.db=None
                requests.put_nowait(None)
                task.join(3)
                self.engine.db=self.db
            self.assertFalse(task.is_alive())
            self.assertFalse(hasattr(self.engine,'_sapo_sync_requests'))

    def test_inactive_carrier_stage_stops_new_writes_even_when_sapo_status_success(self):
        with self.db.tx() as tx:
            sync.enqueue(tx,self.pack,fixture.USER,self.orders,CODE,self.db.now(),integrated_anchor='601')
        self.record('601',service='integrated',shipment_status='cancelled')
        self.f.t+=25
        sync.reconcile(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(sync.status(tx,self.pack)['review'],2)
        self.assertFalse(self.api.post.called)

    def test_explicit_carrier_milestones_do_not_reset_copied_tracking(self):
        self.queue()
        self.assertEqual(self.check()['synced'],2)
        for stage in ('picked_up','out_for_delivery','delivered'):
            self.f.t+=300
            for oid in self.orders:self.record(oid,status=stage)
            sync.reconcile(self.engine)
            with self.db.tx() as tx:
                self.assertEqual(sync.status(tx,self.pack)['synced'],2)
        self.assertEqual(self.api.post.call_count,2)
