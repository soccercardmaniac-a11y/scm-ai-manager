"""One buyer's auction wins in one Sapo order. Real ledger, isolated fake Sapo."""
from copy import deepcopy
import re
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import uuid

from scm_identity import Stop
import scm_ledger
import scm_winpay as pay
import test_scm_desk as seller
from test_scm_ledger import emit, iso
from test_scm_partner_stack import Portal
import test_scm_winpay as single


class Sapo(single.Fake):
    """Give each box a distinct product, variant and image. No order writes."""
    def __init__(self):
        super().__init__()
        self.products = {}
        self.images = {}
        self.receipts = {}

    def post(self, url, json):
        if url.endswith('/admin/products.json'):
            self.calls += 1
            pid = 100 + self.calls
            p = deepcopy(json['product'])
            assert not p['published_on'] and p['variants'][0]['inventory_quantity'] == 0
            p.update(id=pid)
            p['variants'][0]['id'] = 1000 + pid
            self.products[pid] = p
            self.images[pid] = []
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {'product': deepcopy(p)})
        match = re.search(r'/admin/products/(\d+)/images\.json$', url)
        assert match, url
        pid = int(match.group(1))
        assert not self.images[pid]
        photo = json['image']
        image = dict(id=pid + 2000, product_id=pid, position=1,
                     src=photo.get('src') or 'https://cdn.example/' + photo['filename'])
        self.images[pid].append(image)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {'image': deepcopy(image)})

    def put(self, url, json):
        match = re.search(r'/admin/products/(\d+)\.json$', url)
        assert match, url
        product = self.products[int(match.group(1))]
        change = deepcopy(json['product'])
        assert product['id'] == change['id']
        if 'variants' in change:
            variant, = change.pop('variants')
            assert product['variants'][0]['id'] == variant['id']
            product['variants'][0].update(variant)
        product.update(change)
        return SimpleNamespace(raise_for_status=lambda: None)

    def read(self, c, path, **params):
        p = re.fullmatch(r'products/(\d+)(/images)?\.json', path)
        if p:
            pid = int(p.group(1))
            if p.group(2):
                return dict(images=deepcopy(self.images[pid]))
            return dict(product=deepcopy(self.products[pid]))
        o = re.fullmatch(r'orders/(\d+)(/transactions)?\.json', path)
        if o:
            oid = o.group(1)
            if o.group(2):
                return dict(transactions=deepcopy(self.receipts[oid]))
            return dict(order=deepcopy(next(row for row in self.orders if row['id'] == oid)))
        return super().read(c, path, **params)


