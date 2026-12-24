"""Real ledger and dispatch transitions. Sapo is an in-memory test feed."""
import json
import unittest
from unittest.mock import patch

import scm_intake
import scm_partner_orders as orders
import scm_partner_stack as stack
import scm_winpay as pay
from scm_identity import Stop
import test_scm_partner_orders as inbox
import test_scm_winpay as wins


class Portal:
    def send(self,who,op,token=None,**kwargs):
        data=dict(op=op,confirm=op,**kwargs)
        if token is not None:data['id']=token
        return stack.handle(self.engine,who,who=='111',data)

    def mine(self,cid='222'):
        return self.send(cid,'myStack')['rows']

    def warehouse(self,who='44',key=None,**kwargs):
        return self.send(who,'stack',key,**kwargs)['rows']

    def receive(self,seller='44',oid='1401'):
        with self.db.tx() as tx:scm_intake._insert(tx,seller,oid,'111',self.t)

    def public(self,cid='44'):
        with self.db.tx() as tx:return stack.rating(tx,cid)


class Warehouse(Portal,unittest.TestCase):
    cid="44"
    setUpBase=inbox.PartnerInbox.setUp
    move=inbox.PartnerInbox.move
    add_seller=inbox.PartnerInbox.add_seller

    def setUp(self):
        self.setUpBase()
        self.order['customer']['id']=222
        self.order.update(shipping_lines=[dict(title='Keep Stack tại cửa hàng',price=0)],total_price=70000)

    def complete(self,cid='44'):
        orders.dispatch(self.engine)
        for state in ('packed','sent'):self.move(state,cid=cid)

    def test_two_sellers_one_order_no_leakage(self):
        self.add_seller()
        self.complete()
        self.complete('45')
        self.assertEqual(len(self.mine()),2)
        self.assertEqual(self.mine('333'),[])
        self.assertEqual(self.warehouse('111','44',customer='333'),[])
        self.assertEqual(len(self.warehouse('111','scm',customer='222')),2)
        self.assertRaises(Stop,self.warehouse,'45','44')
        self.assertRaises(Stop,self.warehouse,'222')
        self.assertRaises(Stop,self.warehouse,'111')
        self.assertRaises(Stop,self.warehouse,'44','44')
        self.assertEqual(self.warehouse('111','44')[0]['lines'],[dict(name='Toploader',variant='Trắng',quantity=2)])
        self.assertEqual(self.warehouse('111','45')[0]['lines'][0]['name'],'Thẻ số 5')
        self.assertNotRegex(json.dumps(self.mine()),'SECRET|PRIVATE|customer|Toploader.*price|Buyer A|0900000000|Supplies')
        self.assertEqual({r['warehouse'] for r in self.mine()},{'SCM Hobby Store'})
        self.assertEqual({r['warehouseKey'] for r in self.mine()},{'scm'})
        for row in self.mine():
            self.assertFalse(row['canRate'])
            self.assertFalse(row['ready'])
            self.assertRaises(Stop,self.send,'222','rateSeller',row['id'],stars=5)
        self.receive()
        self.assertEqual({r['lines'][0]['name'] for r in self.mine() if r['ready']},{'Toploader'})

    def test_request_cancel_release_revoked_and_stale(self):
        self.complete()
        original=self.mine()[0]['id']
        self.assertRaises(Stop,self.send,'44','releaseStack',original)
        self.assertRaises(Stop,self.send,'333','requestPickup',original)
        self.assertRaisesRegex(Stop,'ship_waiting',self.send,'222','requestPickup',original)
        self.receive()
        self.send('222','requestPickup',original)
        first=self.warehouse('111','scm')[0]['id']
        self.send('222','cancelPickup',first)
        self.send('222','requestPickup',self.mine()[0]['id'])
        current=self.mine()[0]['id']
        self.assertRaises(Stop,self.send,'44','releaseStack',first)
        self.assertRaises(Stop,self.send,'45','releaseStack',current)
        self.assertRaises(Stop,self.send,'222','releaseStack',current)
        with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0 WHERE cid='44'")
        self.assertRaises(Stop,self.send,'44','releaseStack',current)
        self.assertEqual(self.warehouse('111','44')[0]['state'],'requested')
        self.send('111','releaseStack',current)
        self.assertEqual(self.mine()[0]['state'],'collected')
        self.assertRaises(Stop,self.send,'111','releaseStack',current)

    def test_scm_release_intake_must_still_match_after_read(self):
        self.complete()
        self.receive()
        self.send('222','requestPickup',self.mine()[0]['id'])
        token=self.mine()[0]['id']
        self.assertRaisesRegex(Stop,'forbidden',self.send,'44','releaseStack',token)
        original=self.provider.read
        def read(*args,**kwargs):
            with self.db.tx() as tx:tx.do("UPDATE scma_intake SET fingerprint='mismatch'")
            return original(*args,**kwargs)
        with patch.object(self.provider,'read',side_effect=read):
            self.assertRaisesRegex(Stop,'ship_waiting',self.send,'111','releaseStack',token)
        self.assertEqual(self.mine()[0]['state'],'requested')
        self.send('222','cancelPickup',token)
        self.assertFalse(self.mine()[0]['ready'])

    def test_ambiguous_guest_and_self_ratings(self):
        self.assertIsNone(stack.buyer(dict(customer_id=222,customer=dict(id=333))))
        self.assertIsNone(stack.buyer(dict(customer_id=True)))
        self.order['customer']['id']=44
        self.complete()
        row=self.mine('44')[0]
        self.assertFalse(row['canRate'])
        self.assertRaises(Stop,self.send,'44','rateSeller',row['id'],stars=5)

    def test_transfer_to_scm_is_not_a_shipment_to_the_buyer(self):
        self.order['shipping_lines']=[dict(title='Giao hàng',price=0)]
        # A line from SCM makes this an actual transfer rather than a direct parcel.
        self.order['line_items'].append(dict(self.other,sku='BOX',fulfillment_status=None))
        self.order['total_price']+=self.other['price']*self.other['quantity']
        self.complete()
        self.assertEqual(self.mine(),[])
        self.assertEqual(self.warehouse('111','scm'),[])
        self.assertEqual(self.public()['count'],0)

    def test_customer_changed_after_dispatch_never_reassign(self):
        self.complete()
        self.order['customer']['id']=333
        self.receive()
        self.assertRaises(Stop,self.send,'222','requestPickup',self.mine()[0]['id'])
        orders.dispatch(self.engine)
        self.assertEqual(self.mine(),[])
        self.assertEqual(self.mine('333'),[])
        self.assertEqual(self.public()['count'],0)

    def test_explicit_store_retail_sync_mixed(self):
        self.line.update(title='Partner stock',requires_shipping=True)
        self.order['line_items'].append(dict(self.other,sku='BOX',title='Box',variant_title='Default Title',
                                              requires_shipping=True,fulfillment_status=None))
        self.order['total_price']+=self.other['price']*self.other['quantity']
        self.complete()
        self.assertRaises(Stop,self.send,'44','syncStack','1401')
        self.assertRaises(Stop,self.send,'111','syncStack','#1012')
        self.send('111','syncStack','1401')
        self.send('111','syncStack','1401')
        self.assertEqual(len(self.mine()),2)
        row=next(r for r in self.warehouse('111','scm') if r['warehouse']=='SCM Hobby Store')
        self.assertEqual(row['lines'],[dict(name='Box',variant='',quantity=4)])
        self.assertRaises(Stop,self.send,'222','rateSeller',row['id'],stars=5)
        self.send('222','requestPickup',row['id'])
        self.send('111','releaseStack',self.warehouse('111','scm')[0]['id'])
        self.assertEqual({r['state'] for r in self.warehouse('111','scm')},{'kept','collected'})
        self.assertEqual(self.warehouse('111','44')[0]['state'],'kept')

    def test_fresh_order_checks_on_release(self):
        self.complete()
        self.receive()
        self.send('222','requestPickup',self.mine()[0]['id'])
        token=self.warehouse('111','scm')[0]['id']
        self.line['quantity']+=1
        self.assertRaises(Stop,self.send,'111','releaseStack',token)
        self.assertEqual(self.mine(),[])


