"""Private MCP smoke tests on synthetic receipts, no network or live credentials."""
from copy import deepcopy
from datetime import datetime
import json
from unittest import TestCase
from unittest.mock import patch

import scm_mcp_orders as m
from scm_identity import Stop
from test_scm_desk import OWNER
from test_scm_ledger import iso
import test_scm_sapo_ship_sync as fixtures


class OwnerOrders(TestCase):
    def setUp(self):
        c = self.case = fixtures.Sync()
        self.addCleanup(c.doCleanups)
        c.setUp()
        self.engine,self.db,self.api = c.engine,c.db,c.api
        self.o = c.orders['601']

    def req(self, op, **p):
        return m.READS[op](self.engine, OWNER, p)

    def test_no_mutations_no_contacts_or_order_contents(self):
        self.o.update(note='PRIVATE',email='PRIVATE EMAIL',token='PRIVATE_TOKEN')
        self.o['line_items'][0]['title']='PRIVATE TITLE'
        before = {}
        with self.db.tx() as tx:
            for table in ('scma_pack','scma_pack_item','scma_partner_stack','scma_outbound',
                          'scma_sapo_ship_sync','scma_shipping_refunded','scma_winpay'):
                before[table] = tx.rows('SELECT * FROM '+table)
        for op in m.READS:
            summary = self.req(op)
            self.assertNotIn('rows',summary)
            self.assertLess(len(json.dumps(summary)),480)
            detail = self.req(op,limit=5) if op!='sales' else summary
            self.assertNotRegex(json.dumps(detail),'PRIVATE|0905111345|Đường|SPX|label|buyer|customer|token|receipt-stack|reference')
        self.assertFalse(self.case.posts)
        with self.db.tx() as tx:
            for table,rows in before.items():
                self.assertEqual(tx.rows('SELECT * FROM '+table),rows)

    def test_cancelled_or_refunded_receipt_never_reported_as_pending_shipment(self):
        self.o.update(financial_status='refunded',refunds=[dict(id=77)],cancelled_on=iso(self.db.now()))
        self.assertEqual(self.req('shipping',id='601')['rows'][0]['shipping'],'cancelled')
        self.o['cancelled_on']=None
        self.assertEqual(self.req('shipping',id='601')['rows'][0]['shipping'],'refunded')

    def test_sale_by_local_day_and_single_receipt_per_order(self):
        today = datetime.fromtimestamp(self.db.now(),m.VN).date()
        midnight = int(datetime(today.year,today.month,today.day,tzinfo=m.VN).timestamp())
        self.o.update(created_on=iso(midnight), total_discounts=50000,total_price=90000)
        self.api.orders.extend([dict(self.o,id=602,created_on=iso(midnight-1)),
            dict(self.o,id=603,source_name='pos'),dict(self.o,id=604,test=True),
            dict(self.o,id=605,financial_status='pending'),dict(self.o,id=606,cancelled_on=iso(midnight)),
            dict(self.o,id=607,financial_status='partially_refunded',total_refunded=2000),
            dict(self.o,id=608,financial_status='refunded'),dict(self.o,id=609,financial_status='partially_paid'),
            dict(self.o,id=610,total_price=90001),dict(self.o,id=611,currency='USD'),
            dict(self.o,id=612,total_price=20000,shipping_lines=[],total_discounts=0,
                 line_items=[dict(quantity=1,price=20000,requires_shipping=False,sku='SCM-WIN-SHIP-ABCDE')]),
            dict(self.o,id=613,total_price=20000,shipping_lines=[],total_discounts=0,
                 line_items=[dict(quantity=1,price=20000,requires_shipping=False,sku='SCM-TOPUP')])])
        sales = self.req('sales')
        self.assertEqual(sales['from'],str(today))
        self.assertEqual((sales['paid_goods'],sales['fee_only']), (2,1))
        self.assertEqual((sales['gross_vnd'],sales['goods_net_vnd'],sales['discounts_vnd']),(820000,770000,50000))
        self.assertEqual((sales['shipping_vnd'],sales['paid_vnd']),(40000,810000))
        self.assertEqual(sales['excluded'],dict(pending=1,cancelled=1,partially_refunded=1,refunded=1,
            partially_paid=1,review=1,other_currency=1,non_goods=1))
        self.assertEqual((sales['known_refunds_vnd'],sales['unknown_refund_count']),(2000,1))
        self.assertEqual(sales['excluded_invoice_vnd'],dict(partially_refunded=90000,
                refunded=90000,partially_paid=90000))
        self.assertTrue(sales['partial'])
        prior = str(today-m.timedelta(days=1))
        self.assertEqual(self.req('sales',to=prior)['paid_vnd'],90000)
        self.assertEqual(self.req('sales',**{'from':prior})['paid_goods'],3)

    def test_payment_group_discount_does_not_multiply_by_lots(self):
        p = self.req('payments',id=501)
        self.assertEqual((p['count'],p['lots'],p['matched_receipts_vnd']),(1,4,700000))
        with self.db.tx() as tx:
            tx.do("UPDATE scma_win_receipt SET total=650000 WHERE oid='501'")
            tx.do("INSERT INTO scma_win_approval VALUES('501',1,'owner_discount',50000,'PRIVATE')")
            tx.do("INSERT INTO scma_retail_expiry(oid,created,signature,state,attempted,due) VALUES('601',?,'PRIVATE','review',1,0)",self.db.now())
        p = self.req('payments',limit=6)
        self.assertEqual(p['matched_receipts_vnd'],650000)
        self.assertEqual(p['rows'][0]['discount_vnd'],50000)
        self.assertEqual(p['retail_expiry'],{'review':1})
        self.assertNotIn('PRIVATE',str(p))
        with self.db.tx() as tx:
            tx.do("UPDATE scma_win_receipt SET match_state='review' WHERE oid='501'")
        p = self.req('payments',state='review')
        self.assertEqual((p['count'],p['matched_receipts_vnd']), (1,0))
        self.assertEqual(self.req('payments',id='601')['auction'],{})

    def test_single_order_and_buyer_scope_filters_provider_leak(self):
        self.api.orders.extend([dict(self.case.f.source,id='888',customer={'id':777}),
            dict(self.case.f.source,id='889',customer_id='444')])
        with patch.object(self.api,'read',wraps=self.api.read) as read:
            unique = self.req('orders',id=601)
            self.assertEqual(read.call_count,1)
            self.assertEqual(read.call_args.args[1],'orders/601.json')
        self.assertEqual(unique['rows'][0]['shipping'],'draft')
        self.assertEqual(self.req('orders',number='#601')['count'],1)
        stack = self.req('stack',related_to='601',limit=6)
        self.assertEqual([r['id'] for r in stack['rows']],['501'])
        self.assertEqual(stack['shipping'],{'draft':1})
        self.case.case.act('release',ids=self.case.ids,confirm='release',binding=self.case.pack)
        result = self.req('shipping',related_to='601')
        self.assertEqual(result['shipping'],{'held':1,'ready':1})
        self.assertEqual(self.req('stack',state='held',related_to='601')['count'],1)
        self.assertFalse(self.case.posts)

    def test_page_bounds_duplicate_receipts_never_double_count(self):
        self.api.orders=[dict(self.o,id=str(i)) for i in range(1,101)]
        first = self.req('sales',pages=1)
        self.assertTrue(first['partial'] and first['more'])
        self.assertEqual(first['paid_goods'],100)
        result=self.req('orders',limit=2,offset=7)
        self.assertEqual(result['next_offset'],9)
        self.assertEqual([r['id'] for r in result['rows']],['8','9'])
        with self.assertRaisesRegex(Stop,'orders_unavailable'): self.req('sales',pages=2)
        with patch.object(self.api,'read',side_effect=Exception('PRIVATE KEY')):
            with self.assertRaisesRegex(Stop,'^orders_unavailable$'): self.req('orders')

    def test_schema_rejects_ambiguous_scopes_before_fetch(self):
        with patch.object(self.api,'read') as read:
            for op,params in [('sales',{'pages':5}),('sales',{'from':'2020-12-01'}),
                    ('sales',{'to':'2099-12-12'}),('sales',{'from':'2026-02-31'}),
                    ('shipping',{'limit':True}),('orders',{'id':'../../users'}),
                    ('orders',{'number':1,'id':1}),('stack',{'state':'bad'}),
                    ('orders',{'related_to':1,'number':1}),('payments',{'id':'501:abc'}),
                    ('payments',{'offset':20}),('stack',{'customer_id':'222'})]:
                with self.assertRaisesRegex(Stop,'invalid'): self.req(op,**params)
            read.assert_not_called()
            for op in m.READS:
                with self.assertRaisesRegex(Stop,'forbidden'):m.READS[op](self.engine,None,{})

    def _handoff(self):
        c=self.case
        # Simulate an already approved, durable manual handoff with sync still pending.
        c.queue()
        with self.db.tx() as tx:
            tx.do("UPDATE scma_pack SET sent=?,tracking=?,carrier='SPX Express' WHERE id=?",
                  self.db.now(),fixtures.CODE,c.pack)

    def test_sync_needs_sent_parcel_and_exact_fresh_preview(self):
        invoke=lambda *args,**kw:m.sync_parcel(self.engine,OWNER,dict(id=501),*args,**kw)
        with self.assertRaisesRegex(Stop,'not_found'):invoke()
        self.case.queue()
        with self.assertRaisesRegex(Stop,'not_found'):invoke()
        self._handoff()
        preview=invoke()
        self.assertFalse(self.case.posts)
        self.assertEqual(preview['orders'],['501','601'])
        self.assertNotIn(fixtures.CODE,str(preview))
        self.assertEqual(preview['possible_sapo_copies'],2)
        with self.assertRaisesRegex(Stop,'changed'):invoke(True)
        with self.assertRaisesRegex(Stop,'changed'):invoke(True,expected=dict(preview,orders=['501']))
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sapo_ship_sync SET tracking='SPXVNA11122' WHERE pack=?",self.case.pack)
            tx.do("UPDATE scma_pack SET tracking='SPXVNA11122' WHERE id=?",self.case.pack)
        with self.assertRaisesRegex(Stop,'changed'):invoke(True,expected=preview)
        self.assertFalse(self.case.posts)
        with self.assertRaisesRegex(Stop,'invalid'):
            m.sync_parcel(self.engine,OWNER,dict(id='501',tracking='ABC'))
        # Return the synthetic carrier to the code its fixture will acknowledge.
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sapo_ship_sync SET tracking=? WHERE pack=?",fixtures.CODE,self.case.pack)
            tx.do("UPDATE scma_pack SET tracking=? WHERE id=?",fixtures.CODE,self.case.pack)
        current=invoke(True,expected=invoke())
        self.assertEqual(current['synced'],2)
        self.assertEqual([oid for oid,_ in self.case.posts],['501','601'])
        with self.assertRaisesRegex(Stop,'already_synced'):invoke(True,expected=preview)
        self.assertEqual(len(self.case.posts),2)

    def test_synced_does_not_mean_delivered_or_handed_off(self):
        self.case.queue()
        self.case.check()
        self.assertEqual(self.req('shipping')['shipping'],dict(booked=2))
        self.assertNotIn('carrier',self.req('shipping',id=601)['rows'][0])
        self.o['fulfillments'][0].update(tracking_number='SPX99999999')
        row=self.req('shipping',id=601)['rows'][0]
        self.assertEqual((row['shipping'],row['reason']),('review','tracking_conflict'))

    def test_recheck_after_ambiguous_post_cannot_issue_new_post(self):
        self._handoff()
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sapo_ship_sync SET attempted=1,state='review'")
        preview=m.sync_parcel(self.engine,OWNER,{'id':601})
        self.assertEqual(preview['possible_sapo_copies'],0)
        result=m.sync_parcel(self.engine,OWNER,{'id':601},True,expected=preview)
        self.assertEqual(result['review'],2)
        self.assertFalse(self.case.posts)

    def test_one_read_within_report_bundle_no_mutable_or_cross_request_cache(self):
        with patch.object(self.api,'read',wraps=self.api.read) as read:
            with m.report_scope():
                self.req('orders')
                rows,_=m._orders(self.engine,1)
                rows[0]['line_items'][0]['quantity']=555
                self.req('shipping')
                self.req('stack')
                self.assertEqual(self.req('sales')['paid_vnd'],840000)
                self.assertEqual(read.call_count,1)
                self.req('orders',id=501)
                self.req('stack',related_to=501)
                self.req('orders',related_to=501)
                self.assertEqual(read.call_count,2)
            self.o['financial_status']='pending'
            with m.report_scope():
                self.assertEqual(self.req('sales')['paid_vnd'],700000)
                self.assertEqual(read.call_count,3)
            self.req('orders')
            self.assertEqual(read.call_count,4)

    def test_integrated_source_is_observed_and_never_a_post_target(self):
        c=self.case
        with self.db.tx() as tx:
            cid=str(self.o['customer']['id'])
            m.sync.enqueue(tx,c.pack,cid,c.orders,fixtures.CODE,self.db.now(),integrated_anchor='601')
            tx.do("UPDATE scma_pack SET sent=?,tracking=?,carrier='SPX Express' WHERE id=?",
                  self.db.now(),fixtures.CODE,c.pack)
        c.record('601',service='spx_express')
        preview=m.sync_parcel(self.engine,OWNER,dict(id=501))
        self.assertEqual(preview['possible_sapo_copies'],1)
        response=m.sync_parcel(self.engine,OWNER,dict(id=501),True,expected=preview)
        self.assertEqual(response['synced'],2)
        self.assertEqual([oid for oid,_ in c.posts],['501'])

    def test_manual_handoff_tracking_not_missing_even_before_sapo_responds(self):
        c=self.case
        c.case.send({'binding':c.pack},ids=c.ids,tracking=fixtures.CODE)
        report=self.req('stack',id=501)
        self.assertEqual(report['shipping'],{'sent':1})
        self.assertTrue(report['rows'][0]['tracking'])
        self.assertEqual(report['missing_tracking'],0)
        self.assertNotIn(fixtures.CODE,str(report))
        self.assertFalse(c.posts)

    def test_related_order_scope_is_stable_across_plain_pages(self):
        first=[dict(self.o,id=str(i),customer={'id':333}) for i in range(1,101)]
        second=[dict(self.case.f.source,id='666'),dict(self.case.f.source,id='667',customer={'id':333})]
        def read(c,path,**filters):
            if path=='orders/601.json': return {'order':self.o}
            self.assertNotIn('customer_id',filters)
            return {'orders':first if filters['page']==1 else second}
        with patch.object(self.api,'read',side_effect=read):
            one=self.req('stack',related_to=601)
            self.assertEqual((one['count'],one['more']),(0,True))
            two=self.req('stack',related_to=601,page=2,limit=4)
            self.assertEqual((two['count'],two['more']),(1,False))
            self.assertEqual(two['rows'][0]['id'],'666')
