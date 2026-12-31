"""SCM parcel workflow on a temporary ledger and an in-memory provider, including auth."""
import io
import json
import os
import unittest
import zipfile
from copy import deepcopy
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
from scm_identity import Stop,HOST
import scm_desk
import scm_shipping as pack
import scm_spx
import test_scm_stack_ship as sample
from test_scm_partner import sign,KEY,OWNER
STAFF='983'
USER=sample.CUSTOMER


class Parcels(unittest.TestCase):
    def setUp(self):
        f=self.f=sample.Shipping()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.addCleanup(f.tearDown)
        self.db=f.db
        self.enterContext(patch.dict(os.environ,SCM_SHIPPING_MEMBER=STAFF,SCM_SHIPPING_EMAIL='BIDDER983@example.net'))
        self.now=self.add('601')

    def add(self,oid,cid=USER):
        f=self.f
        line=dict(title='Bìa',variant_id=33456,product_id=5567,price=120000,quantity=1,requires_shipping=True)
        o=dict(deepcopy(f.source),id=oid,name='#'+oid,customer=dict(id=int(cid),first_name='An',phone='0905111345'),
               total_price=140000,line_items=[line],shipping_lines=[dict(title='Giao hàng tận nơi',price=20000)],
               shipping_address=dict(name='An',phone='0905111345',address1='Số 2 Đường Thử',province='Hà Nội'))
        f.api.orders.append(o)
        return o

    def act(self,op='queue',who=STAFF,**extra):
        return pack.handle(KEY,self.f.engine,self.f.info,dict(op=op,proof=sign(who),**extra))

    def send(self,prepared,ids=None,tracking='SPX010001',who=STAFF):
        return self.act('send',who,confirm='send',ids=ids or ['o601'],carrier='SPX Express',
                        tracking=tracking,binding=prepared['binding'])

    def spx(self,parcel,action='quote',who=STAFF,**changes):
        params=dict(ids=['o601'],binding=parcel['binding'],action=action,confirm=action)
        if action!='reset':params.update(grams=1150,channel='direct')
        return self.act('spxTicket',who,**dict(params,**changes))

    def redeem(self,ticket,action='quote'):
        return scm_spx.redeem(KEY,self.f.engine,dict(ticket=ticket,action=action))

    def test_auth_and_scope(self):
        for who in [USER,'45']:
            with self.assertRaisesRegex(Stop,'forbidden'):self.act(who=who)
        with patch.dict(os.environ,SCM_SHIPPING_EMAIL='wrong@example.net'):
            with self.assertRaisesRegex(Stop,'forbidden'):self.act()
        for key in ('finance','intake','acceptShip','recordPayout','grant'):
            with self.assertRaises(Stop):self.act(key)
            with self.assertRaises(Stop):self.f.signed(STAFF,key)
        q=self.act()
        self.assertEqual(q['rows'],self.act(who=OWNER)['rows'])
        self.assertNotRegex(json.dumps(q),'0905111345|address|phone|email')
        self.assertEqual(len(q['rows']),5)
        self.assertEqual([r['id'] for r in q['rows'] if r['state']=='ready'],['o601'])

    def test_db_staff_without_env_rechecks_sapo_login_and_revocation(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_staff_access VALUES(?,'shipping',1,'bidder983@example.net','Test')",STAFF)
        with patch.dict(os.environ,SCM_SHIPPING_MEMBER='',SCM_SHIPPING_EMAIL=''):
            self.assertTrue(self.act()['rows'])
            for change in (dict(state='disabled'),dict(id='999'),dict(email='other@example.net'),dict(enabled=False)):
                user=dict(id=STAFF,email='bidder983@example.net',state='enabled')
                user.update(change)
                with patch.object(self.f.api,'read',return_value={'customer':user}):
                    with self.assertRaisesRegex(Stop,'forbidden'):self.act()
        with self.db.tx() as tx:tx.do("UPDATE scma_staff_access SET active=0 WHERE cid=?",STAFF)
        with self.assertRaisesRegex(Stop,'forbidden'):self.act()

    def test_select_all_one_paid_immediate_three_stack_single_parcel(self):
        # Four auction lots share one Keep Stack receipt. The other two
        # retail receipts have never been opened in the buyer's Stack.
        self.now['line_items'][0]['grams']=125
        for oid in ('902','903'):
            o=self.add(oid)
            o.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=120000)
            o['shipping_address']['name']='Địa chỉ cũ'
            o['line_items'][0].update(weight=50,weight_unit='g')
        self.f.source.update(total_weight=800)
        before=deepcopy(self.f.api.orders)
        rows=self.act()['rows']
        self.assertEqual({r['customer'] for r in rows},{USER})
        self.assertEqual({r['stackId'] for r in rows if r.get('canPack')},{'h501','h902','h903'})
        ids=['o601','h501','h902','h903']
        parcel=self.act('preview',ids=ids)
        self.assertEqual((parcel['goodsValue'],parcel['shippingPaid'],parcel['cod']),(1060000,20000,0))
        self.assertEqual(parcel['weightGrams'],1025)
        self.assertEqual(parcel['anchorId'],'601')
        self.assertFalse(parcel['stackOnly'])
        self.assertEqual(parcel['recipient']['name'],'An')
        self.assertCountEqual(parcel['orders'],['#601','#501','#902','#903'])
        self.assertEqual(parcel['extraCount'],6)
        self.assertEqual(len(parcel['lines']),7)
        def exchange(action,**params):
            return self.redeem(self.spx(parcel,action,ids=ids,**params)['ticket'],action)
        quote=exchange('quote')
        self.assertEqual((quote['order'],quote['grams'],quote['goods']),('601',1150,1060000))
        self.assertNotIn('0905111345',str(quote))
        book=exchange('book',quoteId=quote['quoteId'],total=15000)
        self.assertTrue(self.redeem(book['arm'],'arm')['armed'])
        self.assertTrue(self.act('preview',ids=ids)['spxPending'])
        self.assertEqual(self.f.api.orders,before)
        # Only Sapo fulfills the anchor. Simulate that response without a carrier call.
        self.now.update(fulfillment_status='fulfilled',
                        fulfillments=[dict(status='success',tracking_number='SPX010001',tracking_company='SPX')])
        before=deepcopy(self.f.api.orders)
        self.assertEqual(exchange('print')['tracking'],'SPX010001')
        self.assertTrue(self.send(parcel,ids)['saved'])
        rows=self.act()['rows']
        self.assertEqual({(r['state'],r['tracking'],r['trackingUrl']) for r in rows},
                         {('sent','SPX010001','https://spx.vn/track?SPX010001')})
        self.assertEqual(self.f.api.orders,before)
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT * FROM scma_shipment'),[])
            self.assertEqual(len(tx.rows('SELECT * FROM scma_pack WHERE sent IS NOT NULL')),1)

    def test_spx_tickets_are_private_short_lived_and_action_specific(self):
        parcel=self.act('preview',ids=['o601'])
        for changes in (dict(grams=True),dict(grams=50001),dict(grams=0),dict(channel='other'),
                        dict(ids=['o602']),dict(confirm='book'),dict(binding='a'*32)):
            with self.assertRaises(Stop):self.spx(parcel,**changes)
        with self.assertRaisesRegex(Stop,'forbidden'):self.spx(parcel,who=OWNER)
        with self.assertRaisesRegex(Stop,'wrong_tracking'):self.spx(parcel,'print')
        with self.assertRaisesRegex(Stop,'invalid'):self.spx(parcel,'book',quoteId='a'*32,total=-1)
        first=self.spx(parcel)['ticket']
        ticket=self.spx(parcel)['ticket']
        with self.assertRaisesRegex(Stop,'expired'):self.redeem(first)
        with self.assertRaisesRegex(Stop,'expired'):self.redeem(ticket,'arm')
        with patch.dict(os.environ,SCM_SHIPPING_EMAIL='other@example.net'):
            with self.assertRaisesRegex(Stop,'forbidden'):self.redeem(ticket)
        with self.db.tx() as tx:
            saved=str(tx.rows('SELECT * FROM scma_spx_ticket'))
            self.assertNotIn(ticket,saved)
            self.assertNotIn('0905111345',saved)
        self.assertEqual(self.redeem(ticket)['binding'],parcel['binding'])
        with self.assertRaisesRegex(Stop,'expired'):self.redeem(ticket)
        ticket=self.spx(parcel)['ticket']
        self.f.t+=91
        with self.assertRaisesRegex(Stop,'expired'):self.redeem(ticket)

    def test_spx_arm_rechecks_address_and_payment_then_prevents_double_booking(self):
        ids=['o601','h501']
        parcel=self.act('preview',ids=ids)
        quote=self.redeem(self.spx(parcel,ids=ids)['ticket'])
        booking=self.spx(parcel,'book',ids=ids,quoteId=quote['quoteId'],total=12000)['ticket']
        token=self.redeem(booking,'book')['arm']
        with self.assertRaisesRegex(Stop,'expired'):self.redeem(booking,'book')
        with patch.dict(self.now['shipping_address'],name='Người khác'):
            with self.assertRaises(Stop):self.redeem(token,'arm')
        with patch.dict(self.f.source,refunds=[{}]):
            with self.assertRaises(Stop):self.redeem(token,'arm')
        with self.db.tx() as tx:self.assertFalse(tx.rows('SELECT * FROM scma_spx_lock'))
        self.assertTrue(self.redeem(token,'arm')['armed'])
        with self.assertRaisesRegex(Stop,'expired'):self.redeem(token,'arm')
        with self.assertRaisesRegex(Stop,'spx_pending'):self.spx(parcel,ids=ids)
        with self.assertRaisesRegex(Stop,'spx_pending'):
            self.spx(parcel,'book',ids=ids,quoteId=quote['quoteId'],total=12000)

    def test_spx_reset_requires_owner_wait_current_customer_and_no_fulfillment(self):
        parcel=self.act('preview',ids=['o601'])
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_spx_lock VALUES(?,?)',parcel['binding'],self.f.t)
        with self.assertRaisesRegex(Stop,'forbidden'):self.spx(parcel,'reset')
        with self.assertRaisesRegex(Stop,'spx_pending'):self.spx(parcel,'reset',OWNER)
        self.f.t+=901
        for changes in (dict(fulfillments=[{}]),dict(customer={'id':999}),
                        dict(financial_status='pending'),dict(refunds=[{}]),dict(closed_on='closed')):
            with patch.dict(self.now,changes):
                with self.assertRaisesRegex(Stop,'wrong_tracking'):self.spx(parcel,'reset',OWNER)
        self.assertTrue(self.spx(parcel,'reset',OWNER)['saved'])
        with self.assertRaisesRegex(Stop,'spx_pending'):self.spx(parcel,'reset',OWNER)
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT expires FROM scma_pack WHERE id=?',parcel['binding'])['expires'],self.f.t+900)
            self.assertFalse(tx.rows('SELECT * FROM scma_outbound'))
        self.assertTrue(self.spx(parcel)['ticket'])

    def test_spx_no_booking_from_old_stack_address_or_partial_value(self):
        self.f.source['shipping_address']=deepcopy(self.now['shipping_address'])
        parcel=self.act('preview',ids=['h501'])
        with self.assertRaisesRegex(Stop,'ship_address'):self.spx(parcel,ids=['h501'])
        self.act('release',ids=['h501'],binding=parcel['binding'],confirm='release')
        self.f.action(USER,'requestPickup',id=self.f.kept[0])
        ids=['o601','h501']
        partial=self.act('preview',ids=ids)
        self.assertIsNone(partial['goodsValue'])
        with self.assertRaisesRegex(Stop,'review'):self.spx(partial,ids=ids)

    def test_stack_only_preparation_missing_address_no_dispatch(self):
        ids=['h501']
        parcel=self.act('preview',ids=ids)
        self.assertTrue(parcel['stackOnly'])
        self.assertEqual([parcel[k] for k in ('recipient','sapoUrl','anchorId','addressIssue')],
                         [None,'','','ship_address'])
        self.assertEqual((parcel['goodsValue'],parcel['shippingPaid'],parcel['weightGrams']),(700000,0,None))
        self.assertEqual(len([line for line in parcel['lines'] if line.get('image')]),4)
        self.assertFalse(any(r.get('canPack') for r in self.act(who=OWNER)['rows']))
        with self.assertRaisesRegex(Stop,'ship_busy'):self.f.start([self.f.kept[0]])
        with self.assertRaisesRegex(Stop,'confirm_stack'):self.send(parcel,ids)
        with self.assertRaisesRegex(Stop,'ship_address'):
            self.act('send',ids=ids,confirm='send',confirmStack=True,binding=parcel['binding'],
                     carrier='SPX',tracking='SPX1001')
        self.act('release',ids=ids,confirm='release',binding=parcel['binding'])
        self.assertTrue(all(r['state']=='kept' and not r.get('ship') for r in self.f.mine()))

    def test_stack_only_selects_one_whole_receipt_not_every_held_receipt(self):
        self.f.source['shipping_address']=deepcopy(self.now['shipping_address'])
        other=self.f.add_retail()
        parcel=self.act('preview',ids=['h501'])
        self.assertEqual((parcel['orders'],parcel['extraCount'],parcel['goodsValue']),(['#501'],4,700000))
        row=next(r for r in self.act(who=OWNER)['rows'] if r['id']=='k'+other)
        self.assertEqual((row['state'],row['canPack'],row['stackId']),('held',True,'h1402'))
        self.assertNotIn('binding',row)

    def test_stack_only_explicit_selection_discovers_and_reopens_then_send(self):
        self.f.source['shipping_address']=deepcopy(self.now['shipping_address'])
        remote=self.add('917')
        remote.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=120000)
        remote['shipping_address']['phone']='+84905111345'
        ids=['h501','h917']
        parcel=self.act('preview',ids=ids)
        self.assertEqual({r['stackId'] for r in self.act()['rows'] if r.get('canPack')},set(ids))
        self.assertTrue(parcel['stackOnly'])
        self.assertEqual(parcel['recipient']['phone'],'0905111345')
        self.assertCountEqual(parcel['orders'],['#501','#917'])
        self.assertTrue(parcel['anchorId'])
        self.assertEqual(self.act('preview',ids=ids)['binding'],parcel['binding'])
        self.assertEqual(self.f.api.calls,4)
        newer=self.f.add_retail()
        extra=next(r for r in self.act()['rows'] if r['id']=='k'+newer)
        self.assertTrue(extra['canPack'])
        self.assertNotIn('resumeIds',extra)
        with self.assertRaisesRegex(Stop,'ship_busy'):self.act('preview',OWNER,ids=['h501'])
        with self.assertRaisesRegex(Stop,'confirm_stack'):self.send(parcel,ids)
        def send():
            return self.act('send',ids=ids,confirm='send',confirmStack=True,
                            binding=parcel['binding'],carrier='SPX Express',tracking='SPX1001')
        remote['refunds']=[{}]
        with self.assertRaises(Stop):send()
        remote.pop('refunds')
        remote['shipping_address']['name']='Khác'
        with self.assertRaises(Stop):send()
        remote['shipping_address']['name']='An'
        self.assertTrue(send()['saved'])
        self.assertTrue(send()['saved'])
        self.assertEqual({r['ship']['tracking'] for r in self.f.mine() if r['ship']},{'SPX1001'})
        self.assertEqual([r['id'] for r in self.f.mine() if not r['ship']],[newer])
        with self.assertRaises(Stop):self.act('preview',ids=ids)
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT * FROM scma_shipment'),[])
            self.assertEqual(tx.rows('SELECT * FROM scma_outbound'),[])
            self.assertNotIn('0905111345',str(tx.rows('SELECT * FROM scma_pack')))

    def test_old_quick_button_cannot_automatically_add_a_paid_stack_request(self):
        f = self.f
        self.now['shipping_address'] = dict(name=sample.RECIPIENT['name'],
            phone=sample.RECIPIENT['phone'], address1=sample.RECIPIENT['address'])
        ticket = f.paid(f.kept)
        mixed = ['o601','s'+ticket]
        with self.assertRaisesRegex(Stop, 'manual_stack_required'):
            self.act('preview', ids=mixed)
        preview = self.act('preview', ids=mixed, manualStack=True)
        self.assertEqual(preview['orders'], ['#601','#501'])

    def test_stack_ticket_and_unreserved_stack_exclude_pickup(self):
        ticket=self.f.paid(self.f.kept[:1])
        self.f.action(USER,'requestPickup',id=self.f.kept[1])
        ids=['s'+ticket,'h501']
        parcel=self.act('preview',ids=ids)
        self.assertEqual(parcel['recipient'],sample.RECIPIENT)
        self.assertEqual((parcel['extraCount'],parcel['shippingPaid'],parcel['goodsValue']),(2,20000,None))
        self.assertFalse(parcel['anchorId'])
        self.assertTrue(self.send(parcel,ids)['saved'])
        self.assertEqual(sum(bool(r.get('ship')) for r in self.f.mine()),3)
        self.assertEqual(sum(r['state']=='requested' for r in self.f.mine()),1)

    def test_stack_uses_verified_customer_only_and_never_held_for_someone_else(self):
        self.f.add_retail('333')
        with self.assertRaisesRegex(Stop,'different_customer'):self.act('preview',ids=['h501','h1402'])
        with self.assertRaisesRegex(Stop,'different_customer'):self.act('preview',ids=['o601','h1402'])
        with self.assertRaises(Stop):self.act('preview',ids=['h601'])
        self.f.start()
        with self.assertRaises(Stop):self.act('preview',ids=['h501'])
        self.assertFalse(any(r.get('canPack') for r in self.act()['rows'] if r['customer']==USER))

    def test_stack_only_disagreeing_addresses_partial_and_refunded(self):
        self.f.add_retail()
        self.f.source['shipping_address']=deepcopy(self.now['shipping_address'])
        self.f.retail['shipping_address']=dict(self.now['shipping_address'],address1='Khác rồi')
        ids=['h501','h1402']
        parcel=self.act('preview',ids=ids)
        self.assertEqual((parcel['recipient'],parcel['addressIssue'],parcel['sapoUrl']),(None,'different_address',''))
        self.act('release',ids=ids,confirm='release',binding=parcel['binding'])
        for field,value in [('financial_status','pending'),('refunds',[{}]),('fulfillment_status','partial')]:
            with patch.dict(self.f.source,{field:value}):
                self.assertFalse(any(r.get('canPack') for r in self.act()['rows'] if r['number']=='#501'))
                with self.assertRaises(Stop):self.act('preview',ids=['h501'])

    def test_closed_refunded_stack_is_not_an_open_hold_or_a_shipping_candidate(self):
        self.f.source.update(financial_status='partially_refunded',refunds=[dict(id=99)])
        rows=[r for r in self.act()['rows'] if r['kind']=='stack']
        self.assertEqual(len(rows),4)
        self.assertTrue(all(r['state']=='review' and r['reviewReason']=='receipt' for r in rows))
        self.f.source.update(financial_status='refunded',cancelled_on=self.f.source['paid_on'])
        self.assertEqual([r['number'] for r in self.act()['rows']],['#601'])
        with self.db.tx() as tx:
            self.assertFalse(pack._local(tx,[])[0])
            self.assertEqual(tx.one("SELECT COUNT(*) n FROM scma_partner_stack WHERE state='kept'")['n'],4)
        parcel=self.act('preview',ids=['o601'])
        self.assertEqual(parcel['orders'],['#601'])
        self.assertEqual(parcel['extraCount'],0)
        with self.assertRaises(Stop):self.act('preview',ids=['h501'])

    def test_cancelled_receipt_drops_only_its_plain_draft_from_queue(self):
        self.f.source['shipping_address']=deepcopy(self.now['shipping_address'])
        parcel=self.act('preview',ids=['h501'])
        self.assertEqual(parcel['anchorId'],'501')
        self.f.source.update(financial_status='refunded',cancelled_on=self.f.source['paid_on'],
                             refunds=[dict(id=99)],fulfillments=[dict(status='cancelled')])
        self.f.t+=901
        for params in ({},{'customer':USER}):
            rows=self.act(**params)['rows']
            self.assertEqual([r['number'] for r in rows],['#601'])
        with self.db.tx() as tx:
            self.assertTrue(tx.one("SELECT id FROM scma_pack WHERE id=? AND sent IS NULL",parcel['binding']))
            self.assertEqual(tx.one("SELECT COUNT(*) n FROM scma_partner_stack WHERE state='kept'")['n'],4)
        for change in (dict(financial_status='partially_refunded'),dict(cancelled_on=None),
                       dict(fulfillments=[dict(status='success',tracking_number='SPX123456')]),
                       dict(fulfillments=[dict(status='pending')])):
            with patch.dict(self.f.source,change):
                self.assertTrue(any(r['number']=='#501' for r in self.act()['rows']),change)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_spx_lock VALUES(?,?)',parcel['binding'],self.f.t)
        self.assertTrue(any(r.get('bookingPending') for r in self.act()['rows']))

    def test_archived_refund_with_unresolved_history_is_not_an_actionable_draft(self):
        self.f.source['shipping_address']=deepcopy(self.now['shipping_address'])
        self.act('preview',ids=['h501'])
        self.f.source.update(financial_status='refunded',cancelled_on=self.f.source['paid_on'],
                             refunds=[dict(id=99)],closed_on=self.f.source['paid_on'],
                             fulfillments=[dict(status='success',shipment_status='cancelled')])
        for params in ({},{'customer':USER}):
            rows=[r for r in self.act(**params)['rows'] if r['kind']=='stack']
            self.assertEqual(len(rows),4)
            self.assertTrue(all(r['state']=='orderCancelled' and not r['paid'] for r in rows))
            self.assertFalse(any(set(r)&{'draft','binding','resumeIds','stackId','canPack'} for r in rows))

    def test_completed_refund_without_cancel_timestamp_is_not_a_draft(self):
        self.act('preview',ids=['h501'])
        self.f.source.update(financial_status='refunded',refunds=[dict(id=99)],cancelled_on=None)
        rows=[r for r in self.act()['rows'] if r['kind']=='stack']
        self.assertEqual(len(rows),4)
        self.assertTrue(all(r['state']=='orderRefunded' and not r.get('draft') for r in rows))

    def test_refunded_receipt_does_not_hide_a_mixed_parcel(self):
        self.act('preview',ids=['o601','h501'])
        self.f.source.update(financial_status='refunded',cancelled_on=self.f.source['paid_on'],
                             refunds=[dict(id=99)],fulfillments=[])
        rows=self.act()['rows']
        self.assertEqual({r['number'] for r in rows},{'#501','#601'})
        self.assertEqual({r['number'] for r in rows if r.get('draft')},{'#601'})
        self.assertEqual({r['number'] for r in rows if r['state']=='orderCancelled'},{'#501'})

    def test_existing_stack_request_is_still_visible_if_source_refunded(self):
        self.f.paid()
        self.f.source.update(financial_status='refunded',cancelled_on=self.f.source['paid_on'],refunds=[dict(id=99)])
        rows=[r for r in self.act()['rows'] if r['kind']=='stack']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['state'],'review')

    def test_mirrored_stack_already_fulfilled_on_sapo_is_tracking_only(self):
        self.f.source.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',
             tracking_number='SPX5000',tracking_company='SPX Express')])
        held=[r for r in self.act()['rows'] if r['kind']=='stack']
        self.assertEqual({(r['state'],r['trackingUrl']) for r in held},{('sent','https://spx.vn/track?SPX5000')})
        self.assertFalse(any(r.get('canPack') for r in held))
        with self.assertRaises(Stop):self.act('preview',ids=['h501'])
        parcel=self.act('preview',ids=['o601'])
        self.assertEqual(parcel['orders'],['#601'])
        self.assertTrue(self.send(parcel)['saved'])
        self.assertFalse(any(r.get('ship') for r in self.f.mine()))

    def test_partner_waits_for_verified_intake_and_paid_status(self):
        self.f.add_partner()
        with self.assertRaises(Stop):self.act('preview',ids=['h1401','h501'])
        self.f.receive()
        parcel=self.act('preview',ids=['h1401','h501'])
        self.assertEqual(parcel['extraCount'],6)
        with self.db.tx() as tx:tx.do("UPDATE scma_revenue SET payment='review' WHERE oid='1401'")
        with self.assertRaises(Stop):self.act('preview',ids=['h1401','h501'])
        self.assertFalse(any(r.get('canPack') for r in self.act()['rows'] if r['number']=='#1401'))

    def test_locked_attempt_preserves_parcel_until_confirmed_code(self):
        ids=['o601']
        parcel=self.act('preview',OWNER,ids=ids)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_spx_lock(pack,created) VALUES(?,?)',parcel['binding'],self.f.t)
        pending=self.act('preview',OWNER,ids=ids)
        self.assertEqual((pending['spxPending'],pending['sapoUrl'],pending.get('canResetSPX')),(True,'',None))
        with self.assertRaisesRegex(Stop,'spx_pending'):
            self.act('release',OWNER,ids=ids,confirm='release',binding=parcel['binding'])
        with self.assertRaisesRegex(Stop,'spx_pending'):self.send(parcel,ids,who=OWNER)
        self.f.t+=901
        self.assertTrue(self.act('preview',OWNER,ids=ids)['canResetSPX'])
        self.now.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',tracking_number='SPX010001')])
        booked=self.act('preview',OWNER,ids=ids)
        self.assertEqual((booked['anchorId'],booked['tracking'],booked['spxPending']),('601','SPX010001',False))
        self.assertFalse(booked.get('canResetSPX'))
        self.assertTrue(self.send(parcel,ids,who=OWNER)['saved'])
        with self.db.tx() as tx:self.assertFalse(tx.rows('SELECT * FROM scma_spx_lock'))

    def test_unknown_booking_result_outlives_lease_without_owner_privilege(self):
        ids=['o601']
        parcel=self.act('preview',ids=ids)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_spx_lock(pack,created) VALUES(?,?)',parcel['binding'],self.f.t)
            tx.do("INSERT INTO scma_staff_access VALUES('984','shipping',1,'bidder984@example.net','Test')")
        self.assertFalse(any(r.get('spxRecovery') for r in self.act(who=OWNER)['rows']))
        self.f.t+=901
        pending=self.act('preview',ids=ids)
        self.assertEqual(pending['binding'],parcel['binding'])
        self.assertTrue(pending['spxPending'])
        self.assertFalse(pending.get('canResetSPX'))
        with self.assertRaisesRegex(Stop,'ship_busy'):self.act('preview',OWNER,ids=ids)
        self.assertFalse(any(r.get('spxRecovery') for r in self.act(who='984')['rows']))
        row,=[r for r in self.act(who=OWNER)['rows'] if r.get('spxRecovery')]
        self.assertEqual(row['state'],'waiting')
        self.assertEqual(row['spxRecovery'],dict(binding=parcel['binding'],ids=ids,anchorId='601'))
        self.now.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',tracking_number='SPX010001')])
        self.assertFalse(any(r.get('spxRecovery') for r in self.act(who=OWNER)['rows']))

    def test_explicit_bundle_excludes_pickup_other_buyer_and_partner_in_transit(self):
        f=self.f
        f.add_partner()
        f.add_retail('333')
        f.action(USER,'requestPickup',id=f.kept[1])
        prior=f.api.calls
        ids=['o601','h501']
        parcel=self.act('preview',ids=ids)
        self.assertEqual(parcel['orders'],['#601','#501'])
        self.assertEqual(parcel['extraCount'],3)
        self.assertEqual(len(parcel['lines']),4)
        self.assertEqual(parcel['recipient']['phone'],'0905111345')
        self.assertIn('/admin/orders/601#scm-ship-spx',parcel['sapoUrl'])
        self.assertEqual(self.act('preview',ids=ids)['binding'],parcel['binding'])
        with self.assertRaisesRegex(Stop,'ship_busy'):self.act('preview',OWNER,ids=['o601'])
        with self.assertRaisesRegex(Stop,'ship_busy'):f.start([f.kept[0]])
        with self.assertRaisesRegex(Stop,'ship_busy'):f.action(USER,'requestPickup',id=f.kept[0])
        saved=self.send(parcel,ids)
        self.assertEqual(saved,self.send(parcel,ids))
        self.assertEqual(f.api.calls,prior)
        self.assertEqual(sum(bool((r.get('ship') or {}).get('bundled')) for r in f.mine()),3)
        self.assertEqual(len([r for r in self.act()['rows'] if r['state']=='sent']),4)
        self.assertEqual([r['state'] for r in f.mine('333')],['kept'])
        self.assertEqual([r['state'] for r in f.mine() if r['number']=='#1401'],['kept'])
        with self.assertRaises(Stop):self.act('preview',ids=ids)
        with self.assertRaises(Stop):self.send(parcel,ids,tracking='SPX010002')

    def test_discover_unmirrored_retail(self):
        o=self.add('905')
        o.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=120000)
        ids=['o601','h501','h905']
        parcel=self.act('preview',ids=ids)
        self.assertEqual(parcel['extraCount'],5)
        self.assertIn('#905',parcel['includedStack'])
        self.send(parcel,ids)
        self.assertEqual(len([r for r in self.f.mine() if (r.get('ship') or {}).get('bundled')]),5)

    def test_cancel_and_timeout(self):
        parcel=self.act('preview',ids=['o601'])
        with self.assertRaises(Stop):self.act('release',OWNER,ids=['o601'],binding=parcel['binding'],confirm='release')
        self.act('release',ids=['o601'],binding=parcel['binding'],confirm='release')
        with self.assertRaisesRegex(Stop,'expired'):self.send(parcel)
        parcel=self.act('preview',ids=['o601'])
        self.f.t+=901
        with self.assertRaisesRegex(Stop,'expired'):self.send(parcel)
        self.assertTrue(self.act('preview',OWNER,ids=['o601'])['binding'])

    def test_delayed_booking_holds_original_stack(self):
        ids=['o601','h501']
        parcel=self.act('preview',ids=ids)
        self.now.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',tracking_number='SPX010001')])
        self.f.t+=901
        self.add('602')
        with patch.object(pack,'_read',side_effect=Stop('offline')):
            pack.reconcile(self.f.engine)
            with self.assertRaisesRegex(Stop,'ship_busy'):self.f.start([self.f.kept[0]])
        with self.assertRaisesRegex(Stop,'ship_busy'):self.act('preview',OWNER,ids=['o602','h501'])
        self.f.add_retail()
        again=self.act('preview',ids=ids)
        self.assertEqual(again['binding'],parcel['binding'])
        self.assertEqual(again['tracking'],'SPX010001')
        self.assertEqual(again['orders'],parcel['orders'])
        self.assertTrue(self.send(again,ids)['saved'])
        self.assertEqual([r['state'] for r in self.f.mine() if r['number']=='#1402'],['kept'])

    def test_paid_stack_combined_and_fee_checked(self):
        f=self.f
        key=f.paid()
        q=self.act()
        self.assertEqual(len(q['rows']),2)
        self.assertNotIn(sample.RECIPIENT['phone'],str(q))
        group=self.act('preview',ids=['s'+key])
        self.assertEqual(group['recipient'],sample.RECIPIENT)
        self.assertEqual(group['extraCount'],0)
        self.assertEqual(len(group['lines']),4)
        with self.assertRaisesRegex(Stop,'ship_busy'):f.action(OWNER,'acceptShip',id=key)
        f.fee_order['refunds']=[{}]
        with self.assertRaisesRegex(Stop,'review'):self.send(group,['s'+key])
        f.fee_order.pop('refunds')
        self.send(group,['s'+key])
        f.check_group(key,'sent',4)
        f.assert_scrubbed(key)

    def test_group_by_identity_recheck_and_atomicity(self):
        self.add('603','333')
        second=self.add('602')
        ids=['o601','o602','h501']
        with self.assertRaisesRegex(Stop,'different_customer'):self.act('preview',ids=['o601','o603'])
        second['shipping_address']['phone']='0905111222'
        with self.assertRaisesRegex(Stop,'different_address'):self.act('preview',ids=ids)
        second['shipping_address']['phone']='0905111345'
        parcel=self.act('preview',ids=ids)
        self.assertEqual(len(parcel['orders']),3)
        self.now['shipping_address']['name']=second['shipping_address']['name']='Chi'
        with self.assertRaisesRegex(Stop,'changed'):self.send(parcel,ids)
        self.now['shipping_address']['name']=second['shipping_address']['name']='An'
        self.f.source['refunds']=[{'amount':100}]
        with self.assertRaises(Stop):self.send(parcel,ids)
        self.f.source.pop('refunds')
        with self.db.tx() as tx:self.assertEqual(tx.rows('SELECT * FROM scma_outbound'),[])
        self.assertTrue(self.send(parcel,ids)['saved'])
        with self.db.tx() as tx:self.assertEqual(len(tx.rows('SELECT * FROM scma_outbound')),2)

    def test_booking_cannot_authorize_another_order(self):
        parcel=self.act('preview',ids=['o601'])
        self.now.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',tracking_number='SPX010001')])
        with self.assertRaisesRegex(Stop,'wrong_tracking'):self.send(parcel,tracking='SPX1111')
        with self.assertRaisesRegex(Stop,'wrong_tracking'):self.act('release',ids=['o601'],binding=parcel['binding'],confirm='release')
        self.assertEqual(self.act('preview',ids=['o601'])['tracking'],'SPX010001')
        self.assertTrue(self.send(parcel)['saved'])
        self.add('604')
        other=self.act('preview',ids=['o604'])
        with self.assertRaisesRegex(Stop,'duplicate'):self.send(other,['o604'])

    def test_wrong_params_and_status(self):
        for ids in [None,[],['o601']*2,['o601',1],['o../abc'],['k'+self.f.kept[0]]]:
            with self.assertRaises(Stop):self.act('preview',ids=ids)
        self.now['financial_status']='pending'
        with self.assertRaises(Stop):self.act('preview',ids=['o601'])
        with self.assertRaises(Stop):self.act('queue',manager=True)
        with self.assertRaises(Stop):self.act('preview',ids=['o601'],recipient=sample.RECIPIENT)

    def test_ui_bundle_api(self):
        server=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_desk.install(server,KEY,self.f.engine,{})
        with TestClient(server.streamable_http_app()) as client:
            path='/scm/auction/shipping'
            req=dict(op='queue',proof=sign(STAFF))
            self.assertEqual(client.post(path,json=req).status_code,403)
            client.headers.update({'origin':HOST})
            self.assertEqual(client.post(path,json={'op':'queue'}).status_code,401)
            self.assertEqual(client.post(path,json=dict(op='queue',proof=sign(USER))).status_code,403)
            result=client.post(path,json=req)
            self.assertEqual(result.status_code,200)
            self.assertIn('no-store',result.headers['cache-control'])
            js=client.get(path+'.js')
            self.assertNotIn('__SHIPPING_CSS__',js.text)
            self.assertIn('export async function mount',js.text)
            self.assertNotIn('example.net',js.text)
            helper=zipfile.ZipFile(io.BytesIO(client.get(path+'-helper.zip').content))
            manifest=json.loads(helper.read('manifest.json'))
            required={'manifest.json','README.md','discount.js','assistant.js','worker.js','sapo.js','bridge.js'}
            for script in manifest['content_scripts']:required.update(script['js'])
            if manifest.get('background'):required.add(manifest['background']['service_worker'])
            self.assertTrue(required.issubset(helper.namelist()))
            self.assertIsNone(helper.testzip())
