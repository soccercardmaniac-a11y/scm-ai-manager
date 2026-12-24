"""Keep Stack shipping. Real signed requests and ledger, entirely local Sapo data."""
from collections import OrderedDict
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import scm_identity
from scm_identity import Stop
import scm_partner_orders as orders
import test_scm_desk as desk
from test_scm_ledger import emit, iso
import test_scm_partner as member
from test_scm_partner_stack import Portal
import test_scm_winbatch as wins


CUSTOMER='222'
OWNER=desk.OWNER
RECIPIENT=dict(name='Nguyễn Văn Kiểm Thử',phone='0900000222',address='Số 123 đường kiểm thử, phường Đống Đa, Hà Nội')


class Shipping(Portal,unittest.TestCase):
    """Four boxes worth 700k, all kept at SCM on one paid order."""
    view=wins.CombinedWins.view
    call=wins.CombinedWins.call
    batch=wins.CombinedWins.batch
    order=wins.CombinedWins.order
    sweep=wins.CombinedWins.sweep
    tearDown=wins.CombinedWins.tearDown
    signed=member.Portal.call

    def setUp(self):
        self.enterContext(patch.object(scm_identity,'_rates',OrderedDict()))
        wins.CombinedWins.setUp(self)
        self.source,self.original_receipt=self.order(self.batch(),stack=True)
        self.sweep()
        self.kept=[row['id'] for row in self.mine()]
        self.assertEqual(len(self.kept),4)
        self.assertEqual(self.source['total_price'],700000)
        self.assertEqual(self.api.calls,4)
        self.assertEqual({row['state'] for row in self.mine()},{'kept'})

    def add_partner(self,prepared=True):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,name,active) VALUES('44','Kho 44',1),('45','Kho 45',1)")
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES('44','a','abc','def','1001','Toploader',35000,?,'published',?)""",
                     self.t-120,json.dumps({'991':'SCM-SP-1'}))
        line=dict(product_id=1001,variant_id=991,sku='SCM-SP-1',price=35000,quantity=2,
                  requires_shipping=True,variant_title='Trắng',fulfillment_status=None)
        self.partner_order=dict(self.source,id='1401',name='#1401',total_price=70000,line_items=[line])
        self.api.orders.append(self.partner_order)
        if prepared:
            orders.dispatch(self.engine)
            for state in ('accepted','packed','kept'):
                orders.change(self.engine,'44',dict(id='1401',state=state))
        return next(r['id'] for r in self.signed(CUSTOMER,'myStack')['rows'] if r['number']=='#1401')

    def add_retail(self,cid=CUSTOMER):
        line=dict(product_id=1002,variant_id=992,sku='BOX',price=170000,quantity=1,title='Box bán sẵn',
                  requires_shipping=True,fulfillment_status=None)
        self.retail=dict(self.source,id='1402',name='#1402',customer=dict(id=int(cid)),total_price=170000,line_items=[line])
        self.api.orders.append(self.retail)
        self.send(OWNER,'syncStack','1402')
        return next(row['id'] for row in self.mine(cid) if row['number']=='#1402')

    def action(self,who,op,**kw):
        return self.signed(who,op,confirm=op,**kw)

    def start(self,ids=None,cid=CUSTOMER,**changes):
        args=dict(RECIPIENT,ids=self.kept if ids is None else ids)
        args.update(changes)
        return self.action(cid,'startShip',**args)

    def fee(self,ticket,*,pending=False,oid='502',txid='702'):
        _,_,o,rows=emit('',CUSTOMER,order=oid,tx=txid,t=self.t)
        pid=next(p['id'] for p in self.api.products.values()
                 if p['variants'][0]['sku']==ticket['sku'])
        o['line_items'][0].update(product_id=pid,variant_id=int(ticket['variant']),sku=ticket['sku'])
        o.update(name='#'+oid,token='receipt-stack-'+oid,fulfillment_status=None)
        if pending:o.update(financial_status='pending',paid_on=None)
        self.api.orders.append(o)
        self.api.receipts[oid]=[] if pending else rows
        self.t+=3
        return o,rows

    def sync(self):
        import scm_stack_ship
        self.t+=20
        scm_stack_ship.sweep(self.engine)

    def group(self,token):
        return [r for r in self.mine() if (r.get('ship') or {}).get('id')==token]

    def check_group(self,token,expected,n):
        members=self.group(token)
        self.assertEqual(len(members),n)
        for r in members:
            ship=r['ship']
            self.assertEqual((ship['state'],ship['count'],ship['fee']),(expected,n,20000))
        return members

    def paid(self,ids=None):
        ticket=self.start(ids)
        self.fee_order,self.fee_rows=self.fee(ticket)
        self.sync()
        self.check_group(ticket['id'],'paid',len(ids or self.kept))
        return ticket['id']

    def send_parcel(self,token,who=OWNER,**changes):
        args=dict(id=token,carrier='Viettel Post',tracking='SCM92001234')
        args.update(changes)
        return self.action(who,'sendShip',**args)

    def assert_scrubbed(self,shipment):
        with self.db.tx() as tx:
            row=tx.one("SELECT name,phone,address FROM scma_shipment WHERE id=?",shipment)
        self.assertFalse(any(row.values()))

    def test_four_boxes_single_20k_fee_bank_confirmation_then_ship(self):
        saved=deepcopy(self.source)
        ticket=self.start()
        shipment=ticket['id']
        self.assertRegex(shipment,'^[a-f0-9]{32}$')
        self.assertRegex(ticket['sku'],'^SCM-WIN-SHIP-[A-F0-9]{24}$')
        self.assertRegex(ticket['variant'],'^[1-9][0-9]*$')
        self.assertEqual((ticket['amount'],ticket['state']),(20000,'ready'))
        self.assertGreater(ticket['expires'],self.t)
        self.assertEqual(self.api.calls,5)
        self.assertEqual(len(self.api.orders),1)
        product,=[p for p in self.api.products.values() if p['published_on']]
        line,=product['variants']
        self.assertEqual((line['price'],line['inventory_quantity'],line['sku']),(20000,1,ticket['sku']))
        self.assertIs(line['requires_shipping'],False)
        self.assertEqual({r['warehouseKey'] for r in self.check_group(shipment,'ready',4)},{'scm'})
        for value in RECIPIENT.values():
            self.assertNotIn(value,str(product))
            self.assertNotIn(value,str(self.warehouse(OWNER,'scm')))
        self.assertEqual(self.action(CUSTOMER,'payShip',id=shipment)['variant'],ticket['variant'])
        self.assertEqual(self.api.calls,5)
        o,rows=self.fee(ticket,pending=True)
        self.sync()
        self.check_group(shipment,'pending',4)
        self.assertRaises(Stop,self.action,OWNER,'acceptShip',id=shipment)
        self.assertRaises(Stop,self.action,CUSTOMER,'cancelShip',id=shipment)
        self.assertRaises(Stop,self.action,'333','payShip',id=shipment)
        resume=self.action(CUSTOMER,'payShip',id=shipment)
        self.assertEqual(resume['receiptPage'],'https://scmhobbystore.com/checkout/thankyou/receipt-stack-502')
        self.assertEqual(resume['amount'],20000)
        self.assertEqual(len(self.api.orders),2)
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.receipts['502']=rows
        self.sync()
        self.check_group(shipment,'paid',4)
        self.assertFalse(product['published_on'])
        self.assertEqual(line['inventory_quantity'],0)
        self.assertRaises(Stop,self.action,OWNER,'shipAddress',id=shipment)
        self.assertRaises(Stop,self.send_parcel,shipment)
        self.assertRaises(Stop,self.action,CUSTOMER,'acceptShip',id=shipment)
        self.action(OWNER,'acceptShip',id=shipment)
        self.check_group(shipment,'accepted',4)
        addr=self.action(OWNER,'shipAddress',id=shipment)
        self.assertEqual({k:addr[k] for k in RECIPIENT},RECIPIENT)
        self.assertCountEqual([l['name'] for l in addr['lines']],[r['title'] for r in self.view().values()])
        self.assertRaises(Stop,self.send_parcel,shipment,who=CUSTOMER)
        self.send_parcel(shipment)
        members=self.check_group(shipment,'sent',4)
        for r in members:
            self.assertEqual((r['ship']['carrier'],r['ship']['tracking']),('Viettel Post','SCM92001234'))
        self.assertTrue(all(r['collectedAt'] for r in self.view().values()))
        self.assertRaises(Stop,self.start,[members[0]['id']])
        self.assert_scrubbed(shipment)
        self.assertEqual(saved,self.source)
        self.assertEqual(len(self.api.orders),2)
        self.assertEqual(self.api.calls,5)

    def test_ship_part_of_a_win_batch_then_ship_rest_for_another_20k(self):
        first=self.start(self.kept[:3])
        second=self.start(self.kept[3:])
        for key in ('id','variant','sku'):self.assertNotEqual(first[key],second[key])
        self.assertEqual(first['amount']+second['amount'],40000)
        self.fee(first)
        self.fee(second,oid='503',txid='703')
        self.sync()
        self.sync()
        self.action(OWNER,'acceptShip',id=first['id'])
        self.send_parcel(first['id'])
        self.check_group(first['id'],'sent',3)
        self.check_group(second['id'],'paid',1)
        self.assertEqual(sum(bool(r['collectedAt']) for r in self.view().values()),3)

    def test_retail_and_win_same_warehouse_pay_together(self):
        selected=[self.add_retail(),self.kept[0]]
        shipment=self.paid(selected)
        self.action(OWNER,'acceptShip',id=shipment)
        self.send_parcel(shipment)
        members=self.check_group(shipment,'sent',2)
        self.assertEqual({r['number'] for r in members},{'#501','#1402'})
        self.assertEqual(sum(bool(r['collectedAt']) for r in self.view().values()),1)

    def test_prepay_combined_ship_before_partner_processing_then_scm_only(self):
        partner=self.add_partner(prepared=False)
        self.assertFalse(self.warehouse(OWNER,'44')[0]['ready'])
        token=self.paid([partner,self.kept[0]])
        members=self.check_group(token,'paid',2)
        self.assertNotIn('Kho 44',str(members))
        self.assertEqual({r['warehouseKey'] for r in members},{'scm'})
        self.assertEqual({r['ship']['ready'] for r in members},{False})
        self.assertRaisesRegex(Stop,'ship_waiting',self.action,OWNER,'acceptShip',id=token)
        for state in ('accepted','packed','kept'):
            orders.change(self.engine,'44',dict(id='1401',state=state))
        self.assertRaisesRegex(Stop,'ship_waiting',self.action,OWNER,'acceptShip',id=token)
        self.receive()
        for who in ('44','45','333'):
            self.assertRaises(Stop,self.action,who,'acceptShip',id=token)
            self.assertRaises(Stop,self.warehouse,who)
        self.action(OWNER,'acceptShip',id=token)
        for who in ('44','45','333'):
            self.assertRaises(Stop,self.action,who,'shipAddress',id=token)
            self.assertRaises(Stop,self.send_parcel,token,who=who)
        addr=self.action(OWNER,'shipAddress',id=token)
        self.assertEqual(addr['phone'],RECIPIENT['phone'])
        self.assertIn(('Toploader',2),[(l['name'],l['quantity']) for l in addr['lines']])
        self.assertEqual(len(addr['lines']),2)
        self.assertNotIn(token,str(self.mine('333')))
        with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0 WHERE cid='44'")
        self.send_parcel(token)
        self.check_group(token,'sent',2)
        self.assert_scrubbed(token)

    def test_previously_paid_partner_ship_is_private_and_now_owned_by_scm(self):
        partner=self.add_partner()
        token=self.paid([partner])
        # Simulate the old seller-specific shipment row without touching the fee.
        with self.db.tx() as tx:
            tx.do("UPDATE scma_shipment SET seller='44' WHERE id=?",token)
        row,=self.check_group(token,'paid',1)
        self.assertEqual(row['warehouse'],'SCM Hobby Store')
        self.assertFalse(row['ship']['ready'])
        self.assertRaises(Stop,self.action,'44','acceptShip',id=token)
        self.assertRaisesRegex(Stop,'ship_waiting',self.action,OWNER,'acceptShip',id=token)
        self.receive()
        self.action(OWNER,'acceptShip',id=token)
        self.assertRaises(Stop,self.action,'44','shipAddress',id=token)
        self.send_parcel(token)
        self.check_group(token,'sent',1)
        self.assertEqual(self.api.calls,5)

    def test_changed_intake_after_acceptance_blocks_address_and_dispatch(self):
        partner=self.add_partner()
        self.receive()
        token=self.paid([partner,self.kept[0]])
        self.action(OWNER,'acceptShip',id=token)
        with self.db.tx() as tx:tx.do("UPDATE scma_intake SET fingerprint='changed'")
        self.assertRaisesRegex(Stop,'ship_waiting',self.action,OWNER,'shipAddress',id=token)
        self.assertRaisesRegex(Stop,'ship_waiting',self.send_parcel,token)
        self.assertFalse(any(r['collectedAt'] for r in self.view().values()))

    def test_missing_partner_source_after_payment_rejected(self):
        partner=self.add_partner()
        self.receive()
        token=self.paid([partner,self.kept[0]])
        self.partner_order['line_items'][0]['quantity']=1
        self.assertRaises(Stop,self.action,OWNER,'acceptShip',id=token)

    def test_reject_foreign_mixed_duplicate_stale_and_bad_details_before_product_creation(self):
        other=self.add_retail('333')
        self.assertRaises(Stop,self.start,self.kept,cid='333')
        for ids in ([],[self.kept[0]]*2,[self.kept[0],other],['f'*32],self.kept[0],self.kept*11):
            with self.subTest(ids=ids):self.assertRaises(Stop,self.start,ids)
        for changes in (dict(name=''),dict(phone='123'),dict(address='Hà Nội'),dict(address='x'*351),
                        dict(amount=0),dict(seller='44'),dict(customer=OWNER)):
            with self.subTest(changes=changes):self.assertRaises(Stop,self.start,**changes)
        self.send(CUSTOMER,'requestPickup',self.kept[0])
        self.assertRaises(Stop,self.start,self.kept)
        self.assertEqual(self.api.calls,4)
        self.assertEqual([r for r in self.mine() if r.get('ship')],[])

    def test_ship_reservation_blocks_pickup_and_auction_desk_double_handover(self):
        ticket=self.start()
        token=ticket['id']
        reserved=self.check_group(token,'ready',4)
        self.assertRaises(Stop,self.start,[reserved[0]['id']])
        self.assertRaises(Stop,self.send,CUSTOMER,'requestPickup',reserved[0]['id'])
        self.assertRaises(Stop,desk.Desk.write,self,'collected',id=self.ids[0],customer=CUSTOMER,orderId='501')
        self.assertRaises(Stop,self.action,'333','cancelShip',id=token)
        self.assertEqual(self.api.calls,5)
        self.action(CUSTOMER,'cancelShip',id=token)
        self.assert_scrubbed(token)
        self.assertFalse(any(p['published_on'] for p in self.api.products.values()))
        self.assertFalse(any(r.get('ship') for r in self.mine()))
        self.assertRaises(Stop,self.action,CUSTOMER,'payShip',id=token)
        self.send(CUSTOMER,'requestPickup',self.mine()[0]['id'])
        self.assertEqual(self.api.calls,5)

    def test_changed_source_before_request_creates_no_fee(self):
        self.source.update(refunds=[dict(id='999')])
        self.assertRaises(Stop,self.start)
        self.assertEqual(self.api.calls,4)

    def test_changed_source_blocks_acceptance_and_address(self):
        token=self.paid()
        self.source['customer']['id']=333
        self.assertRaises(Stop,self.action,OWNER,'acceptShip',id=token)
        self.assertRaises(Stop,self.action,OWNER,'shipAddress',id=token)
        self.assertFalse(any(r['collectedAt'] for r in self.view().values()))

    def test_changed_source_blocks_dispatch_of_whole_parcel(self):
        token=self.paid()
        self.action(OWNER,'acceptShip',id=token)
        self.source['line_items'].pop()
        self.assertRaises(Stop,self.send_parcel,token)
        self.assertFalse(any(r['collectedAt'] for r in self.view().values()))

    def test_carrier_and_tracking_required(self):
        token=self.paid()
        self.action(OWNER,'acceptShip',id=token)
        for invalid in [dict(carrier=''),dict(tracking='')]:
            self.assertRaises(Stop,self.send_parcel,token,**invalid)
        self.check_group(token,'accepted',4)
        self.assertFalse(any(r['collectedAt'] for r in self.view().values()))

    def assert_unpaid(self,token):
        self.sync()
        self.assertRaises(Stop,self.action,OWNER,'acceptShip',id=token)
        self.assertRaises(Stop,self.action,OWNER,'shipAddress',id=token)
        self.assertFalse(any(r['collectedAt'] for r in self.view().values()))
        self.assertFalse(any(r['ship']['state'] in ('paid','accepted','sent') for r in self.group(token)))

    def test_wrong_customer_never_unlocks_or_gets_receipt(self):
        ticket=self.start()
        o,_=self.fee(ticket)
        o['customer_id']=333
        self.assert_unpaid(ticket['id'])
        self.assertRaises(Stop,self.action,'333','payShip',id=ticket['id'])

    def test_fee_plus_extra_shipping_rejected(self):
        ticket=self.start()
        o,rows=self.fee(ticket)
        o.update(shipping_lines=[dict(price=20000,title='Giao hàng')],total_price=40000)
        rows[0]['amount']=40000
        self.assert_unpaid(ticket['id'])

    def test_fee_order_with_extra_retail_line_rejected(self):
        ticket=self.start()
        o,_=self.fee(ticket)
        o['line_items'].append(dict(price=0,quantity=1,variant_id=8899,sku='OTHER',requires_shipping=False))
        self.assert_unpaid(ticket['id'])

    def test_manual_payment_does_not_unlock(self):
        ticket=self.start()
        _,rows=self.fee(ticket)
        rows[0]['user_id']=12
        self.assert_unpaid(ticket['id'])

    def test_mismatched_transaction_amount_rejected(self):
        ticket=self.start()
        _,rows=self.fee(ticket)
        rows[0]['amount']=1
        self.assert_unpaid(ticket['id'])

    def test_auction_bank_reference_cannot_also_pay_a_parcel(self):
        ticket=self.start()
        _,rows=self.fee(ticket)
        rows[0]['receipt']['reference']=self.original_receipt[0]['receipt']['reference']
        self.assert_unpaid(ticket['id'])

    def test_replayed_bank_reference_cannot_pay_two_parcels(self):
        first=self.paid(self.kept[:2])
        ticket=self.start(self.kept[2:])
        _,rows=self.fee(ticket,oid='503',txid='703')
        rows[0]['receipt']['reference']=self.fee_rows[0]['receipt']['reference']
        self.assert_unpaid(ticket['id'])
        self.check_group(first,'paid',2)

    def test_paid_fee_cannot_be_cancelled_before_worker_observes_it(self):
        ticket=self.start()
        self.fee(ticket)
        self.assertRaises(Stop,self.action,CUSTOMER,'cancelShip',id=ticket['id'])
        self.sync()
        self.check_group(ticket['id'],'paid',4)
        self.assertRaises(Stop,self.action,CUSTOMER,'cancelShip',id=ticket['id'])

    def test_signed_route_rejects_missing_proof_bad_origin_and_wrong_account(self):
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        import scm_desk
        srv=FastMCP('stack-ship-test',host='127.0.0.1',stateless_http=True,json_response=True)
        scm_desk.install(srv,desk.KEY,self.engine,self.info)
        path='/scm/auction/partner'
        body=dict(RECIPIENT,op='startShip',confirm='startShip',ids=self.kept)
        with TestClient(srv.streamable_http_app()) as client:
            self.assertEqual(client.post(path,json=dict(body,proof=member.sign(CUSTOMER))).status_code,403)
            client.headers['origin']=scm_identity.HOST
            for bad in (body,dict(body,proof=member.sign('333')),dict(body,proof=member.sign(CUSTOMER),confirm='')):
                r=client.post(path,json=bad)
                self.assertIn(r.status_code,(400,401,403,409))
                self.assertNotIn(RECIPIENT['phone'],r.text)
            self.assertEqual(self.api.calls,4)
            good=client.post(path,json=dict(body,proof=member.sign(CUSTOMER)))
            self.assertEqual(good.status_code,200)
            self.assertIn('no-store',good.headers['cache-control'])
            self.assertEqual(good.json()['amount'],20000)
            self.assertNotIn(RECIPIENT['phone'],good.text)

    def test_simultaneous_requests_cannot_charge_the_same_item_twice(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        start=Barrier(2)
        def choose(ids):
            start.wait(timeout=10)
            try:return self.start(ids)
            except Stop:return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(choose,[self.kept[:3],self.kept[2:]]))
        shipment,=[t for t in results if t]
        self.assertEqual(self.api.calls,5)
        self.assertIn(len(self.group(shipment['id'])),(2,3))
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT count(*) AS n FROM scma_shipment')['n'],1)

    def test_pickup_while_sapo_is_read_prevents_fee_creation(self):
        read=self.api.read
        pending=True
        def move(c,path,**kwargs):
            nonlocal pending
            if path=='orders/501.json' and pending:
                pending=False
                self.send(CUSTOMER,'requestPickup',self.kept[-1])
            return read(c,path,**kwargs)
        with patch.object(self.api,'read',side_effect=move):
            self.assertRaises(Stop,self.start)
        self.assertEqual(self.api.calls,4)
        self.assertFalse(any(r.get('ship') for r in self.mine()))

    def test_active_items_survive_server_restart_no_duplicate_product(self):
        from scm_ledger import Ledger
        ticket=self.start()
        self.db=self.engine.db=Ledger(self.db.path,self.db.gateway,self.db.variant,True,lambda:self.t)
        self.db.bid_mode=True
        self.check_group(ticket['id'],'ready',4)
        self.assertRaises(Stop,self.start)
        self.assertEqual(self.action(CUSTOMER,'payShip',id=ticket['id'])['variant'],ticket['variant'])
        self.assertEqual(self.api.calls,5)

    def test_unused_expired_service_releases_custody_and_clears_personal_data(self):
        ticket=self.start()
        self.t=ticket['expires']
        self.sync()
        self.assert_scrubbed(ticket['id'])
        self.assertFalse(any(r.get('ship') for r in self.mine()))
        self.assertFalse(any(p['published_on'] for p in self.api.products.values()))
        self.assertRaises(Stop,self.action,CUSTOMER,'payShip',id=ticket['id'])
        self.assertNotEqual(self.start([self.mine()[0]['id']])['variant'],ticket['variant'])

    def test_consumed_stock_without_confirmed_order_is_not_released(self):
        ticket=self.start()
        product,=[p for p in self.api.products.values() if p['published_on']]
        product['variants'][0]['inventory_quantity']=0
        self.assertRaises(Stop,self.action,CUSTOMER,'cancelShip',id=ticket['id'])
        self.check_group(ticket['id'],'review',4)
        self.assertRaises(Stop,self.start)
        self.assertEqual(self.api.calls,5)

    def test_sapo_void_releases_each_row_only_after_terminal_order_check(self):
        ticket=self.start()
        o,_=self.fee(ticket,pending=True)
        self.sync()
        self.check_group(ticket['id'],'pending',4)
        o.update(financial_status='voided',cancelled_on=iso(self.t))
        self.sync()
        self.assert_scrubbed(ticket['id'])
        self.assertFalse(any(r.get('ship') for r in self.mine()))
        self.assertEqual({r['state'] for r in self.mine()},{'kept'})

    def test_shipping_fee_refund_blocks_address_and_sending(self):
        token=self.paid()
        self.action(OWNER,'acceptShip',id=token)
        self.fee_order.update(financial_status='refunded',refunds=[dict(id='999')])
        self.assertRaises(Stop,self.action,OWNER,'shipAddress',id=token)
        self.assertRaises(Stop,self.send_parcel,token)
        self.assertFalse(any(r['collectedAt'] for r in self.view().values()))

    def test_mine_imports_only_own_still_kept_store_items_once(self):
        def order(n,cid=222,**extra):
            item=dict(product_id=1002,variant_id=992,sku='BOX',price=170000,quantity=1,
                      title='Hàng mua ngay',requires_shipping=True,fulfillment_status=None)
            x=dict(self.source,id=str(n),name='#'+str(n),customer=dict(id=cid),
                   total_price=170000,line_items=[item])
            x.update(extra)
            self.api.orders.append(x)
        order(1402)
        order(1403,333)
        order(1404,financial_status='pending')
        order(1405,shipping_lines=[dict(title='Giao hàng')])
        order(1406,fulfillment_status='fulfilled')
        result=self.signed(CUSTOMER,'myStack')['rows']
        self.assertEqual(len(result),5)
        retail,=[r for r in result if r['number']=='#1402']
        self.assertEqual(retail['warehouseKey'],'scm')
        self.assertEqual(len(self.signed(CUSTOMER,'myStack')['rows']),5)
        self.assertEqual(self.mine('333'),[])
        self.assertEqual(self.start([self.kept[0],retail['id']])['amount'],20000)

    def test_tracking_visible_only_to_winner_and_warehouse(self):
        key=self.paid()
        self.action(OWNER,'acceptShip',id=key)
        self.send_parcel(key)
        self.assertNotIn('stackShipment',str(self.db.snapshot('333')))
        self.assertNotIn('stackShipment',str(self.db.snapshot()))
        for win in self.view().values():
            self.assertEqual(win['stackShipment'],dict(state='sent',carrier='Viettel Post',tracking='SCM92001234'))
            self.assertNotIn(RECIPIENT['address'],str(win))


class MixedShipments(Portal,unittest.TestCase):
    """A paid order has an SCM win, two wins from seller A and one from seller B."""
    view=wins.CombinedWins.view
    call=wins.CombinedWins.call
    batch=wins.CombinedWins.batch
    order=wins.CombinedWins.order
    sweep=wins.CombinedWins.sweep
    tearDown=wins.CombinedWins.tearDown
    signed=member.Portal.call
    action=Shipping.action
    start=Shipping.start
    fee=Shipping.fee
    sync=Shipping.sync
    group=Shipping.group
    check_group=Shipping.check_group
    paid=Shipping.paid
    send_parcel=Shipping.send_parcel

    def setUp(self):
        self.enterContext(patch.object(scm_identity,'_rates',OrderedDict()))
        wins.CombinedWins.setUp(self)
        wins.CombinedWins.assigned(self)
        self.source,_=self.order(self.batch(),stack=True)
        self.source['name']='#1192'
        self.sweep()
        # Open the buyer view immediately, before any periodic dispatch scan.
        initial=self.signed(CUSTOMER,'myStack')['rows']
        self.assertEqual(len(initial),3)
        self.assertEqual({r['number'] for r in initial},{'#1192'})
        self.assertEqual(sum(len(row['lines']) for row in initial),4)
        self.assertNotIn('Private ',str(initial))
        self.assertEqual({r['warehouseKey'] for r in initial},{'scm'})
        self.assertEqual(sum(row['ready'] for row in initial),1)
        self.kept=[row['id'] for row in initial]

    def receive(self,seller,oid):
        preview=self.signed(OWNER,'inspectIntake',id=seller,orderId=oid)
        args=dict(id=seller,orderId=oid,binding=preview['binding'],checked=True)
        self.assertRaises(Stop,self.action,seller,'receiveStock',**args)
        self.assertTrue(self.action(OWNER,'receiveStock',**args)['saved'])

    def transfer(self,seller):
        for stage in ('accepted','packed','kept'):
            orders.change(self.engine,seller,dict(id='501',state=stage))

    def test_mixed_stack_custody_all_lines_received_once_then_one_fee(self):
        token=self.paid()
        self.assertEqual(len(self.api.orders),2)
        self.assertEqual(self.fee_order["total_price"],"20000.00")
        for row in self.view().values():
            self.assertEqual(row['stackShipment']['state'],'paid')
            self.assertNotIn('seller',row['stackShipment'])
        self.transfer('44')
        self.transfer('45')
        self.receive('44','501')
        self.assertFalse(self.warehouse(OWNER,'44')[0]['ship']['ready'])
        self.assertRaisesRegex(Stop,'ship_waiting',self.action,OWNER,'acceptShip',id=token)
        self.assertRaises(Stop,self.start)
        self.assertRaises(Stop,self.action,'45','acceptShip',id=token)
        self.receive('45','501')
        self.assertTrue(all(r['ship']['ready'] for r in self.mine()))
        self.action(OWNER,'acceptShip',id=token)
        self.assertEqual(len(self.action(OWNER,'shipAddress',id=token)['lines']),4)
        self.send_parcel(token)
        self.check_group(token,'sent',3)
        self.assertTrue(all(r['collectedAt'] for r in self.view().values()))
        self.assertRaises(Stop,self.send_parcel,token)
        self.assertNotIn('Private ',str(self.mine()))
        self.assertEqual(len(self.api.orders),2)

    def test_two_wins_grouped_for_one_pickup_other_wins_still_available(self):
        self.transfer('44')
        self.receive('44','501')
        token=self.warehouse(OWNER,'44')[0]['id']
        self.send(CUSTOMER,'requestPickup',token)
        token=self.warehouse(OWNER,'44')[0]['id']
        self.assertRaises(Stop,self.send,'44','releaseStack',token)
        self.send(OWNER,'releaseStack',token)
        self.assertEqual([bool(self.view()[lot]['collectedAt']) for lot in self.ids],
                         [False,True,False,True])
        self.assertEqual([r['state'] for r in self.warehouse(OWNER,'44')],['collected'])
        self.assertRaises(Stop,self.start,[token])

    def test_incomplete_sapo_membership_cannot_bill_ship_for_otherwise_valid_wins(self):
        del self.source['line_items'][0]
        self.assertRaises(Stop,self.start)
        self.assertEqual(self.api.calls,4)