class Winners(Portal,unittest.TestCase):
    call=wins.Payment.call
    start=wins.Payment.start
    won=wins.Payment.won

    def setUp(self):
        wins.Payment.setUp(self)
        self.order,_=wins.Payment.rows(self,stack=True)
        self.order.update(fulfillment_status=None)
        pay.sweep(self.engine)
        self.assertEqual(self.won()['status'],'paid')

    def test_store_win_mirrors_desk(self):
        self.assertFalse(self.mine()[0]['canRate'])
        self.send('222','requestPickup',self.mine()[0]['id'])
        self.send('111','releaseStack',self.warehouse('111','scm')[0]['id'])
        self.assertEqual(self.won()['collectedAt'],self.t)
        self.assertEqual(self.mine()[0]['state'],'collected')

    def test_partner_win_mirrors_desk(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("INSERT INTO scma_partner_lot(lot,cid) VALUES(?,'44')",self.lot)
        self.assertEqual(self.warehouse('111','scm'),[])
        self.engine.provider=inbox.OrderFeed([self.order])
        orders.dispatch(self.engine)
        for state in ('packed','sent'):
            orders.change(self.engine,'44',dict(id='501',state=state))
        self.assertFalse(self.mine()[0]['ready'])
        self.receive(oid='501')
        self.send('222','requestPickup',self.mine()[0]['id'])
        self.send('111','releaseStack',self.warehouse('111','scm')[0]['id'])
        self.assertEqual(self.won()['collectedAt'],self.t)
        self.assertEqual(self.mine()[0]['state'],'collected')
        self.assertRaises(Stop,self.send,'222','rateSeller',self.mine()[0]['id'],stars=5)
        self.assertEqual(self.public(),dict(score=None,count=0))

    def test_desk_collection_updates_pending_request(self):
        self.send('222','requestPickup',self.mine()[0]['id'])
        token=self.mine()[0]['id']
        wins.seller.Desk.write(self,'collected',id=self.lot,customer='222',orderId='501')
        self.assertEqual(self.mine()[0]['state'],'collected')
        self.assertRaises(Stop,self.send,'111','releaseStack',token)
