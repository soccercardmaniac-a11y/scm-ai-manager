"""SCM parcel workflow on a temporary ledger and an in-memory provider, including auth."""
import io
import json
import os
import unittest
import zipfile
from copy import deepcopy
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
from scm_identity import Stop,HOST
import scm_desk
import scm_shipping as pack
import test_scm_stack_ship as sample
from test_scm_partner import sign,KEY,OWNER
STAFF='983'
USER=sample.CUSTOMER


class Parcels(unittest.TestCase):
    def setUp(self):
        f=self.f=sample.Shipping()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.addCleanup(f.tearDown)
        self.db=f.db
        self.enterContext(patch.dict(os.environ,SCM_SHIPPING_MEMBER=STAFF,SCM_SHIPPING_EMAIL='BIDDER983@example.net'))
        self.now=self.add('601')

    def add(self,oid,cid=USER):
        f=self.f
        line=dict(title='Bìa',variant_id=33456,product_id=5567,price=120000,quantity=1,requires_shipping=True)
        o=dict(deepcopy(f.source),id=oid,name='#'+oid,customer=dict(id=int(cid),first_name='An',phone='0905111345'),
               total_price=140000,line_items=[line],shipping_lines=[dict(title='Giao hàng tận nơi',price=20000)],
               shipping_address=dict(name='An',phone='0905111345',address1='Số 2 Đường Thử',province='Hà Nội'))
        f.api.orders.append(o)
        return o

    def act(self,op='queue',who=STAFF,**extra):
        return pack.handle(KEY,self.f.engine,self.f.info,dict(op=op,proof=sign(who),**extra))

    def send(self,prepared,ids=None,tracking='SPX010001',who=STAFF):
        return self.act('send',who,confirm='send',ids=ids or ['o601'],carrier='SPX Express',
                        tracking=tracking,binding=prepared['binding'])

    def test_auth_and_scope(self):
        for who in [USER,'45']:
            with self.assertRaisesRegex(Stop,'forbidden'):self.act(who=who)
        with patch.dict(os.environ,SCM_SHIPPING_EMAIL='wrong@example.net'):
            with self.assertRaisesRegex(Stop,'forbidden'):self.act()
        for key in ('finance','intake','acceptShip','recordPayout','grant'):
            with self.assertRaises(Stop):self.act(key)
            with self.assertRaises(Stop):self.f.signed(STAFF,key)
        q=self.act()
        self.assertEqual(q['rows'],self.act(who=OWNER)['rows'])
        self.assertNotRegex(json.dumps(q),'0905111345|address|phone|email')
        self.assertEqual(len(q['rows']),5)
        self.assertEqual([r['id'] for r in q['rows'] if r['state']=='ready'],['o601'])

    def test_auto_bundle_pickup_other_buyer_and_partner_in_transit(self):
        f=self.f
        f.add_partner()
        f.add_retail('333')
        f.action(USER,'requestPickup',id=f.kept[1])
        prior=f.api.calls
        parcel=self.act('preview',ids=['o601'])
        self.assertEqual(parcel['orders'],['#601','#501'])
        self.assertEqual(parcel['extraCount'],3)
        self.assertEqual(len(parcel['lines']),4)
        self.assertEqual(parcel['recipient']['phone'],'0905111345')
        self.assertIn('/admin/orders/601#scm-ship-spx',parcel['sapoUrl'])
        self.assertEqual(self.act('preview',ids=['o601'])['binding'],parcel['binding'])
        with self.assertRaisesRegex(Stop,'ship_busy'):self.act('preview',OWNER,ids=['o601'])
        with self.assertRaisesRegex(Stop,'ship_busy'):f.start([f.kept[0]])
        with self.assertRaisesRegex(Stop,'ship_busy'):f.action(USER,'requestPickup',id=f.kept[0])
        saved=self.send(parcel)
        self.assertEqual(saved,self.send(parcel))
        self.assertEqual(f.api.calls,prior)
        self.assertEqual(sum(bool((r.get('ship') or {}).get('bundled')) for r in f.mine()),3)
        self.assertEqual(len([r for r in self.act()['rows'] if r['state']=='sent']),4)
        self.assertEqual([r['state'] for r in f.mine('333')],['kept'])
        self.assertEqual([r['state'] for r in f.mine() if r['number']=='#1401'],['kept'])
        with self.assertRaises(Stop):self.act('preview',ids=['o601'])
        with self.assertRaises(Stop):self.send(parcel,tracking='SPX010002')

    def test_discover_unmirrored_retail(self):
        o=self.add('905')
        o.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=120000)
        parcel=self.act('preview',ids=['o601'])
        self.assertEqual(parcel['extraCount'],5)
        self.assertIn('#905',parcel['includedStack'])
        self.send(parcel)
        self.assertEqual(len([r for r in self.f.mine() if (r.get('ship') or {}).get('bundled')]),5)

    def test_cancel_and_timeout(self):
        parcel=self.act('preview',ids=['o601'])
        with self.assertRaises(Stop):self.act('release',OWNER,ids=['o601'],binding=parcel['binding'],confirm='release')
        self.act('release',ids=['o601'],binding=parcel['binding'],confirm='release')
        with self.assertRaisesRegex(Stop,'expired'):self.send(parcel)
        parcel=self.act('preview',ids=['o601'])
        self.f.t+=901
        with self.assertRaisesRegex(Stop,'expired'):self.send(parcel)
        self.assertTrue(self.act('preview',OWNER,ids=['o601'])['binding'])

    def test_delayed_booking_holds_original_stack(self):
        parcel=self.act('preview',ids=['o601'])
        self.now.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',tracking_number='SPX010001')])
        self.f.t+=901
        self.add('602')
        with patch.object(pack,'_read',side_effect=Stop('offline')):
            pack.reconcile(self.f.engine)
            with self.assertRaisesRegex(Stop,'ship_busy'):self.f.start([self.f.kept[0]])
        with self.assertRaisesRegex(Stop,'ship_busy'):self.act('preview',OWNER,ids=['o602'])
        self.f.add_retail()
        again=self.act('preview',ids=['o601'])
        self.assertEqual(again['binding'],parcel['binding'])
        self.assertEqual(again['tracking'],'SPX010001')
        self.assertEqual(again['orders'],parcel['orders'])
        self.assertTrue(self.send(again)['saved'])
        self.assertEqual([r['state'] for r in self.f.mine() if r['number']=='#1402'],['kept'])

    def test_paid_stack_combined_and_fee_checked(self):
        f=self.f
        key=f.paid()
        q=self.act()
        self.assertEqual(len(q['rows']),2)
        self.assertNotIn(sample.RECIPIENT['phone'],str(q))
        group=self.act('preview',ids=['s'+key])
        self.assertEqual(group['recipient'],sample.RECIPIENT)
        self.assertEqual(group['extraCount'],0)
        self.assertEqual(len(group['lines']),4)
        with self.assertRaisesRegex(Stop,'ship_busy'):f.action(OWNER,'acceptShip',id=key)
        f.fee_order['refunds']=[{}]
        with self.assertRaisesRegex(Stop,'review'):self.send(group,['s'+key])
        f.fee_order.pop('refunds')
        self.send(group,['s'+key])
        f.check_group(key,'sent',4)
        f.assert_scrubbed(key)

    def test_group_by_identity_recheck_and_atomicity(self):
        self.add('603','333')
        second=self.add('602')
        ids=['o601','o602']
        with self.assertRaisesRegex(Stop,'different_customer'):self.act('preview',ids=['o601','o603'])
        second['shipping_address']['phone']='0905111222'
        with self.assertRaisesRegex(Stop,'different_address'):self.act('preview',ids=ids)
        second['shipping_address']['phone']='0905111345'
        parcel=self.act('preview',ids=ids)
        self.assertEqual(len(parcel['orders']),3)
        self.now['shipping_address']['name']=second['shipping_address']['name']='Chi'
        with self.assertRaisesRegex(Stop,'changed'):self.send(parcel,ids)
        self.now['shipping_address']['name']=second['shipping_address']['name']='An'
        self.f.source['refunds']=[{'amount':100}]
        with self.assertRaises(Stop):self.send(parcel,ids)
        self.f.source.pop('refunds')
        with self.db.tx() as tx:self.assertEqual(tx.rows('SELECT * FROM scma_outbound'),[])
        self.assertTrue(self.send(parcel,ids)['saved'])
        with self.db.tx() as tx:self.assertEqual(len(tx.rows('SELECT * FROM scma_outbound')),2)

    def test_booking_cannot_authorize_another_order(self):
        parcel=self.act('preview',ids=['o601'])
        self.now.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',tracking_number='SPX010001')])
        with self.assertRaisesRegex(Stop,'wrong_tracking'):self.send(parcel,tracking='SPX1111')
        with self.assertRaisesRegex(Stop,'wrong_tracking'):self.act('release',ids=['o601'],binding=parcel['binding'],confirm='release')
        self.assertEqual(self.act('preview',ids=['o601'])['tracking'],'SPX010001')
        self.assertTrue(self.send(parcel)['saved'])
        self.add('604')
        other=self.act('preview',ids=['o604'])
        with self.assertRaisesRegex(Stop,'duplicate'):self.send(other,['o604'])

    def test_wrong_params_and_status(self):
        for ids in [None,[],['o601']*2,['o601',1],['o../abc'],['k'+self.f.kept[0]]]:
            with self.assertRaises(Stop):self.act('preview',ids=ids)
        self.now['financial_status']='pending'
        with self.assertRaises(Stop):self.act('preview',ids=['o601'])
        with self.assertRaises(Stop):self.act('queue',manager=True)
        with self.assertRaises(Stop):self.act('preview',ids=['o601'],recipient=sample.RECIPIENT)

    def test_ui_bundle_api(self):
        server=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_desk.install(server,KEY,self.f.engine,{})
        with TestClient(server.streamable_http_app()) as client:
            path='/scm/auction/shipping'
            req=dict(op='queue',proof=sign(STAFF))
            self.assertEqual(client.post(path,json=req).status_code,403)
            client.headers.update({'origin':HOST})
            self.assertEqual(client.post(path,json={'op':'queue'}).status_code,401)
            self.assertEqual(client.post(path,json=dict(op='queue',proof=sign(USER))).status_code,403)
            result=client.post(path,json=req)
            self.assertEqual(result.status_code,200)
            self.assertIn('no-store',result.headers['cache-control'])
            js=client.get(path+'.js')
            self.assertNotIn('__SHIPPING_CSS__',js.text)
            self.assertIn('export async function mount',js.text)
            self.assertNotIn('example.net',js.text)
            helper=zipfile.ZipFile(io.BytesIO(client.get(path+'-helper.zip').content))
            self.assertEqual(len(helper.namelist()),4)
            self.assertIsNone(helper.testzip())
