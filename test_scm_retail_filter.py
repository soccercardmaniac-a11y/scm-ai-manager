"""The buy-now gate uses a temporary ledger and synthetic Sapo payloads."""
from copy import deepcopy
import tempfile
import unittest

from scm_bank import GATEWAY
from scm_ledger import Ledger
from scm_retail_filter import is_retail
import test_scm_winpay as wins


class Retail(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=Ledger(temp.name+'/auction',GATEWAY)
        self.item=dict(id=31,product_id=12,variant_id=13,title='Thẻ lẻ',sku=None,
                       requires_shipping=True,quantity=2,price='35000.00',total_discount=4000)
        self.order=dict(id=7001,source_name='web',currency='VND',test=False,
                        financial_status='pending',total_price=86000,total_discounts=4000,
                        shipping_lines=[dict(title='Giao hàng tận nơi',price=20000)],
                        discount_codes=[dict(code='GIAM',amount=4000)],line_items=[self.item],
                        closed_on=None,cancelled_on=None,fulfillment_status=None,fulfillments=[],refunds=[])

    def test_direct_retail_discounts_stack_and_financial_independence(self):
        with self.db.tx() as tx:
            tx.do('PRAGMA query_only=ON')
            original=deepcopy(self.order)
            self.assertTrue(is_retail(tx,self.order))
            self.assertTrue(is_retail(tx,dict(self.order,financial_status='paid')))
            self.assertEqual(original,self.order)
            for sku in ('SCM-SP-123-0','SCM-SI-234-0','SCM SLABAY',''):
                stack=dict(self.order,total_price=66000,shipping_lines=[dict(title='Keep Stack',price=0)],
                           line_items=[dict(self.item,sku=sku)],note='Gộp với thẻ đấu giá')
                self.assertTrue(is_retail(tx,stack))

    def test_no_auction_or_service_line_even_mixed_with_retail(self):
        with self.db.tx() as tx:
            other=dict(self.item,id=32,product_id=19,variant_id=20)
            markers=[dict(sku=s) for s in (' SCM-WIN-ABC', 'scma-win-TEST','scm-win-ship-abc',
                  'SCM-AUCTION-HOLD-20000','SCM-TOPUP-3','SCM-DEPOSIT','SCM-HOLD','SCM-WALLET-TOPUP')]
            markers += [dict(title='Phiên 25/12/2026 00:00 · Thẻ SCM'),
                        dict(title='SCM · Thanh toán phiên SCM-A10B2CD3E4F5 (chỉ người thắng)'),
                        dict(name='Phí giao hàng Keep Stack · AB12'),dict(tags='scm-win-v1'),
                        dict(product_type='Thanh toán đấu giá'),dict(alias='scm-dat-coc-dau-gia-20000'),
                        dict(product_id='100742234'),dict(variant_id='244307329'),dict(gift_card=True),
                        dict(requires_shipping=False)]
            for marker in markers:
                with self.subTest(marker=marker):
                    lines=[self.item,dict(other,**marker)]
                    self.assertFalse(is_retail(tx,dict(self.order,line_items=lines)))
            for prefix in ('SCMT','SCMA'):
                self.assertFalse(is_retail(tx,dict(self.order,note=prefix+'9'*24)))

    def test_invalid_duplicated_or_partly_fulfilled_order(self):
        with self.db.tx() as tx:
            for change in [dict(id=True),dict(currency='USD'),dict(source_name='pos'),dict(test=True),
                           dict(line_items=[]),dict(shipping_lines=[]),dict(shipping_lines=[{}]),
                           dict(total_price=0),dict(closed_on='closed'),dict(fulfillment_status='partial'),
                           dict(fulfillments=[{}]),dict(returns=[{}]),dict(refunds=[{}])]:
                self.assertFalse(is_retail(tx,dict(self.order,**change)),change)
            for change in [dict(id=31),dict(variant_id='13'),dict(order_id='999'),dict(product_id=None),
                           dict(requires_shipping=None),dict(fulfillment_status='success'),
                           dict(fulfillable_quantity=1),dict(fulfilled_quantity=2),dict(refunded_quantity=1),
                           dict(quantity=True),dict(quantity=0),dict(price=-1),dict(title=None,sku='')]:
                other=dict(self.item,id=32,variant_id=15)
                other.update(change)
                self.assertFalse(is_retail(tx,dict(self.order,line_items=[self.item,other])),change)

    def test_post_cancel_is_explicit_and_never_bypasses_other_checks(self):
        with self.db.tx() as tx:
            closed=dict(self.order,cancelled_on='cancelled',closed_on='closed',
                        line_items=[dict(self.item,fulfillable_quantity=0)])
            self.assertFalse(is_retail(tx,closed))
            self.assertTrue(is_retail(tx,closed,allow_cancelled=True))
            for change in [dict(cancelled_on=None),dict(refunds=[{}]),dict(fulfillments=[{}]),
                           dict(returns=[{}]),dict(line_items=[dict(self.item,fulfilled_quantity=1)]),
                           dict(line_items=[dict(self.item,sku='SCM-WIN-HIDDEN')])]:
                self.assertFalse(is_retail(tx,dict(closed,**change),allow_cancelled=True))

    def test_database_identity_blocks_win_even_if_sku_title_and_order_change(self):
        auction=wins.Payment()
        auction.setUp()
        self.addCleanup(auction.doCleanups)
        receipt=auction.start()
        with auction.db.tx() as tx:
            self.assertTrue(is_retail(tx,self.order))
            row=tx.one('SELECT * FROM scma_winpay WHERE lot=?',auction.lot)
            for change in [dict(product_id=row['pid']),dict(variant_id=receipt['variant'])]:
                self.assertFalse(is_retail(tx,dict(self.order,line_items=[dict(self.item,**change)])))
            for oid in ('7001','7001:2'):
                tx.do('UPDATE scma_winpay SET oid=? WHERE lot=?',oid,auction.lot)
                self.assertFalse(is_retail(tx,self.order))
            self.assertTrue(is_retail(tx,dict(self.order,id=70010)))

    def test_prior_payment_blocks_even_new_dispatch_and_regressed_sapo_state(self):
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_partner_dispatch
                     (cid,oid,fingerprint,state,waiting,checked,changed,number,mixed,delivery)
                     VALUES ('2','7001','abc','new',1,1,1,'#1012',0,'ship')""")
            tx.do("""INSERT INTO scma_revenue(cid,oid,created,checked,payment)
                     VALUES ('2','7001',1,1,'pending')""")
            self.assertTrue(is_retail(tx,self.order))
            for state,binding,received in [('paid',None,None),('review','verified',None),('pending',None,100)]:
                tx.do("UPDATE scma_revenue SET payment=?,binding=?,received=? WHERE oid='7001'",
                      state,binding,received)
                self.assertFalse(is_retail(tx,self.order))
                self.assertTrue(is_retail(tx,dict(self.order,id=7002)))

    def test_existing_shipment_or_historical_checkout_cannot_be_relabelled(self):
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_shipment
                  (id,seller,customer,name,phone,address,started,expires,n,state,sku,pid,variant,oid)
                  VALUES ('x','scm','2','','','',100,200,1,'review','SCM-WIN-SHIP-CODE','92','88','99')""")
            self.assertTrue(is_retail(tx,self.order))
            self.assertFalse(is_retail(tx,dict(self.order,id='99')))
            for change in [dict(product_id='92'),dict(variant_id=88)]:
                self.assertFalse(is_retail(tx,dict(self.order,line_items=[dict(self.item,**change)])))
            tx.do("INSERT INTO scma_outbound VALUES ('7001','staff',10,'SPX123')")
            self.assertFalse(is_retail(tx,self.order))