class CombinedWins(Portal, TestCase):
    def setUp(self):
        seller.Desk.setUp(self)
        self.db.live = self.db.bid_mode = True
        self.api = self.engine.provider = Sapo()
        self.ids = []
        self.prices = {}
        boxes = [('Juventus',170000), ('Croatia',170000), ('AC Milan',190000), ('Hà Lan',170000)]
        for i,(name,price) in enumerate(boxes):
            args = dict(self.fields, title='1 Box DAKA '+name, opening=price, stop=seller.T+600+120*i)
            lot = seller.Desk.write(self,'save',**args)
            seller.Desk.write(self,'publishSale',id=lot,rev=1)
            self.ids.append(lot)
            self.prices[lot] = price
        self.t += 11
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_phone VALUES('222','0900000222',?)",self.t)
        for lot in self.ids:
            self.call(dict(op='offer',terms='responsibility-v1',price=300000,version=0,
                           key=str(uuid.uuid4()),lot=lot))
        self.t = seller.T+960
        self.db.tick()
        self.deadline = seller.T+600+43200
        for _ in self.ids:
            pay.sync_catalog(self.engine)
        self.assertEqual(self.api.calls,4)
        self.assertEqual({lot:item['price'] for lot,item in self.view().items()},self.prices)

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def call(self, data, cid='222'):
        return scm_ledger.Engine.handle(self.engine,cid,data)

    def view(self):
        return {item['id']:item for item in self.db.snapshot('222')['lots']}

    def batch(self, ids=None):
        keys = self.ids if ids is None else ids
        result = self.call(dict(op='winBatch',lots=keys))
        self.assertIs(result['verified'],True)
        tickets = result['tickets']
        self.assertCountEqual((item['lot'] for item in tickets),keys)
        self.assertEqual(result['expires'],min(item['expires'] for item in tickets))
        self.assertGreater(result['expires'],self.t)
        self.assertEqual(len({item['variant'] for item in tickets}),len(keys))
        self.assertEqual(len({item['sku'] for item in tickets}),len(keys))
        for ticket in tickets:
            self.assertEqual(ticket['amount'],self.prices[ticket['lot']])
            self.assertLessEqual(ticket['expires'],self.view()[ticket['lot']]['deadline'])
        self.assertEqual(self.api.calls,4)
        return tickets

    def order(self, tickets, *, stack=False, pending=False, oid='501', txid='701'):
        _,_,o,rows=emit('auction','222',order=oid,tx=txid,t=self.t)
        lines=[dict(variant_id=int(ticket['variant']),sku=ticket['sku'],price=ticket['amount'],
                    quantity=1,requires_shipping=True) for ticket in reversed(tickets)]
        subtotal=sum(row['price'] for row in lines)
        fee=0 if stack or subtotal>=500000 else 20000
        method='Keep Stack tại cửa hàng' if stack else 'Giao hàng'
        o.update(shipping_lines=[dict(title=method,price=fee)],line_items=lines,fulfillment_status=None,
                 total_price=subtotal+fee,token='order-receipt-'+oid,name='#'+oid)
        rows[0]['amount']=o['total_price']
        if pending:
            o.update(financial_status='pending',paid_on=None)
        self.api.orders.append(o)
        self.api.receipts[oid]=[] if pending else rows
        self.t+=3
        return o,rows

    def sweep(self):
        pay.sweep(self.engine)
        self.assertEqual(self.info['winner_cart'],'active')

    def assertSettled(self, ids, oid='501', method='ship'):
        view=self.view()
        for key in ids:
            row=view[key]
            self.assertEqual((row['status'],row['checkoutStatus'],row['fulfillment'],row['orderId']),
                             ('paid','paid',method,oid))
            self.assertEqual(row['price'],self.prices[key])

    def test_four_boxes_one_qr_free_delivery_and_private_reopen(self):
        tickets=self.batch()
        self.assertCountEqual([t['sku'] for t in self.batch()],[t['sku'] for t in tickets])
        o,rows=self.order(tickets,pending=True)
        self.assertEqual(o['total_price'],700000)
        self.sweep()
        view=self.view()
        self.assertEqual(len({v['checkoutGroup'] for v in view.values()}),1)
        for lot,item in view.items():
            self.assertEqual(item['checkoutStatus'],'pending')
            self.assertIn(item['checkoutGroup'],self.ids)
            self.assertEqual(item['checkoutGroupSize'],4)
            self.assertEqual(item['checkoutGroupDeadline'],self.deadline)
            self.assertEqual(item['deadline'],self.deadline+120*self.ids.index(lot))
            request=dict(op='winReceipt',lot=lot)
            self.assertRaises(Stop,self.call,request,'333')
            receipt=self.call(request)
            self.assertEqual(receipt['expires'],self.deadline)
            self.assertEqual(receipt['receiptPage'],'https://scmhobbystore.com/checkout/thankyou/order-receipt-501')
            self.assertRaises(Stop,self.call,dict(op='winCheckout',lot=lot))
        for public in [self.db.snapshot(),self.db.snapshot('333')]:
            for key in ['checkoutGroup','checkoutStatus','checkoutVariant','order-receipt-501']:
                self.assertNotIn(key,str(public))
        self.assertRaises(Stop,self.batch)
        self.assertEqual(len(self.api.orders),1)
        self.t+=13
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.receipts['501']=rows
        self.sweep()
        self.assertSettled(self.ids)
        self.assertRaises(Stop,self.call,dict(op='winReceipt',lot=self.ids[1]))
        self.assertRaises(Stop,self.batch)
        self.t+=180
        self.sweep()
        self.assertSettled(self.ids)
        self.assertEqual(self.api.calls,4)

    def test_two_boxes_pay_only_one_delivery_charge(self):
        selected=self.ids[:2]
        o,_=self.order(self.batch(selected))
        self.assertEqual(o['total_price'],360000)
        self.sweep()
        self.assertSettled(selected)
        self.assertEqual([self.view()[key]['status'] for key in self.ids[2:]],['won','won'])

    def test_stack_is_free_and_owner_can_hand_over_each_item(self):
        self.order(self.batch(),stack=True)
        self.sweep()
        self.assertSettled(self.ids,method='stack')
        self.assertCountEqual([line['name'] for row in self.mine() for line in row['lines']],
                              [item['title'] for item in self.view().values()])
        for lot in self.ids:
            seller.Desk.write(self,'collected',id=lot,customer='222',orderId='501')
            self.assertEqual(self.view()[lot]['collectedAt'],self.t)
            self.assertRaises(Stop,seller.Desk.write,self,'collected',id=lot,customer='222',orderId='501')
        self.assertEqual({row['state'] for row in self.mine()},{'collected'})

    def test_winner_requests_pickup_and_scm_releases_one_sibling_only(self):
        self.order(self.batch(),stack=True)
        self.sweep()
        self.assertSettled(self.ids,method='stack')
        view=self.view()
        lot=next(k for k in self.ids if k!=view[k]['checkoutGroup'])
        title=view[lot]['title']
        mine=self.mine()
        self.assertEqual(len({row['id'] for row in mine}),4)
        self.assertEqual({row['number'] for row in mine},{'#501'})
        self.assertEqual(self.mine('333'),[])
        token=next(row['id'] for row in mine if row['lines'][0]['name']==title)
        self.assertRaises(Stop,self.send,'333','requestPickup',token)
        self.send('222','requestPickup',token)
        queue=self.warehouse(seller.OWNER,'scm')
        requested,=[row for row in queue if row['state']=='requested']
        self.assertEqual(requested['lines'][0]['name'],title)
        self.assertRaises(Stop,self.send,'222','releaseStack',requested['id'])
        self.send(seller.OWNER,'releaseStack',requested['id'])
        self.assertRaises(Stop,self.send,seller.OWNER,'releaseStack',requested['id'])
        self.assertEqual({k:v['collectedAt'] for k,v in self.view().items()},
                         {k:self.t if k==lot else None for k in self.ids})
        self.assertCountEqual([row['state'] for row in self.mine()],['collected','kept','kept','kept'])

    def test_pending_single_excluded_other_three_pay_together(self):
        single_id=self.ids[-1]
        one=self.call(dict(op='winCheckout',lot=single_id))
        self.order([one],pending=True)
        self.sweep()
        self.assertRaises(Stop,self.batch)
        remaining=self.ids[:-1]
        o,_=self.order(self.batch(remaining),oid='502',txid='702')
        self.assertEqual(o['total_price'],530000)
        self.sweep()
        self.assertSettled(remaining,'502')
        self.assertEqual(self.view()[single_id]['checkoutStatus'],'pending')
        self.assertEqual(self.call(dict(op='winReceipt',lot=single_id))['orderNumber'],'501')

    def test_cancelled_unpaid_group_reuses_products(self):
        tickets=self.batch()
        o,_=self.order(tickets,pending=True)
        self.sweep()
        o.update(financial_status='voided',cancelled_on=iso(self.t))
        self.t+=15
        self.sweep()
        self.t+=15
        self.sweep()
        retry=self.batch()
        self.assertCountEqual([item['sku'] for item in tickets],[item['sku'] for item in retry])
        self.order(retry,oid='502',txid='702')
        self.sweep()
        self.assertSettled(self.ids,'502')
        self.assertEqual(self.api.calls,4)

    def test_earliest_deadline_blocks_late_credit_for_entire_order(self):
        o,rows=self.order(self.batch())
        self.t=self.deadline+5
        rows[0]['created_on']=o['paid_on']=iso(self.deadline)
        self.db.tick()
        self.sweep()
        self.assertFalse(any(item['paid'] for item in self.view().values()))

    def test_later_member_cannot_reopen_expired_group_qr(self):
        self.order(self.batch(),pending=True)
        self.sweep()
        self.t=self.deadline
        self.db.tick()
        self.assertGreater(self.view()[self.ids[-1]]['deadline'],self.t)
        self.assertRaises(Stop,self.call,dict(op='winReceipt',lot=self.ids[-1]))
        self.assertRaises(Stop,self.call,dict(op='winCheckout',lot=self.ids[-1]))

    def test_changed_order_cannot_drop_one_box_from_pending_qr(self):
        o,rows=self.order(self.batch(),pending=True)
        self.sweep()
        o['total_price']-=o['line_items'].pop()['price']
        rows[0]['amount']=o['total_price']
        self.assertRaises(Stop,self.call,dict(op='winReceipt',lot=self.ids[-1]))
        self.t+=150
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.receipts['501']=rows
        self.sweep()
        self.assertFalse(any(item['paid'] for item in self.view().values()))

    def test_predeadline_payment_can_be_reconciled_after_close(self):
        self.order(self.batch())
        self.t=self.deadline+500
        self.db.tick()
        self.sweep()
        self.assertSettled(self.ids)

    def test_only_exact_selection_can_be_bound_to_an_order(self):
        tickets=self.batch()
        self.order(tickets[1:])
        self.sweep()
        self.assertFalse(any(item['paid'] for item in self.view().values()))

    def test_new_order_cannot_use_stale_batch_tickets(self):
        tickets=self.batch()
        self.t=min(t['expires'] for t in tickets)
        self.order(tickets)
        self.sweep()
        self.assertFalse(any(item['paid'] for item in self.view().values()))

    def test_invalid_foreign_or_expired_selection_cannot_lease_products(self):
        self.assertRaises(Stop,self.call,dict(op='winBatch',lots=self.ids),'333')
        for bad in [[],self.ids[:1],self.ids+[self.ids[0]],self.ids+['SCM-AAAAAAAAAAAA'],self.ids[0]]:
            self.assertRaises(Stop,self.call,dict(op='winBatch',lots=bad))
        for extra in [dict(amount=1),dict(customer='222'),dict(orderId='501')]:
            self.assertRaises(Stop,self.call,dict(op='winBatch',lots=self.ids,**extra))
        self.t=self.deadline
        self.assertRaises(Stop,self.batch)
        self.assertTrue(all(p['published_on'] is None for p in self.api.products.values()))

    def assigned(self):
        # Partner 44 owns two lines, 45 one, and SCM the remaining line.
        with self.db.tx() as tx:
            for cid in ('44','45'):
                tx.do("INSERT INTO scma_partner(cid,name,active) VALUES(?,?,1)",cid,'Private '+cid)
            tx.do("INSERT INTO scma_partner_single(cid) VALUES('45')")
            for lot,cid in zip(self.ids[1:],('44','45','44')):
                tx.do("INSERT INTO scma_partner_lot(lot,cid) VALUES(?,?)",lot,cid)

    def test_mixed_auction_receipt_is_shared_only_by_buyer_one_sapo_order_one_bank_payment(self):
        import scm_partner_orders as orders
        self.assigned()
        o,rows=self.order(self.batch(),pending=True)
        self.sweep()
        for lot in self.ids:
            receipt=self.call(dict(op='winReceipt',lot=lot))
            self.assertEqual(receipt['orderNumber'],'501')
            for other in ('44','45','333'):
                self.assertRaises(Stop,self.call,dict(op='winReceipt',lot=lot),other)
        self.assertNotIn('Private ',str(self.view()))
        with self.db.tx() as tx:self.assertFalse(pay.paid_group_ok(tx,'501',o))
        self.t+=13
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.receipts['501']=rows
        self.sweep()
        self.assertSettled(self.ids)
        self.assertEqual(len(self.api.orders),1)
        self.assertEqual(len(self.api.receipts['501']),1)
        self.assertEqual(orders.dispatch(self.engine),2)
        for cid,positions in [('44',[1,3]),('45',[2])]:
            task,=orders.inbox(self.engine,cid)['orders']
            self.assertTrue({'recipient','mixed','delivery'}.isdisjoint(task))
            self.assertEqual(task['route'],'scm')
            self.assertEqual(task['id'],'501')
            self.assertCountEqual([l['name'] for l in task['lines']],
                                  [self.view()[self.ids[i]]['title'] for i in positions])
        with self.db.tx() as tx:
            self.assertTrue(pay.paid_group_ok(tx,'501',o))
            self.assertCountEqual(tx.rows('SELECT cid,gross FROM scma_revenue'),[
                dict(cid='44',gross=340000),dict(cid='45',gross=190000)])
            for change in [dict(customer_id='333'),dict(total_price=1),dict(refunds=[1]),
                           dict(line_items=o['line_items'][1:]),dict(total_discounts=1),
                           dict(line_items=o['line_items']+[o['line_items'][0]])]:
                self.assertFalse(pay.paid_group_ok(tx,'501',dict(o,**change)))
            with self.assertRaises(Stop):
                pay.collected(tx,self.ids[1],self.t)

    def test_one_mixed_payment_separate_intake_and_payout_one_central_dispatch(self):
        import scm_partner_finance as finance
        import scm_partner_orders as orders
        import scm_intake as intake
        self.assigned()
        owner=seller.OWNER
        def handle(op,partner,**args):
            action=intake if op in intake.OPS else finance
            return action.handle(self.engine,owner,True,dict(op=op,id=partner,confirm=op,
                                  checked=True,orderId='501',**args))
        handle('setCommission','44',rate=500,version=0)
        handle('setCommission','45',rate=1000,version=0)
        o,_=self.order(self.batch())
        self.sweep()
        self.assertEqual(orders.dispatch(self.engine),2)
        self.assertEqual({w['deliveryStatus'] for w in self.view().values()},{'preparing'})
        self.assertNotIn('deliveryTracking',str(self.view()))
        for cid in ('44','45'):
            for state in ('packed','sent'):
                orders.change(self.engine,cid,dict(id='501',state=state))
        self.assertEqual(handle('intake','44')['counts'],{'receive':2})
        first=handle('inspectIntake','44')
        self.assertEqual(len(first['lines']),2)
        firstPay=dict(commission=17000,amount=323000,rate=500,reference='ACT-44')
        self.assertRaises(Stop,handle,'recordPayout','44',**firstPay)
        with patch.dict(o,customer_id='333'):
            self.assertRaises(Stop,handle,'receiveStock','44',binding=first['binding'])
        handle('receiveStock','44',binding=first['binding'])
        self.assertEqual({w['deliveryStatus'] for w in self.view().values()},{'preparing'})
        dispatch=dict(tracking='SCM-2026-018',binding=first['binding'])
        self.assertRaises(Stop,handle,'recordDispatch','44',**dispatch)
        with patch.dict(o,customer_id='333'):
            self.assertRaises(Stop,handle,'recordPayout','44',**firstPay)
        handle('recordPayout','44',**firstPay)
        second=handle('inspectIntake','45')
        self.assertEqual(len(second['lines']),1)
        handle('receiveStock','45',binding=second['binding'])
        handle('recordPayout','45',commission=19000,amount=171000,rate=1000,reference='ACT-45')
        self.assertEqual({w['deliveryStatus'] for w in self.view().values()},{'ready'})
        self.assertEqual(handle('intake','44')['counts'],{'received':1,'send':1})
        self.assertEqual(len(handle('inspectIntake','44')['allLines']),4)
        handle('recordDispatch','44',**dispatch)
        self.assertEqual(handle('intake','44')['rows'],[])
        self.assertEqual({w['deliveryStatus'] for w in self.view().values()},{'sent'})
        self.assertEqual({w['deliveryTracking'] for w in self.view().values()},{dispatch['tracking']})
        for cid in (None,'44','45','333'):
            self.assertNotIn(dispatch['tracking'],str(self.db.snapshot(cid)))
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT SUM(amount) AS total FROM scma_partner_payout')['total'],494000)
            self.assertEqual(tx.one('SELECT COUNT(*) AS n FROM scma_outbound')['n'],1)
            self.assertEqual(tx.one('SELECT SUM(commission) AS total FROM scma_revenue')['total'],36000)

    def test_immediate_tracking_carrier_is_bound_to_the_buyers_sent_parcel(self):
        self.order(self.batch())
        self.sweep()
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_outbound VALUES('501','111',?,'VN-501')",self.t)
            tx.do("""INSERT INTO scma_pack(id,actor,customer,selection,anchor,signature,started,expires,
                     carrier,tracking,sent) VALUES('pack','111','333','o501','501','test',?,?,
                     'SPX Express','VN-501',?)""",self.t-60,self.t+900,self.t)
            self.assertNotIn('deliveryCarrier',pay.winner(tx,self.ids[0],'222'))
            tx.do("UPDATE scma_pack SET customer='222' WHERE id='pack'")
            self.assertNotIn('deliveryTracking',pay.winner(tx,self.ids[0],'333'))
            self.assertEqual(pay.admin(tx,self.ids[0])['deliveryCarrier'],'SPX Express')
        for winner in self.view().values():
            self.assertEqual((winner['deliveryTracking'],winner['deliveryCarrier']),('VN-501','SPX Express'))
            self.assertNotIn('seller',winner)
        for cid in (None,'333'):
            self.assertNotIn('VN-501',str(self.db.snapshot(cid)))

    def test_two_wins_same_partner_one_direct_parcel_only_buyer_sees_tracking(self):
        import scm_partner_orders as orders
        import scm_direct
        import scm_intake as intake
        self.assigned()
        ids=self.ids[1::2]
        o,receipts=self.order(self.batch(ids))
        o.update(shipping_address=dict(name='Buyer Test',phone='0900000222',address1='12 Phố Huế',
            ward='Hai Bà Trưng',province='Hà Nội'),refunds=[])
        self.assertEqual((o['total_price'],len(receipts)),(360000,1))
        self.sweep()
        self.assertSettled(ids)
        self.assertEqual(orders.dispatch(self.engine),2)
        orders.change(self.engine,'44',dict(id='501',state='packed'))
        request=dict(op='directAddress',id='501',confirm='directAddress')
        self.assertRaises(Stop,scm_direct.handle,self.engine,'45',request)
        preview=scm_direct.handle(self.engine,'44',request)
        self.assertIn('12 Phố Huế',preview['address'])
        self.assertNotIn('12 Phố Huế',str(orders.inbox(self.engine,'44')))
        shipment=dict(op='sendDirect',id='501',confirm='sendDirect',carrier='Hãng thử',
                      tracking='TRACK-501',binding=preview['binding'])
        scm_direct.handle(self.engine,'44',shipment)
        self.assertRaises(Stop,scm_direct.handle,self.engine,'44',request)
        view=self.view()
        for lot in self.ids:
            if lot in ids:
                self.assertEqual((view[lot]['deliveryStatus'],view[lot]['deliveryTracking']),('sent','TRACK-501'))
            else:self.assertNotIn('deliveryTracking',view[lot])
        for needle in ('Private 44','12 Phố Huế','Hãng thử','directAddress'):
            self.assertNotIn(needle,str(view))
        for cid in (None,'44','45','333'):
            self.assertNotIn('TRACK-501',str(self.db.snapshot(cid)))
        def manage(op,**kw):
            return intake.handle(self.engine,seller.OWNER,True,dict(id='44',orderId='501',checked=True,
                               op=op,confirm=op,**kw))
        proof=manage('inspectIntake')['binding']
        self.assertRaises(Stop,manage,'receiveStock',binding=proof)
        manage('verifyDirect',binding=proof)
        with self.db.tx() as tx:
            self.assertEqual(tx.one("SELECT count(*) AS n FROM scma_direct WHERE verified IS NOT NULL")['n'],1)
            self.assertFalse(tx.one("SELECT 1 FROM scma_intake"))
            self.assertFalse(tx.one("SELECT 1 FROM scma_outbound"))
            self.assertFalse(tx.one("SELECT 1 FROM scma_partner_payout"))
            tx.do("UPDATE scma_direct SET carrier='SPX Express · Private 44' WHERE oid='501'")
            for lot in ids:
                delivered=pay.winner(tx,lot,'222')
                self.assertEqual(delivered['deliveryCarrier'],'SPX Express')
                self.assertNotIn('Private 44',str(delivered))
                self.assertNotIn('deliveryCarrier',pay.winner(tx,lot,'333'))

    def test_two_wins_same_partner_keep_stack_still_go_to_scm(self):
        import scm_partner_orders as orders
        import scm_direct
        self.assigned()
        ids=self.ids[1::2]
        o,_=self.order(self.batch(ids),stack=True)
        self.sweep()
        self.assertSettled(ids,method='stack')
        self.assertEqual(o['total_price'],340000)
        self.assertEqual(orders.dispatch(self.engine),2)
        orders.change(self.engine,'44',dict(id='501',state='packed'))
        self.assertRaises(Stop,scm_direct.handle,self.engine,'44',dict(op='directAddress',
                          id='501',confirm='directAddress'))
        with self.db.tx() as tx:self.assertFalse(tx.one('SELECT 1 FROM scma_direct'))

    def test_partner_only_batch_charges_one_shipping_fee_and_rejects_self_assignment(self):
        import scm_partner_orders as orders
        import scm_direct
        self.assigned()
        ids=self.ids[1:3]
        o,_=self.order(self.batch(ids))
        self.assertEqual(o['total_price'],380000)
        self.sweep()
        self.assertSettled(ids)
        self.assertEqual(orders.dispatch(self.engine),2)
        for cid in ('44','45'):
            self.assertRaises(Stop,scm_direct.handle,self.engine,cid,dict(op='directAddress',
                              id='501',confirm='directAddress'))
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_direct'))
            self.assertTrue(pay.paid_group_ok(tx,'501',o))
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('222',1)")
            tx.do("INSERT INTO scma_partner_lot(lot,cid) VALUES(?,'222')",self.ids[0])
        self.assertRaises(Stop,self.batch,[self.ids[0],self.ids[3]])

    def test_mixed_keep_stack_free_and_no_desk_partner_handover(self):
        self.assigned()
        o,_=self.order(self.batch(),stack=True)
        self.sweep()
        self.assertSettled(self.ids,method='stack')
        self.assertEqual(o['total_price'],700000)
        with self.db.tx() as tx:
            self.assertTrue(pay.paid_group_ok(tx,'501',o))
            for lot in self.ids[1:]:
                self.assertRaises(Stop,pay.collected,tx,lot,self.t,pickup=True)
        for lot in self.ids[1:]:
            self.assertRaises(Stop,seller.Desk.write,self,'collected',id=lot,customer='222',orderId='501')
        self.assertFalse(any(item['collectedAt'] for item in self.view().values()))

    def test_signed_winner_only_no_checkout_from_public_or_admin(self):
        from collections import OrderedDict
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        import scm_identity
        server=FastMCP('batch-test',host='127.0.0.1',stateless_http=True,json_response=True)
        self.engine.public=self.db.snapshot
        self.engine.handle=lambda cid,data:self.call(data,cid)
        self.enterContext(patch.object(scm_identity,'_rates',OrderedDict()))
        scm_identity.install(server,'test',seller.KEY,self.info,self.engine)
        client=self.enterContext(TestClient(server.streamable_http_app()))
        client.headers['origin']=scm_identity.HOST
        def request(proof=None):
            payload=dict(op='winBatch',lots=self.ids)
            if proof:payload['proof']=proof
            r=client.post('/scm/auction/v1',json=payload)
            self.assertIn('no-store',r.headers['cache-control'])
            return r
        with patch.object(self.api,'put',side_effect=AssertionError('unexpected write')):
            for proof in [None,seller.proof('333'),seller.proof(seller.OWNER),seller.proof('222',delta=-120)]:
                r=request(proof)
                self.assertIn(r.status_code,(400,401,403,409))
                self.assertNotIn('tickets',r.text)
                self.assertNotIn('SCM-WIN-',r.text)
        r=request(seller.proof('222'))
        self.assertEqual(r.status_code,200)
        self.assertIs(r.json()['verified'],True)
        self.assertCountEqual([t['lot'] for t in r.json()['tickets']],self.ids)
        self.assertEqual(self.api.orders,[])

    def test_reused_bank_reference_cannot_pay_a_second_group(self):
        self.order(self.batch(self.ids[:2]))
        self.sweep()
        self.assertSettled(self.ids[:2])
        _,rows=self.order(self.batch(self.ids[2:]),oid='502',txid='702')
        rows[0]['receipt']['reference']='test-701'
        self.sweep()
        self.assertFalse(any(self.view()[lot]['paid'] for lot in self.ids[2:]))
        self.assertSettled(self.ids[:2])

    def test_duplicate_or_discounted_or_foreign_order_cannot_partially_settle(self):
        o,rows=self.order(self.batch())
        lines=o['line_items']
        for delta in [dict(line_items=lines+[lines[0]]),dict(customer_id=333),dict(total_discounts=1),
                      dict(total_price=699999),dict(discount_codes=[{'code':'BAD'}]),
                      dict(line_items=[dict(lines[0],quantity=2),*lines[1:]]),
                      dict(line_items=[dict(lines[0],price=1),*lines[1:]]),
                      dict(shipping_lines=[dict(title='Giao hàng',price=20000)]),
                      dict(line_items=[dict(lines[0],sku='SCM-WIN-'+'0'*24),*lines[1:]])]:
            with self.subTest(keys=list(delta)), patch.dict(o,delta):
                self.t+=150
                self.sweep()
                self.assertFalse(any(item['paid'] for item in self.view().values()))
        with patch.dict(rows[0],amount=1):
            self.t+=150
            self.sweep()
            self.assertFalse(any(item['paid'] for item in self.view().values()))

    def test_retail_line_qualifies_for_free_delivery_with_two_box_wins(self):
        selected=self.ids[:2]
        o,rows=self.order(self.batch(selected))
        o['line_items'].append(dict(variant_id=99,sku='SUPPLY',quantity=2,price=80000))
        o['total_price']=rows[0]['amount']=500000
        o['shipping_lines'][0]['price']=0
        self.sweep()
        self.assertSettled(selected)

    def test_last_line_failure_rolls_back_whole_group(self):
        o,rows=self.order(self.batch())
        # Force the final UPDATE to fail after earlier line writes.
        with self.db.tx() as tx:
            tx.do("""CREATE TRIGGER test_block BEFORE UPDATE OF status ON scma_sale
                     WHEN NEW.status='paid' AND NEW.stop=(SELECT max(stop) FROM scma_sale)
                     BEGIN SELECT RAISE(IGNORE); END""")
        pay.record(self.db,self.ids[0],'501',o,rows)
        with self.db.tx() as tx:
            self.assertFalse(tx.one("SELECT 1 FROM scma_sale WHERE status='paid'"))
            self.assertFalse(tx.one("SELECT 1 FROM scma_winpay WHERE ref IS NOT NULL OR oid IS NOT NULL"))
            self.assertFalse(tx.one("SELECT 1 FROM scma_win_group"))
            tx.do('DROP TRIGGER test_block')
        pay.record(self.db,self.ids[-1],'501',o,rows)
        self.assertSettled(self.ids)
