"""Signed SCM parcel to the real SPX client on a local HTTP transport and fake Sapo."""
import json
import os
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import httpx
import scm_spx_client as client
import scm_spx_direct as direct
import test_scm_sapo_ship_sync as fixture
from test_scm_spx_client import ENV
from test_scm_shipping import OWNER,STAFF,USER,KEY
from scm_identity import Stop


DEST=dict(street='Số 3 đường thử',ward='Phường thử',district='',province='Hà Nội')
SENDER=dict(DEST,name='SCM test',phone='0900000001',street='Kho thử',district='Huyện thử')
FORM=dict(recipient=dict(name='An sửa',phone='+84900000002',address=', '.join(x for x in DEST.values() if x)),
          location=DEST,grams=1250,dimensions=[22,14,10])


class Direct(TestCase):
    def setUp(self):
        self.c=fixture.Sync()
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)
        self.db=self.c.db
        self.pack=self.c.pack
        self.ship=self.c.case
        self.enterContext(patch.dict(os.environ,dict(ENV,SCM_SPX_MODE='live',SCM_SPX_SENDER=json.dumps(SENDER))))
        self.requests=[]
        self.creates=[]
        self.stale=False
        self.uncertain=False
        self.refused=False
        self.ctx=client.Client(transport=httpx.MockTransport(self.provider))
        self.enterContext(patch.object(client,'Client',return_value=self.ctx))

    def provider(self,req):
        body=json.loads(req.content)
        self.requests.append(req.url.path)
        path=req.url.path.split('/')[-1]
        response={}
        if path=='verify':response=dict(match_result=True)
        elif path=='list_voucher':response=dict(vouchers=[dict(voucher_code=k,voucher_name=k) for k in ('20P','FLAT16','INVALID')])
        elif path=='get_pickup_time':
            response=[dict(date='26-12-2026',pickup_time=1798329600,slots=[
                 dict(pickup_time_range_id=2,pickup_time_range='9h–16h')])]
        elif path=='batch_get_shipping_label':
            response={'awb_link':'https://spx.vn/sample-test.pdf'}
        elif path=='batch_search_order':
            self.assertEqual(body['order_id_list'],[self.pack])
            response=dict(orders=[dict(order_id=self.pack,tracking_no=fixture.CODE,status_code=1001)])
        elif path in ('batch_check_order','batch_create_order'):
            self.assertEqual(len(body['orders']),1)
            o=body['orders'][0]
            self.assertEqual(o['order_id'],self.pack)
            promo=o['fulfillment_info'].get('voucher_code','')
            cost={'':22000,'20P':17600,'FLAT16':16000}[promo] if promo!='INVALID' else 0
            if promo=='INVALID':
                return httpx.Response(200,json={'ret_code':1004})
            if path=='batch_create_order':
                self.creates.append(o)
                if self.uncertain:raise httpx.ReadTimeout('synthetic')
                if self.refused:return httpx.Response(200,json={'ret_code':1004})
            else:
                self.assertNotIn('deliver_name',o['deliver_info'])
                self.assertNotIn('deliver_phone',o['deliver_info'])
            response=dict(orders=[dict(order_id=self.pack,tracking_no=fixture.CODE,
                 estimated_shipping_fee=cost+int(self.stale))],fail_list=[])
        else:raise AssertionError(req.url.path)
        return httpx.Response(200,json={'ret_code':0,'data':response})

    def call(self,action,who=STAFF,**kw):
        return self.ship.act('directSPX',who,action=action,confirm=action,ids=self.c.ids,binding=self.pack,**kw)

    def data(self):
        q=self.call('quote',**FORM)
        self.assertEqual([i['total'] for i in q['offers']],[16000,17600,22000])
        self.assertEqual(q['unavailable'],1)
        self.assertEqual(q['offers'][0]['discount'],6000)
        return dict(FORM,offerId='FLAT16',total=16000,pickupId=q['pickup'][0]['id'],quoteId=q['quoteId'])

    def preview(self):
        return self.ship.act('preview',ids=self.c.ids)

    def test_one_create_two_full_receipts_no_second_shipping_fee(self):
        self.assertTrue(self.preview()['direct']['enabled'])
        d=self.data()
        result=self.call('book',**d)
        self.assertEqual(result['sync']['synced'],2)
        self.assertEqual(result['tracking'],fixture.CODE)
        self.assertEqual(self.call('book',**d),result)
        self.assertEqual(len(self.creates),1)
        self.assertEqual(len(self.c.posts),2)
        o=self.creates[0]
        self.assertEqual(o['fulfillment_info']['cod_collection'],0)
        self.assertEqual(o['fulfillment_info']['payment_role'],1)
        self.assertEqual(o['fulfillment_info']['voucher_code'],'FLAT16')
        self.assertEqual(o['deliver_info']['deliver_name'],'An sửa')
        self.assertEqual(o['deliver_info']['deliver_address_version'],2)
        self.assertEqual(o['sender_info']['sender_address_version'],0)
        self.assertEqual(o['parcel_info']['parcel_weight'],1.25)
        self.assertEqual(o['parcel_info']['parcel_item_quantity'],5)
        self.assertEqual(o['parcel_info']['express_insured_value'],820000)
        self.assertEqual(self.c.orders['601']['shipping_address']['name'],'An')
        p=self.preview()
        self.assertEqual(p['recipient']['name'],'An sửa')
        self.assertEqual(p['direct']['state'],'booked')
        self.assertEqual(p['tracking'],fixture.CODE)
        self.assertTrue(self.call('label')['labelUrl'].endswith('.pdf'))
        mine=self.c.f.signed(USER,'myStack')
        self.assertEqual(mine['parcels'][0]['tracking'],fixture.CODE)
        self.assertFalse(mine['parcels'][0]['sent'])
        self.assertFalse(self.c.f.signed('223','myStack').get('parcels'))
        self.assertNotIn('0900000002',json.dumps(mine))
        self.assertTrue(all(r['ship']['state']=='booked' for r in mine['rows']))
        with self.assertRaises(Stop):self.ship.send(p,ids=self.c.ids,tracking='SPXWRONG1')
        self.assertTrue(self.ship.send(p,ids=self.c.ids,tracking=fixture.CODE)['saved'])
        self.assertTrue(self.c.f.signed(USER,'myStack')['parcels'][0]['sent'])
        with self.db.tx() as tx:self.assertIsNone(direct.record(tx,self.pack)['details'])
        self.assertTrue(all(r['direct']['sync']['synced']==2 for r in self.ship.act()['rows']))

    def test_lost_result_recovers_only_through_lookup(self):
        d=self.data()
        self.uncertain=True
        with self.assertRaisesRegex(Stop,'spx_uncertain'):self.call('book',**d)
        p=self.preview()
        self.assertEqual(p['direct']['state'],'pending')
        self.assertNotIn('canResetSPX',p)
        with self.assertRaises(Stop):self.call('book',**d)
        with self.assertRaises(Stop):self.call('register',tracking=fixture.CODE)
        self.c.f.t+=901
        with self.assertRaises(Stop):self.ship.spx(p,'reset',OWNER,ids=self.c.ids)
        with self.assertRaises(Stop):self.ship.act('release',ids=self.c.ids,binding=self.pack,confirm='release')
        done=self.call('lookup')
        self.assertEqual(done['sync']['synced'],2)
        self.assertEqual(len(self.creates),1)
        self.assertEqual(self.preview()['tracking'],fixture.CODE)

    def pending(self):
        self.enterContext(patch.dict(os.environ,SAPO_API_SECRET=KEY))
        self.uncertain=True
        with self.assertRaisesRegex(Stop,'spx_uncertain'):self.call('book',**self.data())
        self.requests.clear()

    def probe(self,seconds=21):
        self.c.f.t+=seconds
        direct.recover(self.c.engine)

    def test_worker_recovers_one_existing_booking_queues_all_without_sending(self):
        self.pending()
        self.probe(0)
        self.assertFalse(self.requests)
        self.probe()
        self.probe()
        self.assertEqual([path.split('/')[-1] for path in self.requests],['batch_search_order'])
        self.assertEqual(len(self.creates),1)
        self.assertFalse(self.c.posts)
        preview=self.preview()
        self.assertEqual(preview['tracking'],fixture.CODE)
        self.assertEqual(preview['direct']['state'],'booked')
        self.assertEqual(preview['direct']['sync']['pending'],2)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT sent FROM scma_pack WHERE id=?',self.pack)['sent'])
            self.assertEqual({(r['oid'],r['tracking']) for r in tx.rows(
                'SELECT oid,tracking FROM scma_sapo_ship_sync WHERE pack=?',self.pack)},
                {('601',fixture.CODE),('501',fixture.CODE)})

    def test_worker_requires_original_staff_signature_and_explicit_submission(self):
        self.pending()
        for key in ('','wrong'):
            with patch.dict(os.environ,SAPO_API_SECRET=key):self.probe()
        with patch('scm_shipping._staff',return_value=False):self.probe()
        with patch.dict(self.ship.now,financial_status='pending'):self.probe()
        with self.db.tx() as tx:
            tx.do("DELETE FROM scma_pack_event WHERE pack=? AND action='spx_submit'",self.pack)
        self.probe()
        self.assertFalse(self.requests)
        self.assertFalse(self.c.posts)
        self.assertEqual(self.preview()['direct']['state'],'pending')

    def test_worker_missing_cancelled_or_mismatched_label_backs_off_without_retrying_create(self):
        self.pending()
        result=dict(order_id=self.pack,tracking_no=fixture.CODE,status_code='1001')
        replies=[None,dict(result,tracking_no=''),dict(result,order_id='wrong'),
                 dict(result,status_code='7001'),dict(result,status_code=None),httpx.ReadTimeout('offline')]
        with patch.object(type(self.ctx),'lookup',side_effect=replies) as lookup:
            for index in range(len(replies)):
                self.probe()
                self.probe(0)
                self.assertEqual(lookup.call_count,index+1)
        self.assertFalse(self.requests)
        self.assertFalse(self.c.posts)
        self.assertEqual(self.preview()['direct']['state'],'pending')
        self.probe(150)
        self.assertFalse(self.requests)
        self.probe(86400)
        self.assertFalse(self.requests)
        self.assertEqual(len(self.creates),1)

    def test_worker_rechecks_lock_after_lookup(self):
        self.pending()
        def release(key):
            with self.db.tx() as tx:
                tx.do('DELETE FROM scma_spx_lock WHERE pack=?',key)
            return dict(order_id=key,tracking_no=fixture.CODE,status_code='1001')
        with patch.object(type(self.ctx),'lookup',side_effect=release) as lookup:self.probe()
        lookup.assert_called_once_with(self.pack)
        self.assertFalse(self.c.posts)
        with self.db.tx() as tx:
            self.assertEqual(direct.record(tx,self.pack)['state'],'pending')
            self.assertFalse(tx.rows('SELECT * FROM scma_sapo_ship_sync'))

    def test_definitive_negative_allows_new_quote_only(self):
        d=self.data()
        self.refused=True
        with self.assertRaisesRegex(Stop,'spx_rejected'):self.call('book',**d)
        self.assertEqual(self.preview()['direct']['state'],'draft')
        with self.assertRaises(Stop):self.call('book',**d)
        self.assertFalse(self.c.posts)

    def test_sealed_recipient_rate_and_operator(self):
        d=self.data()
        for change in (dict(grams=1100),dict(dimensions=[1,2,3]),dict(total=16001),
                       dict(offerId='20P'),dict(pickupId='00'),dict(location=dict(DEST,ward='Khác')),
                       dict(recipient=dict(FORM['recipient'],name='Khác')),dict(cod=5000)):
            with self.assertRaises(Stop):self.call('book',**dict(d,**change))
        with self.assertRaises(Stop):self.call('book',OWNER,**d)
        self.stale=True
        with self.assertRaisesRegex(Stop,'spx_quote_expired'):self.call('book',**d)
        self.stale=False
        self.c.f.t+=181
        with self.assertRaisesRegex(Stop,'spx_quote_expired'):self.call('book',**d)
        self.assertFalse(self.creates)
        self.assertFalse(self.c.posts)

    def test_no_secrets_or_test_booking_in_live_order_form(self):
        self.assertNotIn('spxSetup',self.ship.act())
        owner=self.ship.act(who=OWNER)
        self.assertTrue(owner['spxSetup']['configured'])
        for value in (ENV['SCM_SPX_USER_SECRET'],ENV['SCM_SPX_APP_SECRET'],SENDER['phone']):
            self.assertNotIn(value,json.dumps(owner))
        with self.assertRaises(Stop):
            self.ship.act('directSPX',action='verify',confirm='verify')
        ok=self.ship.act('directSPX',OWNER,action='verify',confirm='verify')
        self.assertTrue(ok['ok'])
        self.assertEqual(ok['voucherCount'],3)
        self.ctx._mode='test'
        self.assertFalse(self.preview()['direct']['enabled'])
        with self.assertRaisesRegex(Stop,'spx_disconnected'):self.call('quote',**FORM)
        self.assertFalse(self.creates)

    def test_no_quote_for_unpaid_invalid_custody_or_modified_checkout(self):
        for diff in ({'financial_status':'pending'},{'refunds':[{}]},{'total_price':1}):
            with patch.dict(self.ship.now,diff),self.assertRaises(Stop):self.call('quote',**FORM)
        self.assertFalse(self.requests)
        self.assertFalse(self.c.posts)

    def test_weight_fallback_must_match_every_variant(self):
        order=dict(line_items=[dict(product_id=2,variant_id=92,quantity=2),dict(grams=10,quantity=3)])
        out=dict(direct={'state':'draft'},goodsValue=12345,weightGrams=None)
        for vid in [93,92]:
            with patch.object(direct.feed,'_batch',return_value={'2':dict(variants=[dict(id=vid,weight=.125,weight_unit='kg')])}):
                direct.enrich_weight(self.c.api,[order],out)
            self.assertEqual(out['weightGrams'],None if vid==93 else 280)
        self.assertEqual(out['direct']['gramsSource'],'catalog')

    def test_manual_edited_address_does_not_use_spx_or_change_original(self):
        with patch.dict(os.environ,SCM_SPX_SENDER=''):
            self.assertFalse(self.preview()['direct']['enabled'])
            result=self.call('register',tracking=fixture.CODE,recipient=FORM['recipient'],grams=1350)
            self.assertEqual(result['sync']['synced'],2)
            self.assertEqual(self.preview()['recipient']['name'],'An sửa')
            self.assertEqual(self.preview()['weightGrams'],1350)
            self.assertEqual(self.c.orders['601']['shipping_address']['name'],'An')
            self.assertFalse(self.requests)
            self.assertTrue(self.ship.send(self.preview(),ids=self.c.ids,tracking=fixture.CODE)['saved'])
