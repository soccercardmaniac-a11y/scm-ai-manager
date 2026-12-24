"""Direct shipment routing using synthetic Sapo orders and a local ledger only."""
import unittest
from unittest.mock import patch

import scm_direct as direct
import scm_intake
import scm_partner_orders as orders
import test_scm_partner_orders as fixtures
from scm_identity import Stop


class Direct(unittest.TestCase):
    cid='44'
    row=fixtures.PartnerInbox.row
    move=fixtures.PartnerInbox.move
    add_seller=fixtures.PartnerInbox.add_seller

    def setUp(self):
        fixtures.PartnerInbox.setUp(self)
        self.order.update(total_price=90000,total_discounts=0,refunds=[])
        self.order['shipping_lines'][0]['price']=20000
        self.line['requires_shipping']=True

    def pack(self):
        self.assertEqual(self.row()['route'],'direct')
        self.move('accepted')
        self.move('packed')

    def label(self,cid='44',**changes):
        fields=dict(op='directAddress',id='1401',confirm='directAddress')
        return direct.handle(self.engine,cid,dict(fields,**changes))

    def send(self,binding,**changes):
        fields=dict(op='sendDirect',id='1401',confirm='sendDirect',carrier='Viettel Post',
                    tracking='VN-0003',binding=binding)
        return direct.handle(self.engine,self.cid,dict(fields,**changes))

    def test_routing_is_automatic_but_label_private_and_shipment_explicit(self):
        orders.dispatch(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(orders.owner_summary(tx)[0]['route'],'direct')
        self.assertRaises(Stop,self.label)
        self.move('accepted')
        self.assertRaises(Stop,self.label)
        self.move('packed')
        self.assertRaises(Stop,self.move,'sent')
        self.provider.calls.clear()
        for kw in (dict(cid='45'),dict(confirm=None),dict(id='4123'),dict(route='direct')):
            self.assertRaises(Stop,self.label,**kw)
        self.assertFalse(self.provider.calls)
        result=self.label()
        binding=result.pop('binding')
        self.assertEqual(result,dict(name='Buyer A',phone='0900000000',address='2 Phố Mới, Hà Nội'))
        self.assertRegex(binding,'^[0-9a-f]{64}$')
        self.assertEqual(self.provider.calls,[('orders/1401.json',{})])
        self.assertEqual(self.send(binding),dict(saved=True,id='1401',state='sent'))
        self.assertEqual(self.send(binding),dict(saved=True,id='1401',state='sent'))
        self.assertRaisesRegex(Stop,'duplicate',self.send,binding,tracking='XYZ')
        self.assertRaises(Stop,self.label)
        row=self.row()
        self.assertFalse(row['actionable'] or row['verified'] or row['received'])
        self.assertEqual((row['state'],row['route'],row['carrier'],row['tracking']),
                         ('sent','direct','Viettel Post','VN-0003'))
        with self.db.tx() as tx:
            owner=orders.owner_summary(tx)
            data=tx.rows("SELECT * FROM scma_direct")
            self.assertEqual(len(data),1)
            self.assertEqual(data[0]['access_count'],1)
            self.assertEqual(owner[0]['tracking'],row['tracking'])
            self.assertEqual(scm_intake.delivery_status(tx,'1401'),'sent')
            self.assertFalse(tx.rows('SELECT * FROM scma_outbound'))
            self.assertFalse(tx.rows('SELECT * FROM scma_intake'))
            self.assertNotRegex(str([row,owner,data]),'Buyer A|0900000000|Phố Mới|SECRET|PRIVATE|'+binding)

    def test_non_physical_and_inconsistent_lines_are_paused_before_packing(self):
        self.line['requires_shipping']=False
        row=self.row()
        self.assertEqual(row['route'],'review')
        self.assertFalse(row['actionable'])
        self.assertRaises(Stop,self.move,'accepted')
        self.line.update(requires_shipping=True,fulfilled_quantity=1)
        self.assertFalse(self.row()['actionable'])

    def test_normalize_sapo_phone_and_check_customer_on_submission(self):
        self.pack()
        for prefix in ('+84','84'):
            self.order['shipping_address']['phone']=prefix+' 900 000 000'
            result=self.label()
            self.assertEqual(result['phone'],'0900000000')
        self.order['customer']['id']=1234
        self.assertRaisesRegex(Stop,'changed',self.send,result['binding'])

    def test_mixed_order_two_warehouses_never_discloses_address(self):
        self.add_seller()
        self.order['line_items'].remove(self.other)
        self.order['total_price']+=50000
        orders.dispatch(self.engine)
        for cid in ('44','45'):
            row=orders.inbox(self.engine,cid)['orders'][0]
            self.assertEqual((row['route'],row['mixed']),('scm',True))
            self.move('accepted',cid=cid)
            self.move('packed',cid=cid)
            self.assertRaises(Stop,self.label,cid)
            self.move('sent',cid=cid)
        with self.db.tx() as tx:
            self.assertFalse(tx.rows("SELECT * FROM scma_direct"))
            self.assertEqual(scm_intake.delivery_status(tx,'1401'),'preparing')

    def test_stack_stays_central_even_when_only_one_seller(self):
        self.order.update(shipping_lines=[dict(title='Keep Stack tại SCM',price=0)],total_price=70000)
        self.assertEqual(self.row()['route'],'scm')
        self.move('accepted')
        self.move('packed')
        self.assertRaises(Stop,self.label)
        self.move('kept')
        self.assertEqual(self.row()['state'],'kept')

    def test_preexisting_transfer_keeps_its_scm_route(self):
        with self.db.tx() as tx:
            row,signature,_=orders._project(self.order,orders._owned(tx,self.cid),self.t)
            tx.do("""INSERT INTO scma_partner_dispatch VALUES(?,?,?,'packed',1,?,?,?,0,'ship')""",
                  self.cid,row['id'],signature,self.t,self.t,row['number'])
        self.assertEqual(self.row()['route'],'scm')
        self.assertRaises(Stop,self.label)
        self.move('sent')
        self.assertEqual(self.row()['route'],'scm')

    def test_recheck_changed_fulfilment_payment_contents_and_owner_on_each_read(self):
        self.pack()
        binding=self.label()['binding']
        for changes in (dict(fulfillment_status='partial'),dict(fulfillment_status='fulfilled'),
                        dict(fulfillments=[dict(id=88)]),dict(refunds=[dict(id=32)]),dict(test=True),
                        dict(total_price=90001),dict(closed_on='closed'),dict(cancelled_on='yes'),
                        dict(shipping_lines=[dict(title='Keep Stack',price=20000)]),
                        dict(line_items=[self.line,self.other]),dict(financial_status='pending'),
                        dict(line_items=[dict(self.line,fulfillable_quantity=1)]),
                        dict(line_items=[dict(self.line,requires_shipping=False)]),
                        dict(line_items=[dict(self.line,product_id=4321)]),
                        dict(line_items=[dict(self.line,sku='SCM-SP-3')])):
            self.provider.orders=[dict(self.order,**changes)]
            self.assertRaises(Stop,self.label)
            self.assertRaises(Stop,self.send,binding)
        self.provider.orders=[self.order]
        read=self.provider.read
        def revoke(*args):
            with self.db.tx() as tx:tx.do('UPDATE scma_partner SET active=0')
            return read(*args)
        with patch.object(self.provider,'read',side_effect=revoke):
            self.assertRaisesRegex(Stop,'forbidden',self.label)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT shipped FROM scma_direct')['shipped'])

    def test_no_guessing_stale_address_invalid_tracking_or_method_change(self):
        self.pack()
        self.assertRaises(Stop,self.send,'0'*64)
        binding=self.label()['binding']
        for change in (dict(address1='8 Phố Mới'),dict(phone='0912345678'),dict(name='Buyer B')):
            self.provider.orders=[dict(self.order,shipping_address=dict(self.order['shipping_address'],**change))]
            self.assertRaisesRegex(Stop,'changed',self.send,binding)
        self.provider.orders=[dict(self.order,shipping_lines=[dict(title='Giao ngay',price=20000)])]
        self.assertRaisesRegex(Stop,'changed',self.send,binding)
        self.provider.orders=[self.order]
        for kw in (dict(tracking='invalid\nref'),dict(carrier=''),dict(carrier='<b>'),dict(tracking='-X')):
            self.assertRaisesRegex(Stop,'ship_tracking',self.send,binding,**kw)
        for address in (None,{},dict(name='Buyer A',phone='0900000000')):
            self.provider.orders=[dict(self.order,shipping_address=address,
                                       billing_address=self.order['shipping_address'])]
            self.assertRaises(Stop,self.label)
        self.provider.orders=[]
        self.assertRaisesRegex(Stop,'orders_unavailable',self.label)
