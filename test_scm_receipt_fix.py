"""Offline tests for tightly scoped owner decisions."""
from unittest import TestCase
import scm_receipt_fix as fix
import scm_shipping_orders as feed
import scm_winpay as pay
from scm_identity import Stop
import test_scm_winbatch as fixture
from test_scm_ledger import iso


class OwnerReceipts(TestCase):
    def setUp(self):
        case=self.case=fixture.CombinedWins()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.addCleanup(case.tearDown)

    def prepare(self,manual=False):
        case=self.case
        tickets=case.batch(case.ids[:2] if manual else case.ids)
        if manual:tickets=tickets[:1]
        order,rows=case.order(tickets,pending=manual)
        order.update(fulfillments=[],refunds=[],shipping_address=dict(name='Test',address1='12 Example',phone='0900111222'))
        with case.db.tx() as tx:
            for line in order['line_items']:
                line['product_id']=int(tx.one('SELECT pid FROM scma_winpay WHERE variant=?',str(line['variant_id']))['pid'])
        if manual:
            case.sweep()
            case.t=case.deadline+1000
            order.update(financial_status='paid',paid_on=iso(case.t-1))
            rows[0].update(created_on=iso(case.t-1),receipt=dict(bank_code='TEST'),user_id=123)
            case.api.receipts['501']=rows
            reason='owner_confirmed'
        else:
            order.update(discount_codes=[dict(code='EXAMPLE')],total_discounts=50000,total_price=order['total_price']-50000)
            rows[0]['amount']=order['total_price']
            reason='owner_discount'
        case.sweep()
        self.o,self.rows=order,rows
        self.expected=dict(oid='501',number='501',prices=[l['price'] for l in order['line_items']],
            total=order['total_price'],reason=reason,discount=order['total_discounts'],coupon='' if manual else 'EXAMPLE')
        with case.db.tx() as tx:
            self.assertFalse(pay.paid_group_ok(tx,'501',order))
            self.assertEqual(feed.summary(tx,feed._project(order),case.t)['state'],'review')
            self.assertEqual(feed.summary(tx,feed._project(order),case.t)['reviewReason'],'receipt' if manual else 'discount')
            self.assertEqual(tx.one('SELECT COUNT(*) n FROM scma_winpay WHERE state="review"')['n'],len(tickets))

    def apply(self,**override):
        with self.case.db.tx() as tx:
            return fix.apply(tx,self.o,self.rows,self.case.t,**dict(self.expected,**override))

    def check_ready(self):
        self.assertEqual(self.apply(),'applied')
        self.assertEqual(self.apply(),'already')
        with self.case.db.tx() as tx:
            for entry in [feed.summary(tx,feed._project(self.o),self.case.t),feed.verify(tx,self.o,self.case.t)]:
                self.assertEqual(entry['paymentApproval'],self.expected['reason'])
                self.assertTrue(entry['paid'])
                self.assertEqual(entry['state'],'ready')
            self.assertEqual(tx.one('SELECT COUNT(*) n FROM scma_win_receipt')['n'],1)
            self.assertEqual(tx.one('SELECT total FROM scma_win_receipt')['total'],self.expected['total'])
            self.assertEqual(tx.one("SELECT COUNT(*) n FROM scma_staff_log WHERE opid LIKE 'owner-review/%'")['n'],
                             len(self.o['line_items']))
            self.assertFalse(pay.paid_group_ok(tx,'501',dict(self.o,refunds=[dict(id=43)])))

    def test_discount_receipt_for_one_order_only(self):
        self.prepare()
        self.assertRaises(Stop,self.apply,coupon='WRONG')
        self.assertRaises(Stop,self.apply,total=10)
        self.assertRaises(Stop,self.apply,oid='502')
        self.check_ready()
        with self.case.db.tx() as tx:
            item=pay._row(tx,self.case.ids[0])
            self.assertRaises(Stop,pay._amount,item,self.o)
            self.assertFalse(pay.paid_group_ok(tx,'501',dict(self.o,discount_codes=[dict(code='WRONG')])))
            self.assertFalse(pay.paid_group_ok(tx,'501',dict(self.o,total_discounts=0)))
            self.assertFalse(pay.paid_group_ok(tx,'502',dict(self.o,id='502')))

    def test_owner_confirmation_requires_paid_sapo_sale_and_preserves_provenance(self):
        self.prepare(True)
        self.rows[0]['status']='pending'
        self.assertRaises(Stop,self.apply)
        self.rows[0]['status']='success'
        self.check_ready()
        with self.case.db.tx() as tx:
            self.assertEqual(tx.one('SELECT origin,tail FROM scma_win_receipt'),dict(origin='manual',tail=None))
