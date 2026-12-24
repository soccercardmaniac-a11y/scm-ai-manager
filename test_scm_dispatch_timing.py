"""Handoff deadlines and privacy with local SQLite and synthetic Sapo receipts."""
import unittest
from unittest.mock import patch

from scm_identity import Stop
import scm_partner_orders as orders
import test_scm_partner_orders as fixtures
from test_scm_ledger import iso,emit


class DispatchTiming(unittest.TestCase):
    cid='44'
    setUp=fixtures.PartnerInbox.setUp
    move=fixtures.PartnerInbox.move
    row=fixtures.PartnerInbox.row

    def inbox(self):
        return orders.inbox(self.engine,self.cid)

    def test_one_day_from_payment_including_legacy_acceptance(self):
        paid=self.t-10
        self.assertEqual(self.inbox()['now'],self.t)
        self.assertRaisesRegex(Stop,'invalid',self.move,'accepted')
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_dispatch SET state='accepted',changed=?",self.t)
        self.assertEqual(self.inbox()['newCount'],1)
        self.t=paid+86399
        job=self.row()
        self.assertEqual((job['state'],job['route'],job['paidAt'],job['dueAt'],job['overdue']),
                         ('new','direct',paid,paid+86400,False))
        answer=self.move('packed')
        self.assertEqual((answer['state'],answer['dueAt']),('packed',paid+86400))
        self.assertEqual(self.inbox()['newCount'],0)
        self.t+=1
        self.assertTrue(self.row()['overdue'])
        with self.db.tx() as tx:
            owner,=orders.owner_summary(tx,self.t)
            self.assertTrue(owner['overdue'])
            self.assertEqual(owner['dueAt'],paid+86400)
        self.assertRaisesRegex(Stop,'changed',self.move,'sent')

    def test_two_day_handoffs_are_indistinguishable(self):
        paid=self.t-10
        second=dict(self.order,id=1402,name='#1013',total_price=70000,
                    shipping_lines=[dict(title='Keep Stack tại SCM',price=0)])
        self.order['line_items']=[self.line,self.other]
        self.order['total_price']+=493824
        self.provider.orders.append(second)
        self.t=paid+172799
        def same(rows):
            self.assertEqual(len(rows),2)
            for task in rows:
                self.assertEqual(task['route'],'scm')
                self.assertEqual(task['paidAt'],paid)
                self.assertEqual(task['dueAt'],paid+172800)
                self.assertFalse({'delivery','mixed','recipient','customer','fulfillment'} & task.keys())
                self.assertNotRegex(str(task).lower(),'keep stack|kept|accepted|private|secret')
            self.assertEqual(*[{k:v for k,v in r.items() if k not in ('id','number')} for r in rows])
        same(self.inbox()['orders'])
        self.assertFalse(self.row()['overdue'])
        ids=('1401','1402')
        same([self.move('packed',oid) for oid in ids])
        self.t+=1
        self.assertTrue(all(j['overdue'] for j in self.inbox()['orders']))
        for oid in ids:self.assertRaisesRegex(Stop,'invalid',self.move,'kept',oid)
        same([self.move('sent',oid) for oid in ids])
        same([self.move('sent',oid) for oid in ids])
        result=self.inbox()['orders']
        same(result)
        self.assertTrue(all(j['state']=='sent' and not j['overdue'] for j in result))
        with self.db.tx() as tx:
            state={r['oid']:r['state'] for r in tx.rows('SELECT oid,state FROM scma_partner_dispatch')}
            self.assertEqual(state,{'1401':'sent','1402':'kept'})

    def test_verified_qr_fallback_and_ambiguous_payment(self):
        self.order.update(paid_on=None,financial_status='pending')
        self.assertEqual(self.inbox()['newCount'],0)
        self.assertIsNone(self.row()['dueAt'])
        self.order.update(financial_status='paid')
        self.assertFalse(self.row()['actionable'])
        self.assertIsNone(self.row()['paidAt'])
        _,_,o,rows=emit('demo',order='1401',t=self.t-58)
        self.order['gateway']=o['gateway']
        rows[0]['amount']=90000
        real=self.provider.read
        def read(c,path,**kwargs):
            if path.endswith('transactions.json'):return dict(transactions=rows)
            return real(c,path,**kwargs)
        with patch.object(self.provider,'read',side_effect=read):
            self.assertEqual(self.row()['paidAt'],self.t-56)
            self.assertEqual(self.row()['dueAt'],self.t-56+86400)
            self.assertEqual(self.inbox()['newCount'],1)
            rows.append(dict(rows[0],id=702))
            self.assertFalse(self.row()['actionable'])
            self.assertIsNone(self.row()['dueAt'])
            self.assertRaises(Stop,self.move,'packed')

    def test_changed_payment_or_amount_pauses_work_instead_of_restarting_clock(self):
        paid=self.t-10
        self.assertTrue(self.row()['actionable'])
        for change in (dict(paid_on=iso(self.t)),dict(total_price=91000),dict(paid_on=None),
                       dict(refunds=[{'id':1}]),dict(cancelled_on=iso(self.t))):
            with patch.dict(self.order,**change):
                self.assertRaisesRegex(Stop,'changed',self.move,'packed')
                task=self.row()
                self.assertFalse(task['actionable'])
                self.assertIsNone(task['dueAt'])
                self.assertEqual(task['route'],'review')
                self.assertEqual(self.inbox()['newCount'],0)
            self.assertEqual(self.row()['dueAt'],paid+86400)
