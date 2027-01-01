"""Offline contract for one discounted SKU alongside full-price Sapo items."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

import scm_offer_receipts as receipts
import scm_partner_finance as finance
import scm_partner_orders as partners
import scm_partner_stack as stack
import scm_retail_timeout as expiry
import scm_shipping_orders as shipping
import scm_winpay as pay
import test_scm_offers as base
import test_scm_winbatch as wins
from scm_identity import Stop
from test_scm_ledger import iso


class Mixed(unittest.TestCase):
    setUp=base.Offers.setUp
    call=base.Offers.call
    new=base.Offers.new
    accept=base.Offers.accept
    code=base.Offers.code
    order=base.Offers.order

    def mixed(self,paid=True,keep=False):
        order=self.order(paid)
        order['line_items'].insert(0,dict(id=20,product_id=93,variant_id=89,sku='SCM-OTHER',
            title='Sleeves',quantity=2,price=13000,requires_shipping=True,fulfillment_status=None))
        order['total_price']+=26000
        if keep:
            order.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=53000)
        return order

    def state(self):
        with self.db.tx() as tx:
            return tx.one("SELECT state FROM scma_buy_offer WHERE variant='88'")['state']

    def test_paid_order_and_shipping_seen_on_both_feeds(self):
        o=self.mixed(paid=False)
        expiry.sweep(self.engine)
        self.assertEqual(self.state(),'ordered')
        with self.db.tx() as tx:self.assertFalse(receipts.release_ok(tx,o))
        o.update(financial_status='paid',paid_on=iso(self.t),
                 shipping_address=dict(name='Fixture',phone='0900000000',address1='1 Test St'))
        expiry.sweep(self.engine)
        self.assertEqual(self.state(),'paid')
        with self.db.tx() as tx:
            self.assertTrue(receipts.release_ok(tx,o))
            self.assertEqual([i['quantity'] for i in shipping.verify(tx,o,self.t)['lines']],[2,1])
            short=shipping._project(dict(o,paid_on=None))
            self.assertNotIn('SCMO',str(short))
            self.assertTrue(receipts.release_ok(tx,short,summary=True))
            self.assertFalse(receipts.release_ok(tx,short))
            self.assertEqual(shipping.summary(tx,short,self.t)['state'],'ready')
            with self.assertRaises(Stop):shipping.verify(tx,short,self.t)
        self.assertEqual(self.api.posts,[])

    def test_keep_stack_imports_all_physical_units_once(self):
        o=self.mixed(keep=True)
        receipts.observe(self.db,[o])
        oid=str(o['id'])
        stack._discover(self.engine,self.actor,oid)
        stack._discover(self.engine,self.actor,oid)
        with self.db.tx() as tx:
            rows=tx.rows('SELECT * FROM scma_partner_stack WHERE oid=?',oid)
            self.assertEqual(len(rows),1)
            self.assertEqual((rows[0]['customer'],rows[0]['state']),(self.actor,'kept'))
            self.assertEqual([l['quantity'] for l in json.loads(rows[0]['lines'])],[2,1])
            self.assertEqual(shipping.verify_stack(tx,o,self.t)['state'],'held')
            self.assertTrue(stack._verify(tx,rows[0],o,self.t,'requestPickup'))
            self.assertFalse(stack._verify(tx,rows[0],dict(o,refunds=[{}]),self.t,'requestPickup'))
        self.assertFalse(self.api.posts)

    def test_free_shipping_only_when_payment_balances(self):
        o=self.mixed()
        o['line_items'][0].update(quantity=40)
        o.update(shipping_lines=[dict(title='Free shipping',price=0)],total_price=547000)
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'paid')
        with self.db.tx() as tx:
            self.assertTrue(receipts.release_ok(tx,o))
            self.assertFalse(receipts.release_ok(tx,dict(o,total_price=567000)))
            self.assertFalse(receipts.release_ok(tx,dict(o,shipping_lines=[])))

    def test_ineligible_mix_never_releases_goods(self):
        o=self.mixed()
        extra,target=o['line_items']
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'paid')
        invalid=[dict(o,**fields) for fields in (
            dict(customer={'id':self.alt}),dict(customer_id=self.alt),dict(total_price=73001),
            dict(source_name='admin'),dict(refunds=[{}]),dict(returns=[{}]),dict(test=True),
            dict(paid_on=iso(self.t+43200)),dict(total_discounts=7999),dict(cancelled_on=iso(self.t)),
            dict(id=777),dict(shipping_lines=[dict(price=20000,title='Keep Stack')]),
            dict(discount_codes=[dict(o['discount_codes'][0],amount=7999)]),
            dict(discount_codes=o['discount_codes']+[dict(code='OTHER')]),
            dict(line_items=[target,target],total_price=82000),
            dict(line_items=[extra,extra,target],total_price=99000),
            dict(line_items=[extra,dict(target,quantity=2)],total_price=108000),
            dict(line_items=[extra,dict(target,variant_id=95)]),
            dict(line_items=[extra,dict(target,product_id=91)]),
            dict(line_items=[extra,dict(target,price=34500)],total_price=72500),
            dict(line_items=[extra,dict(target,quantity=True)]),
            dict(line_items=[extra,dict(target,total_discount=7000)]),
            dict(line_items=[extra,dict(target,total_discount=8000,discount_allocations=[dict(amount=4000)])]),
            dict(line_items=[extra,dict(target,discount_allocations=[dict(amount=4000)]*2)]),
        )]
        for change in (dict(requires_shipping=False),dict(gift_card=True),dict(is_gift=True),
                       dict(variant_id=244307329),dict(product_id=100742234),
                       dict(product_id=100249666),dict(product_id=101907332),dict(variant_id=246378251),
                       dict(sku='SCM-WIN-SHIP-1'),dict(sku='SCM-WIN-1'),dict(sku='SCM-OFFER-2'),
                       dict(sku='SCM-WIN-'+'A'*24),
                       dict(sku='SCM-DEPOSIT-1'),dict(sku='SCM-SI-99'),dict(sku='SCM-TOPUP-9'),
                       dict(title='Phí ship Keep Stack'),dict(product_type='Đấu giá'),
                       dict(variant_id=None),dict(variant_id=88),dict(returned_quantity=1),
                       dict(sku='SCM-ADMIN-1'),dict(id=19),dict(order_id=456),
                       dict(total_discount=8000),dict(discount_allocations=[dict(amount=8000)])):
            invalid.append(dict(o,line_items=[dict(extra,**change),target]))
        with self.db.tx() as tx:
            for index,order in enumerate(invalid):
                with self.subTest(case=index):
                    self.assertFalse(receipts.release_ok(tx,order))
                    self.assertFalse(receipts.release_ok(tx,shipping._project(order),summary=True))
            tx.do('UPDATE scma_buy_offer SET rule=NULL')
            self.assertFalse(receipts.release_ok(tx,o))

    def test_only_agreements_live_at_checkout_block_the_second_item(self):
        o=self.mixed()
        self.api.product['variants'].append(dict(self.v,id=89,sku='SCM-OTHER',title='B'))
        o['line_items'][0]['product_id']=92
        second=self.call(self.actor,'create',product='92',variant='89',price=12000)['offer']
        self.call(base.OWNER,'accept',second)
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'review')
        self.t+=43201
        self.call(self.actor,'mine')
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'review')

    def test_later_agreement_does_not_invalidate_earlier_payment(self):
        o=self.mixed()
        self.api.product['variants'].append(dict(self.v,id=89,sku='SCM-OTHER',title='B'))
        o['line_items'][0]['product_id']=92
        self.t+=100
        second=self.call(self.actor,'create',product='92',variant='89',price=12000)['offer']
        self.call(base.OWNER,'accept',second)
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'paid')

    def seller(self,cid,pid,vid,sku,price):
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_partner(cid,active) VALUES(?,1)',cid)
            tx.do("""INSERT INTO scma_partner_product
                  (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                  VALUES(?,'op','abc',?,?,'Goods',?,?,'published',?)""",
                  cid,'item'+cid,pid,price,self.t-120,json.dumps({vid:sku}))

    def test_two_sellers_one_discount_stable_across_projections(self):
        self.seller('44','92','88','SCM-SP-1',35000)
        self.seller('45','93','89','SCM-SP-2',13000)
        self.v['sku']='SCM-SP-1'
        o=self.mixed(keep=True)
        o['line_items'][0]['sku']='SCM-SP-2'
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'paid')
        detail=deepcopy(o)
        detail['line_items'][1]['discount_allocations']=[dict(amount=8000,code='SENSITIVE')]
        short=shipping._project(detail)
        self.assertNotIn('SENSITIVE',str(short))
        self.assertEqual(short['line_items'][1]['total_discount'],8000)
        with self.db.tx() as tx:
            for seller,expected in (('44',27000),('45',26000)):
                owned=partners._owned(tx,seller,owner=True)
                p=partners._project(o,owned,self.t)
                def amount(order):return finance._amount(tx,seller,order,p[0],p[1],owned)
                self.assertEqual(amount(o)[0],expected)
                self.assertEqual(amount(o),amount(detail))
                self.assertEqual(amount(o),amount(short))
                for total,alloc in [(0,[dict(amount='8000.00')]),(8000,[]),('8000.00',[dict(amount=0)]),
                                    (None,None),('',[dict(amount=8000)])]:
                    projected=deepcopy(o)
                    projected['line_items'][1].update(total_discount=total,discount_allocations=alloc)
                    for copy in (projected,shipping._project(projected)):
                        self.assertTrue(receipts.release_ok(tx,copy))
                        self.assertEqual(amount(o),amount(copy))
                self.assertIsNone(amount(dict(o,customer={'id':self.alt})))
                wrong=deepcopy(o)
                wrong['line_items'][0]['total_discount']=8000
                self.assertIsNone(amount(wrong))
                partners._record(tx,seller,p,self.t,o)
                sale=tx.one('SELECT payment,gross FROM scma_revenue WHERE cid=?',seller)
                self.assertEqual(sale,dict(payment='paid',gross=expected))
            self.assertEqual(tx.one("SELECT COUNT(*) AS n FROM scma_partner_stack WHERE valid=1")['n'],2)
            tx.do("UPDATE scma_partner SET active=0 WHERE cid='45'")
            self.assertFalse(receipts.release_ok(tx,o))

    def test_unrelated_coupons_still_cannot_be_prorated(self):
        o=self.mixed()
        o['discount_codes']=[dict(code='GENERIC',amount=8000)]
        with self.db.tx() as tx:
            own={'88':dict(pid='92',sku=self.v['sku'],created=0,name='Target')}
            p=partners._project(o,own,self.t)
            self.assertIsNone(finance._amount(tx,'44',o,p[0],p[1],own))

    def test_partner_reads_retain_conflicts_without_private_coupon_payloads(self):
        self.seller('44','92','88','SCM-SP-1',35000)
        self.v['sku']='SCM-SP-1'
        o=self.mixed(keep=True)
        o['customer_id']=self.actor
        o['line_items'][1]['discount_allocations']=[dict(amount=8000,code='PRIVATE-ALLOCATION')]
        oid=str(o['id'])
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'paid')
        for change in ({},dict(discount_codes=[dict(o['discount_codes'][0],amount=7999)]),
                       dict(returns=[dict(name='PRIVATE-RETURN')]),dict(customer={'id':self.alt}),
                       dict(customer_id=None,discount_codes=[dict(o['discount_codes'][0],amount=9000)])):
            with self.subTest(fields=list(change)),patch.dict(o,change):
                views=[partners._single(self.api,self.api,oid,buyer_id=True)]
                for response in ([deepcopy(o)],[dict(id=oid)]):
                    with patch.object(self.api,'_find_orders',create=True,return_value=response):
                        views.append(partners._scan(self.api,self.api,1,0)[0][oid])
                with self.db.tx() as tx:
                    own=partners._owned(tx,'44',owner=True)
                    for clean in views:
                        self.assertNotIn('PRIVATE-',str(clean))
                        self.assertNotIn('SCMO',str(clean))
                        self.assertEqual(clean['line_items'][1]['total_discount'],8000)
                        self.assertEqual(receipts.release_ok(tx,clean),not change)
                        p=partners._project(clean,own,self.t)
                        result=finance._amount(tx,'44',clean,p[0],p[1],own)
                        if change:self.assertIsNone(result)
                        else:self.assertEqual(result[0],27000)


class WinnerAndOffer(unittest.TestCase):
    """Issue a signed retail deal and real leases in the same offline ledger."""
    view=wins.CombinedWins.view
    batch=wins.CombinedWins.batch
    sweep=wins.CombinedWins.sweep
    assertSettled=wins.CombinedWins.assertSettled
    tearDown=wins.CombinedWins.tearDown
    new=Mixed.new
    accept=Mixed.accept
    code=Mixed.code
    state=Mixed.state
    seller=Mixed.seller

    def call(self,*args,**kw):
        if type(args[0]) is dict:return wins.CombinedWins.call(self,*args,**kw)
        return base.Offers.call(self,*args,**kw)

    def setUp(self):
        wins.CombinedWins.setUp(self)
        self.actor='222'
        self.api.products[92]=base.Shop(self.db).product
        self.v=self.api.products[92]['variants'][0]
        limit=patch.object(base.m.auth,'throttle')
        limit.start()
        self.addCleanup(limit.stop)

    def bundle(self,count=2,*,keep=False,pending=False,extra=True):
        self.lots=self.ids[:count]
        tickets=(self.batch(self.lots) if count>1 else
                 [pay.prepare(self.engine,self.actor,dict(lot=self.lots[0]))])
        code=self.code()
        o,rows=wins.CombinedWins.order(self,tickets,stack=keep,pending=pending)
        for line in o['line_items']:
            pid=line['variant_id']-1000
            item=self.api.products[pid]
            line.update(product_id=pid,product_type=item['product_type'],name=item['name'],
                        alias=item['alias'],title=item['name'],tags=item['tags'])
        o['line_items'].insert(1,dict(product_id=92,variant_id=88,sku=self.v['sku'],title='Toploader',
                    quantity=1,price='35000.00',requires_shipping=True,total_discount='0.00',
                    discount_allocations=[dict(amount='8000.00')]))
        if extra:o['line_items'].append(dict(product_id=93,variant_id=89,sku='SCM-A',title='Sleeves',
                                         quantity=2,price=13000,requires_shipping=True))
        o.update(total_discounts=8000,discount_codes=[dict(code=code,amount=8000)],
                 total_price=o['total_price']+27000+(26000 if extra else 0),
                 shipping_address=dict(name='Fixture',phone='0900000000',address1='1 Test St'))
        rows[0]['amount']=o['total_price']
        return o,rows

    def test_win_payment_pins_deal_and_releases_both_views(self):
        o,rows=self.bundle(pending=True)
        self.sweep()
        self.assertEqual(self.state(),'ordered')
        with self.db.tx() as tx:self.assertFalse(receipts.release_ok(tx,o))
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.receipts['501']=rows
        self.t+=35
        self.sweep()
        self.assertSettled(self.lots)
        self.assertEqual(self.state(),'paid')
        receipts.observe(self.db,[o])
        with self.db.tx() as tx:
            for saved in (o,shipping._project(o),partners._single(self.api,self.api,'501',buyer_id=True)):
                self.assertTrue(receipts.release_ok(tx,saved))
                self.assertTrue(pay.paid_group_ok(tx,'501',saved))
            self.assertEqual(shipping.verify(tx,o,self.t)['state'],'ready')
            self.assertEqual(shipping.summary(tx,shipping._project(dict(o,paid_on=None)),self.t)['state'],'ready')
            self.assertEqual(tx.one("SELECT COUNT(*) n FROM scma_buy_event WHERE action='paid'")['n'],1)
            self.assertEqual(tx.one("SELECT total FROM scma_win_receipt WHERE oid='501'")['total'],413000)
            self.assertFalse(receipts.win_discount(tx,dict(o,id='510'),'222'))
            self.assertFalse(receipts.win_discount(tx,o,'333'))

    def test_keep_stack_one_delivery_four_independent_wins_and_retail(self):
        o,rows=self.bundle(4,keep=True)
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'ordered')
        with self.db.tx() as tx:
            self.assertFalse(receipts.release_ok(tx,o))
            self.assertFalse(stack._retail(tx,o,self.t))
        self.sweep()
        self.assertSettled(self.lots,method='stack')
        for _ in range(2):
            stack._discover(self.engine,self.actor,'501')
            with self.db.tx() as tx:stack._mirror(tx,self.actor,None)
        with self.db.tx() as tx:
            self.assertTrue(receipts.release_ok(tx,o))
            self.assertEqual(shipping.verify_stack(tx,o,self.t)['state'],'held')
            held=tx.rows("SELECT * FROM scma_partner_stack WHERE valid=1")
            self.assertEqual(len(held),5)
            self.assertEqual(sum(r['origin']=='winner' for r in held),4)
            for r in held:
                self.assertEqual(r['customer'],'222')
                self.assertTrue(stack._verify(tx,r,o,self.t,'requestPickup'))
                self.assertFalse(stack._verify(tx,r,dict(o,refunds=[{}]),self.t,'requestPickup'))
            retail=next(r for r in held if r['origin']=='retail')
            self.assertEqual([l['quantity'] for l in json.loads(retail['lines'])],[1,2])

    def test_retail_poll_alone_cannot_mark_a_bad_qr_paid(self):
        o,rows=self.bundle()
        rows[0]['amount']-=1
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'ordered')
        self.sweep()
        receipts.observe(self.db,[o])
        self.assertEqual(self.state(),'review')
        with self.db.tx() as tx:
            self.assertFalse(receipts.release_ok(tx,o))
            self.assertFalse(tx.one("SELECT 1 FROM scma_buy_event WHERE action='paid'"))
            self.assertFalse(tx.one("SELECT 1 FROM scma_sale WHERE status='paid'"))
            self.assertFalse(tx.one('SELECT 1 FROM scma_win_receipt'))

    def test_full_winner_revenue_and_only_discounted_partner_bears_cut(self):
        self.seller('44','92','88','SCM-SP-1',35000)
        self.v['sku']='SCM-SP-1'
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('45',1)")
            tx.do("INSERT INTO scma_partner_lot(lot,cid) VALUES(?,'45')",self.ids[0])
        o,_=self.bundle(1,extra=False,keep=True)
        o['line_items'][1].pop('discount_allocations')
        self.sweep()
        self.assertSettled(self.lots,method='stack')
        self.assertEqual(partners.dispatch(self.engine),2)
        with self.db.tx() as tx:
            revenue=tx.rows("SELECT cid,payment,gross FROM scma_revenue ORDER BY cid")
            self.assertEqual(revenue,[dict(cid='44',payment='paid',gross=27000),
                                      dict(cid='45',payment='paid',gross=170000)])
            self.assertEqual(len(tx.rows("SELECT * FROM scma_partner_stack WHERE valid=1")),2)

    def test_reject_changed_win_offer_or_seller_even_after_settlement(self):
        o,rows=self.bundle(1,extra=False)
        self.sweep()
        self.assertSettled(self.lots)
        win,deal=o['line_items']
        invalid=[dict(o,line_items=[dict(win,**delta),deal]) for delta in (
            dict(product_id=100249666),dict(sku='SCM-WIN-'+'F'*24),dict(variant_id=999999),
            dict(total_discount=8000),dict(discount_allocations=[dict(amount=1)]),
            dict(price=169999),dict(quantity=2),dict(gift_card=True),dict(requires_shipping=False))]
        invalid.extend([dict(o,line_items=[deal],total_price=47000),
                        dict(o,line_items=[win,dict(deal,price=27000)],total_price=209000),
                        dict(o,line_items=[win,dict(deal,variant_id=89)]),
                        dict(o,customer_id=333),dict(o,refunds=[{}]),dict(o,discount_codes=[]),
                        dict(o,total_price=197000,shipping_lines=[dict(price=0,title='Free shipping')])])
        with self.db.tx() as tx:
            self.assertTrue(receipts.release_ok(tx,o))
            for altered in invalid:
                self.assertFalse(receipts.release_ok(tx,altered))
                self.assertFalse(receipts.release_ok(tx,shipping._project(altered),summary=True))
            tx.do("INSERT INTO scma_win_approval VALUES('501',?,'owner_confirmed',0,'')",self.t)
            self.assertFalse(receipts.release_ok(tx,o))
            self.assertFalse(receipts.win_discount(tx,o,'222'))
            tx.do("DELETE FROM scma_win_approval")

    def test_failed_last_win_rolls_back_the_retail_payment_binding(self):
        o,rows=self.bundle()
        with self.db.tx() as tx:
            self.assertTrue(receipts.win_discount(tx,o,self.actor))
            tx.do("""CREATE TRIGGER block_second BEFORE UPDATE OF status ON scma_sale
                     WHEN NEW.status='paid' AND NEW.stop=(SELECT max(stop) FROM scma_sale
                          WHERE lot IN (SELECT lot FROM scma_winpay WHERE state='ready'))
                     BEGIN SELECT RAISE(IGNORE); END""")
        pay.record(self.db,self.lots[0],'501',o,rows)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_buy_offer WHERE oid IS NOT NULL'))
            self.assertFalse(tx.one("SELECT 1 FROM scma_buy_event WHERE action='paid'"))
            self.assertFalse(tx.one("SELECT 1 FROM scma_sale WHERE status='paid'"))
            self.assertFalse(tx.one('SELECT 1 FROM scma_win_receipt'))
            tx.do('DROP TRIGGER block_second')
