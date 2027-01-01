"""One real SQLite ledger, fake Sapo order and QR, no network or customer data."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import scm_desk as desk
import scm_offer_receipts as offers
import scm_partner_orders as partners
import scm_shipping_orders as shipping
import scm_winpay as pay
import test_scm_offers as retail
import test_scm_winbatch as batch
from scm_identity import Stop
from test_scm_ledger import iso
from test_scm_partner_stack import Portal


class Cart(Portal,TestCase):
    setUp=batch.CombinedWins.setUp
    tearDown=batch.CombinedWins.tearDown
    call=batch.CombinedWins.call
    view=batch.CombinedWins.view
    batch_tickets=batch.CombinedWins.batch
    order=batch.CombinedWins.order
    assigned=batch.CombinedWins.assigned
    sweep=batch.CombinedWins.sweep
    assertSettled=batch.CombinedWins.assertSettled

    def issue(self):
        # Use the same signed endpoints as in the negotiated retail tests.
        f=retail.Offers()
        f.api=retail.Shop(self.db)
        f.engine,f.db,f.t,f.actor=self.engine,self.db,self.t,'222'
        f.v=f.api.product['variants'][0]
        with patch.object(self.engine,'provider',f.api),patch.object(retail.m.auth,'throttle'):
            return f.order(False)

    def cart(self,n=2,stack=False,pending=False,retail_item=True):
        self.chosen=self.ids[:n]
        negotiated=self.issue()
        if n==1:
            tickets=[self.call(dict(op='winCheckout',lot=self.chosen[0]))]
        else:
            tickets=self.batch_tickets(self.chosen)
        o,rows=self.order(tickets,stack=stack,pending=pending)
        for i,line in enumerate(o['line_items']):
            line.update(id=30+i,product_id=line['variant_id']-1000,title='Phiên · DAKA',
                        product_type='Thanh toán đấu giá',tags='scm-win-v1',fulfillment_status=None)
        o.update(discount_codes=negotiated['discount_codes'],total_discounts=8000,
                 shipping_address=dict(name='Test',phone='0900000000',address1='1 Test St'),
                 refunds=[],fulfillments=[],test=False)
        target=negotiated['line_items'][0]
        target['discount_allocations']=[dict(amount=8000)]
        o['line_items'].insert(0,target)
        o['total_price']+=27000
        if retail_item:
            o['line_items'].append(dict(id=18,product_id=93,variant_id=89,sku='SCM-REG-B',
                       title='Sleeves',quantity=2,price=13000,requires_shipping=True,fulfillment_status=None))
            o['total_price']+=26000
        rows[0]['amount']=o['total_price']
        return o,rows

    def test_pending_to_one_paid_receipt_and_whole_auction_revenue(self):
        self.assigned()
        o,rows=self.cart(n=4,pending=True)
        self.assertEqual(o['total_price'],753000)
        self.sweep()
        with self.db.tx() as tx:
            self.assertEqual(tx.one("SELECT state FROM scma_buy_offer")['state'],'ordered')
            self.assertFalse(offers.release_ok(tx,o))
        for lot in self.chosen:
            self.assertEqual(self.call(dict(op='winReceipt',lot=lot))['orderNumber'],'501')
            self.assertRaises(Stop,self.call,dict(op='winReceipt',lot=lot),'333')
        item=desk.payment_detail(self.engine,dict(id=self.ids[0]))['item']
        self.assertEqual(item['receiptCheck'],'ready')
        self.t+=14
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.receipts['501']=rows
        self.sweep()
        self.assertSettled(self.chosen)
        self.assertEqual(partners.dispatch(self.engine),2)
        with self.db.tx() as tx:
            self.assertTrue(pay.paid_group_ok(tx,'501',o))
            self.assertTrue(offers.release_ok(tx,o))
            short=shipping._project(dict(o,paid_on=None))
            self.assertNotIn('SCMO',str(short))
            self.assertTrue(offers.release_ok(tx,short,summary=True))
            self.assertEqual(tx.rows("SELECT total FROM scma_win_receipt"),[dict(total=753000)])
            self.assertCountEqual(tx.rows("SELECT cid,gross FROM scma_revenue"),[
                dict(cid='44',gross=340000),dict(cid='45',gross=190000)])

    def test_one_win_keep_stack_no_line_cut_on_projection(self):
        o,rows=self.cart(n=1,stack=True,retail_item=False)
        del o['line_items'][0]['discount_allocations']
        del o['line_items'][1]['product_id']
        offers.observe(self.db,[o])
        with self.db.tx() as tx:self.assertFalse(offers.release_ok(tx,o))
        self.sweep()
        self.assertSettled(self.chosen,method='stack')
        self.assertEqual(o['total_price'],197000)
        with self.db.tx() as tx:
            self.assertTrue(pay.paid_group_ok(tx,'501',o))
            self.assertTrue(offers.release_ok(tx,o))
            self.assertEqual(shipping.verify_stack(tx,o,self.t)['state'],'held')

    def test_shipping_verification_rejects_changes_after_settlement(self):
        o,rows=self.cart()
        o['line_items'][0].update(total_discount=8000)
        self.assertEqual(o['total_price'],413000)
        self.sweep()
        self.assertSettled(self.chosen)
        with self.db.tx() as tx:
            self.assertEqual(shipping.verify(tx,o,self.t)['state'],'ready')
            for change in (dict(customer_id='333'),dict(refunds=[1]),dict(discount_codes=[]),
                           dict(paid_on=iso(self.deadline)),
                           dict(total_discounts=0,total_price=421000,discount_codes=[]),
                           dict(line_items=o['line_items'][:-1],total_price=387000),
                           dict(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=393000)):
                edited=dict(o,**change)
                self.assertFalse(pay.paid_group_ok(tx,'501',edited),change)
                self.assertFalse(offers.release_ok(tx,edited))
                with self.assertRaises(Stop):shipping.verify(tx,edited,self.t)
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('222',1)")
            tx.do("INSERT INTO scma_partner_lot(lot,cid) VALUES(?,'222')",self.ids[0])
            self.assertFalse(pay.paid_group_ok(tx,'501',o))
            self.assertFalse(offers.release_ok(tx,o))

    def test_edited_discount_win_batch_shipping_or_bank_never_settles(self):
        o,rows=self.cart()
        target,first,second,other=o['line_items']
        with self.db.tx() as tx:
            def evidence(order=o,proof=rows,**opts):
                q=pay._bind_lines(tx,pay._row(tx,self.ids[0]),'501',order)
                return pay.evidence(q,'501',order,proof,self.t,tx=tx,**opts)
            self.assertEqual(evidence()['state'],'paid')
            self.assertRaises(Stop,evidence,owner_review=True)
            invalid=[dict(o,**bad) for bad in (
                dict(total_price=420000),dict(total_discounts=1),dict(customer_id=333),
                dict(customer={'id':'333'}),dict(test=True),dict(source_name='admin'),
                dict(discount_codes=[dict(code='OTHER')]),dict(discount_codes=[]),
                dict(discount_codes=o['discount_codes']*2),
                dict(discount_codes=[dict(o['discount_codes'][0],amount=7999)]),
                dict(line_items=[target,target,first,second,other],total_price=448000),
                dict(line_items=[target,first,first,second,other],total_price=583000),
                dict(line_items=[target,first,second,dict(other,total_discount=8000)]),
                dict(line_items=[dict(target,quantity=2),first,second,other],total_price=448000),
                dict(shipping_lines=[dict(title='Keep Stack',price=20000)]),
                dict(shipping_lines=[dict(title='Giao hàng',price=0)],total_price=393000),
                dict(shipping_lines=[dict(title='Giao hàng',price=20001)],total_price=413001))]
            for change in (dict(sku='SCM-WIN-FAKE'),dict(sku='RETAIL'),dict(sku={}),dict(sku=None),
                           dict(product_id=123456),dict(variant_id=123456),dict(requires_shipping=False),
                           dict(gift_card=True),dict(quantity=True),dict(quantity=2),dict(price=169999),
                           dict(total_discount=1),dict(discount_allocations=[dict(amount=8000)])):
                invalid.append(dict(o,line_items=[target,dict(first,**change),second,other]))
            for i,order in enumerate(invalid):
                with self.subTest(case=i):
                    self.assertRaises(Stop,evidence,order,[dict(rows[0],amount=order['total_price'])])
            for change in (dict(amount=412999),dict(user_id=123),dict(receipt={}),dict(order_id=502),
                           dict(currency='USD'),dict(gateway='Manual'),dict(created_on=iso(self.deadline))):
                self.assertRaises(Stop,evidence,o,[dict(rows[0],**change)])
            tx.do('DELETE FROM scma_win_batch')
            self.assertRaises(Stop,evidence)

    def test_offer_payment_deadline_also_caps_bank_and_receipt(self):
        o,rows=self.cart(pending=True)
        cutoff=self.t+20
        with self.db.tx() as tx:
            tx.do('UPDATE scma_buy_offer SET expires=?',cutoff)
        self.sweep()
        self.assertEqual(self.view()[self.ids[0]]['checkoutGroupDeadline'],cutoff)
        self.assertEqual(self.call(dict(op='winReceipt',lot=self.ids[0]))['expires'],cutoff)
        self.t=cutoff+1
        rows[0]['created_on']=iso(cutoff)
        o.update(financial_status='paid',paid_on=iso(cutoff-1))
        self.api.receipts['501']=rows
        self.sweep()
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_win_receipt'))
            self.assertFalse(offers.release_ok(tx,o))
            self.assertEqual(tx.one("SELECT state FROM scma_winpay WHERE lot=?",self.ids[0])['state'],'review')

    def test_pending_qr_cannot_pin_a_different_total(self):
        o,rows=self.cart(pending=True)
        row=dict(rows[0],status='pending')
        with self.db.tx() as tx:
            q=pay._bind_lines(tx,pay._row(tx,self.ids[0]),'501',o)
            self.assertEqual(pay.evidence(q,'501',o,[row],self.t,tx=tx)['state'],'pending')
            for bad in ([dict(row,amount=413001)],[dict(row,gateway='Manual')],[dict(row,currency='USD')],[row,row]):
                with self.assertRaises(Stop):pay.evidence(q,'501',o,bad,self.t,tx=tx)

    def test_worker_can_reconcile_an_on_time_order_after_the_lease(self):
        o,rows=self.cart()
        self.t+=pay.LEASE+5
        self.sweep()
        self.assertSettled(self.chosen)
        with self.db.tx() as tx:self.assertTrue(offers.release_ok(tx,o))

    def test_cancelled_order_history_keeps_no_sale_or_role_override(self):
        o,rows=self.cart(pending=True)
        self.sweep()
        self.t+=15
        o.update(cancelled_on=iso(self.t),financial_status='voided')
        self.sweep()
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT state FROM scma_buy_offer')['state'],'cancelled')
            self.assertFalse(tx.one('SELECT 1 FROM scma_win_receipt'))
            self.assertFalse(offers.release_ok(tx,o))
        self.t=self.deadline+150
        self.db.tick()
        for lot in self.chosen:pay.verify_closed(self.engine,lot)

    def test_replayed_offer_on_another_winning_batch_is_stopped(self):
        o,rows=self.cart()
        self.sweep()
        self.assertSettled(self.chosen)
        more=self.ids[2:]
        dup,proof=self.order(self.batch_tickets(more),oid='502',txid='702')
        dup['line_items'].append(deepcopy(o['line_items'][0]))
        dup.update(discount_codes=o['discount_codes'],total_discounts=8000,total_price=dup['total_price']+27000)
        proof[0]['amount']=dup['total_price']
        pay.record(self.db,more[0],'502',dup,proof)
        with self.db.tx() as tx:
            self.assertTrue(offers.release_ok(tx,o))
            self.assertFalse(offers.release_ok(tx,dup))
            self.assertEqual(tx.rows("SELECT oid FROM scma_win_receipt"),[dict(oid='501')])
            self.assertEqual(tx.one("SELECT oid FROM scma_buy_offer")['oid'],'501')
            self.assertEqual(tx.one("SELECT state FROM scma_winpay WHERE lot=?",more[0])['state'],'review')

    def test_duplicate_bank_reference_rolls_back_offer_and_wins(self):
        o,rows=self.cart()
        key=pay.receipt_key(rows[0]['receipt']['reference'])
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_win_receipt(oid,fingerprint,origin,at,total,match_state)
                     VALUES('499',?,'sapo',?,1,'matched')""",key,self.t)
        pay.record(self.db,self.ids[0],'501',o,rows)
        with self.db.tx() as tx:
            self.assertFalse(offers.release_ok(tx,o))
            self.assertEqual(tx.one('SELECT state,oid FROM scma_buy_offer'),dict(state='accepted',oid=None))
            self.assertFalse(tx.one('SELECT 1 FROM scma_winpay WHERE oid=?','501'))
