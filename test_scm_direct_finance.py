"""Direct shipments use seller tracking and SCM confirmation, never a false intake."""
import unittest
from unittest.mock import patch

import scm_direct as direct
import scm_intake as intake
import scm_partner_orders as orders
from scm_identity import Stop
from test_scm_ledger import iso
import test_scm_partner_finance as fixture


class DirectFinance(unittest.TestCase):
    cid='44'
    move=fixture.Finance.move
    handle=fixture.Finance.handle
    rate=fixture.Finance.rate
    pay=fixture.Finance.pay

    def setUp(self):
        fixture.Finance.setUp(self)
        self.order.update(customer_id='1234',shipping_address=dict(name='Buyer A',phone='0900000000',
                          address1='10 Phố Mới',city='Hà Nội'))
        orders.dispatch(self.engine)
        self.rate(applyUnset=True)

    def warehouse(self,op='inspectIntake',who='9',**kw):
        data=dict(dict(op=op,orderId='1401',id=self.cid,confirm=op,checked=True),**kw)
        return intake.handle(self.engine,who,who=='9',data)

    def ship(self):
        self.move('packed')
        label=direct.handle(self.engine,self.cid,dict(id='1401',op='directAddress',confirm='directAddress'))
        direct.handle(self.engine,self.cid,dict(id='1401',op='sendDirect',confirm='sendDirect',
                    carrier='SCM Test',tracking='SHIP-1401',binding=label['binding']))
        return self.warehouse()

    def test_manager_deadlines_cover_both_routes_and_stop_at_handoff(self):
        paid=self.t-10
        self.provider.orders.extend([
            dict(self.order,id=1402,name='#1402',total_price=70000,
                 shipping_lines=[dict(title='Keep Stack tại SCM',price=0)]),
            dict(self.order,id=1403,name='#1403',total_price=90000+493824,
                 line_items=[self.line,dict(self.other,sku='BOX',fulfillment_status=None)])])
        orders.dispatch(self.engine)
        self.t=paid+86399
        before=self.warehouse('intake')
        self.assertEqual(before['overdue'],0)
        self.assertEqual(before['counts'],dict(direct=1,transfer=2))
        self.assertEqual({r['oid']:r['dueAt'] for r in before['rows']},
                         {'1401':paid+86400,'1402':paid+172800,'1403':paid+172800})
        self.t+=1
        due=self.warehouse('intake')
        self.assertEqual(due['overdue'],1)
        self.assertEqual(due['rows'][0]['oid'],'1401')
        self.assertEqual([r['overdue'] for r in due['rows']],[True,False,False])
        self.ship()
        self.assertEqual(self.warehouse('intake')['overdue'],0)
        self.t=paid+172800
        later=self.warehouse('intake')
        self.assertEqual(later['overdue'],2)
        self.assertEqual(later['rows'][-1]['task'],'verify')
        self.assertIsNone(later['rows'][-1]['dueAt'])
        for state in ('packed','sent'):
            self.move(state,'1402')
        orders.dispatch(self.engine)
        final=self.warehouse('intake')
        self.assertEqual(final['counts'],dict(verify=1,transfer=1,receive=1))
        self.assertEqual(final['overdue'],1)
        self.assertEqual(final['rows'][0]['oid'],'1403')

    def test_outbound_tracking_and_verification_separate_from_physical_intake(self):
        self.assertEqual(self.warehouse('intake')['counts'],{'direct':1})
        preview=self.warehouse()
        self.assertEqual(preview['route'],'direct')
        self.assertEqual(preview['stage'],'preparing')
        self.assertFalse(preview['arrived'])
        self.assertRaises(Stop,self.warehouse,'verifyDirect',binding=preview['binding'])
        proof=self.ship()
        self.assertEqual(proof['stage'],'sent')
        self.assertEqual(proof['tracking'],'SHIP-1401')
        self.assertNotEqual(proof['binding'],preview['binding'])
        queue=self.warehouse('intake',view='verify')
        self.assertEqual(queue['counts'],{'verify':1})
        self.assertNotRegex(str(queue)+str(proof),'SECRET|0900000000|Buyer A|Phố Mới')
        task,=queue['rows']
        self.assertEqual(task['route'],'direct')
        self.assertFalse(task['arrived'])
        self.assertEqual(task['carrier'],'SCM Test')
        self.assertEqual(self.handle()['totals']['due'],0)
        self.assertRaises(Stop,self.pay)
        for op in ('receiveStock','recordDispatch'):
            self.assertRaises(Stop,self.warehouse,op,binding=proof['binding'],tracking='SHIP-1401')
        with self.db.tx() as tx:
            self.assertRaises(Stop,intake._insert,tx,self.cid,'1401','9',self.t)
        for args in (dict(checked=False),dict(who='44'),dict(confirm='receiveStock'),
                     dict(binding=preview['binding']),dict(id='45')):
            self.assertRaises(Stop,self.warehouse,'verifyDirect',**dict(dict(binding=proof['binding']),**args))
        self.t+=60
        self.assertTrue(self.warehouse('verifyDirect',binding=proof['binding'])['saved'])
        self.t+=20
        self.assertTrue(self.warehouse('verifyDirect',binding=proof['binding'])['saved'])
        with self.db.tx() as tx:
            self.assertFalse(intake.received(tx,self.cid,'1401'))
            self.assertIsNone(tx.one('SELECT * FROM scma_intake'))
            self.assertIsNone(tx.one('SELECT * FROM scma_outbound'))
            self.assertEqual(tx.one('SELECT verified,verified_by FROM scma_direct'),
                             dict(verified=self.t-20,verified_by='9'))
        self.assertEqual(self.warehouse('intake')['rows'],[])
        done,=self.warehouse('intake',view='received')['rows']
        self.assertEqual(done['verified'],self.t-20)
        record,=self.handle(who='44')['rows']
        self.assertEqual(record['verified'],self.t-20)
        self.assertEqual(record['route'],'direct')
        self.assertEqual(record['state'],'due')
        self.assertIsNone(record['intakeAt'])
        self.assertEqual(record['tracking'],'SHIP-1401')
        self.assertNotRegex(str(record),'PRIVATE|SECRET|0900000000|Buyer A|Phố Mới')
        # No reimbursement on direct parcels. Only the goods generate commission and payout.
        self.assertEqual(self.order['total_price'],90000)
        self.assertEqual(self.order['shipping_lines'][0]['price'],20000)
        self.assertEqual((record['gross'],record['commission'],record['net']),(70000,8750,61250))
        self.assertRaises(Stop,self.pay,amount=81250)
        self.assertTrue(self.pay()['saved'])
        self.assertEqual(self.handle()['totals']['paid'],61250)

    def test_stale_tracking_cancellation_refund_or_changed_lines_block_confirmation(self):
        preview=self.ship()
        for changes in (dict(refunds=[dict(id=1)]),dict(cancelled_on=iso(self.t)),
                        dict(line_items=[self.line,self.other]),dict(total_price=89000),
                        dict(shipping_lines=[dict(title='Keep Stack',price=0)])):
            with self.subTest(changes=changes),patch.dict(self.order,changes):
                self.assertRaises(Stop,self.warehouse,'verifyDirect',binding=preview['binding'])
        with self.db.tx() as tx:tx.do("UPDATE scma_direct SET tracking='CHANGED'")
        self.assertRaises(Stop,self.warehouse,'verifyDirect',binding=preview['binding'])
        self.assertFalse(self.warehouse()['verified'])
        self.assertEqual(self.handle()['totals']['due'],0)

    def test_fresh_refund_check_after_verification_still_blocks_payout(self):
        preview=self.ship()
        self.warehouse('verifyDirect',binding=preview['binding'])
        self.order.update(refunds=[dict(id=1)])
        self.assertRaises(Stop,self.pay)
        self.assertEqual(self.handle()['totals']['due'],0)
        self.assertEqual(self.warehouse('intake')['counts'],{'review':1})

    def test_legacy_central_shipment_remains_central(self):
        with self.db.tx() as tx:
            tx.do('DELETE FROM scma_direct')
            tx.do("UPDATE scma_partner_dispatch SET state='sent'")
        orders.dispatch(self.engine)
        self.assertEqual(self.warehouse('intake')['counts'],{'receive':1})
        preview=self.warehouse()
        self.assertEqual(preview['route'],'scm')
        self.assertRaises(Stop,self.warehouse,'verifyDirect',binding=preview['binding'])
        self.warehouse('receiveStock',binding=preview['binding'])
        self.assertEqual(self.handle()['totals']['due'],61250)
