"""Isolated access, persistence, race and public visibility checks for Buy Now switches."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_offers as offers
import scm_offer_policy as policy
import scm_partner as partner
import test_scm_offers as base
from scm_identity import HOST,Stop
from test_scm_partner import sign

OWNER=base.OWNER


class Policy(unittest.TestCase):
    setUp=base.Offers.setUp
    call=base.Offers.call
    new=base.Offers.new

    def save(self,target,value,rev):
        return self.call(OWNER,'configure',product=target,enabled=value,rev=rev)

    def attach_seller(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES('44','a','abc','def','92','Toploader',35000,?,'published',?)""",
                     self.t-120,json.dumps({'88':'SCM-SP-1'}))
        self.v['sku']='SCM-SP-1'

    def test_defaults_per_product_pause_preserved_on_shop_resume(self):
        self.assertTrue(policy.availability(self.db,'92'))
        self.assertEqual(self.call(OWNER,'settings',q='92')['rev'],0)
        r=self.save('92',False,0)
        self.assertFalse(policy.availability(self.db,'92'))
        self.assertTrue(policy.availability(self.db,'93'))
        with self.assertRaises(Stop) as err:self.new()
        self.assertEqual(err.exception.reason,'disabled')
        with self.assertRaises(Stop):self.save('all',False,0)
        r=self.save('all',False,r['rev'])
        self.assertFalse(policy.availability(self.db,'93'))
        r=self.save('all',True,r['rev'])
        self.assertTrue(policy.availability(self.db,'93'))
        self.assertFalse(policy.availability(self.db,'92'))
        self.save('92',True,r['rev'])
        self.assertEqual(self.new()['state'],'pending')
        self.assertEqual(self.api.posts,[])

    def test_single_scope_from_catalog_and_live_product(self):
        products=[dict(self.api.product,id=pid,**values) for pid,values in (
            (92,{}),(93,dict(product_type='Thẻ lẻ')),(94,dict(tags='Pre-order, single-cards')),
            (95,dict(product_type='Box',tags='football-cards')),
            (96,dict(variants=[dict(self.v,sku='SCM-M4-0001')])),
            (97,dict(variants=[dict(self.v,sku='SCM-R7-0001')])))]
        def read(c,path,**kw):
            kind=path.split('.')[0]
            rows={'custom_collections':[dict(id=12,alias='single-cards')],
                  'collects':[dict(id=22,collection_id=12,product_id=92)],
                  'products':products}[kind]
            return {kind:rows if kw['page']==1 else []}
        with patch.object(self.api,'read',side_effect=read):
            policy.refresh_catalog(self.engine)
        self.assertEqual(self.db.offer_non_singles,{'95'})
        self.assertEqual(self.db.offer_singles,{'92','93','94','96','97'})
        self.assertTrue(policy.availability(self.db,'95'))
        for pid in ('92','93','94','96','97','98'):
            self.assertFalse(policy.availability(self.db,pid))
        with patch.object(self.api,'read',side_effect=TimeoutError),self.assertRaises(TimeoutError):
            policy.refresh_catalog(self.engine)
        self.assertTrue(policy.availability(self.db,'95'))
        with self.assertRaisesRegex(Stop,'disabled'):self.new()
        with self.assertRaisesRegex(Stop,'disabled'):self.call(self.actor,'eligibility',product='92')
        item=self.call(OWNER,'settings',q='92')['products'][0]
        self.assertTrue(item['intakeLocked'])
        self.assertFalse(item['enabled'])
        with self.assertRaisesRegex(Stop,'disabled'):self.save('92',True,0)
        # A listing reclassified since the last successful scan is checked again.
        self.db.offer_non_singles=frozenset({'92'})
        self.api.product.update(product_type='Thẻ lẻ')
        with self.assertRaisesRegex(Stop,'disabled'):self.new()
        self.assertEqual(self.call(OWNER,'inbox')['items'],[])
        self.assertFalse(self.api.posts)

    def test_exact_three_only_and_master_pause_still_applies(self):
        self.db.offer_non_singles=frozenset()
        self.api.product.update(product_type='Thẻ lẻ',name='Cancelo',tags='single-cards')
        for i,pid in enumerate(('101564742','101564743','101564744')):
            product=dict(self.api.product,id=int(pid),variants=[dict(self.v,id=100+i,product_id=int(pid))])
            self.assertTrue(policy.availability(self.db,pid))
            with patch.object(self.api,'read',return_value={'product':product}):
                offer=self.call(self.actor,'create',product=pid,variant=str(100+i),price=15000)
                self.assertEqual(offer['offer']['state'],'pending')
                self.assertFalse(self.call(OWNER,'settings',q=pid)['products'][0]['intakeLocked'])
        with self.assertRaisesRegex(Stop,'disabled'):self.new()
        self.save('all',False,0)
        self.assertFalse(policy.availability(self.db,'101564742'))
        self.assertFalse(self.api.posts)

    def test_partner_single_keeps_warehouse_policy_even_without_catalog(self):
        self.attach_seller()
        self.db.offer_non_singles=frozenset()
        self.api.product.update(product_type='Thẻ lẻ',tags='single-cards')
        self.assertTrue(policy.availability(self.db,'92'))
        self.assertEqual(self.new()['state'],'pending')
        with self.db.tx() as tx:policy.set_seller(tx,'44',False,'44',self.t)
        self.assertFalse(policy.availability(self.db,'92'))
        with self.assertRaisesRegex(Stop,'disabled'):self.new(self.alt)

    def test_cutoff_does_not_cancel_progress_or_checkout(self):
        row=self.new()
        self.db.offer_non_singles=frozenset()
        self.api.product.update(product_type='Thẻ lẻ')
        with self.assertRaisesRegex(Stop,'disabled'):self.new(self.alt)
        agreed=self.call(OWNER,'accept',row)['offer']
        with patch.object(offers.codes,'issue',return_value='445'):
            self.assertIn('coupon',self.call(self.actor,'pay',agreed))

    def test_seller_pause_scope_is_retained_when_owner_edits_product(self):
        self.attach_seller()
        settings=self.call(OWNER,'settings',q='92')
        partner.handle(base.KEY,self.engine,self.info,dict(op='setWarehouseOffers',enabled=False,
                       confirm='setWarehouseOffers',version=0,proof=sign('44')))
        with self.assertRaises(Stop):self.save('92',False,settings['rev'])
        settings=self.call(OWNER,'settings',q='92')
        self.assertTrue(settings['products'][0]['sellerPaused'])
        self.assertTrue(settings['products'][0]['enabled'])
        self.assertFalse(policy.availability(self.db,'92'))
        self.assertTrue(policy.availability(self.db,'93'))
        with self.assertRaises(Stop):self.new()
        self.save('92',False,settings['rev'])
        with self.db.tx() as tx:policy.set_seller(tx,'44',True,'44',self.t)
        self.assertFalse(policy.availability(self.db,'92'))
        self.assertFalse(self.call(OWNER,'settings',q='92')['products'][0]['enabled'])

    def test_member_cannot_change_or_read_shop_policy(self):
        for args in [dict(op='settings'),dict(op='configure',enabled=False,rev=0,product='all')]:
            with self.assertRaises(Stop) as err:self.call(self.actor,**args)
            self.assertEqual(err.exception.status,403)
        for value in (1,None,'false',[True]):
            with self.assertRaises(Stop):self.save('all',value,0)
        with self.assertRaises(Stop):self.save('all',False,False)
        with self.assertRaises(Stop):self.call(OWNER,'settings',q='x'*81)
        with self.assertRaises(Stop):self.call(OWNER,'settings',page=False)
        with self.assertRaises(Stop):self.call(OWNER,'configure',enabled=False,rev=0,product='all',cid='44')
        self.assertTrue(policy.availability(self.db,'92'))

    def test_switch_during_price_read_wins_over_create(self):
        lookup=offers._listing
        def intervene(*args):
            result=lookup(*args)
            self.save('all',False,0)
            return result
        with patch.object(offers,'_listing',side_effect=intervene), self.assertRaises(Stop) as e:
            self.new()
        self.assertEqual(e.exception.reason,'disabled')
        self.assertEqual(self.call(OWNER,'inbox')['items'],[])

    def test_earlier_conversation_payment_and_counter_survive_pause(self):
        pending=self.new()
        self.save('92',False,0)
        counter=self.call(OWNER,'counter',pending,price=30000)['offer']
        row=self.call(self.actor,'accept',counter)['offer']
        self.assertEqual(row['expires'],self.t+12*3600)
        self.save('all',False,1)
        with patch.object(offers.codes,'issue',return_value='445'):
            result=self.call(self.actor,'pay',row)
        self.assertIn('coupon',result)
        with self.assertRaises(Stop):self.new(self.alt)

    def test_owner_catalog_query_keeps_auction_payment_and_private_role_out(self):
        item=deepcopy(self.api.product)
        item.update(name='Thẻ lẻ Đội tuyển')
        hidden=dict(item,name='Thanh toán phiên đấu giá')
        with patch.object(self.api,'read',return_value=dict(products=[item,hidden])):
            data=self.call(OWNER,'settings',q='the le doi',page=1)
            self.assertEqual([i['product'] for i in data['products']],['92'])
            self.assertEqual(data['products'][0]['stock'],1)
            self.assertFalse(data['more'])
        self.v['sku']='SCM-WIN-ABC'
        self.assertFalse(self.call(OWNER,'settings',q='92')['products'])
        with self.assertRaises(Stop):self.save('92',False,0)
        self.v.update(sku='REGULAR',inventory_quantity=0)
        self.assertEqual(self.call(OWNER,'settings',q='92')['products'][0]['stock'],0)
        self.save('92',False,0)

    def test_fixed_price_message_only_for_confirmed_unavailable_singles(self):
        server=FastMCP('card-pricing',stateless_http=True,json_response=True)
        offers.install(server,base.KEY,self.engine)
        self.db.offer_non_singles=frozenset()
        self.db.offer_singles=frozenset({'92','101564742'})
        with TestClient(server.streamable_http_app()) as client:
            path='/scm/offers/availability?product='
            self.assertEqual(client.get(path+'92').json(),{'enabled':False,'fixedCard':True})
            self.assertEqual(client.get(path+'101564742').json(),{'enabled':True})
            self.assertEqual(client.get(path+'97').json(),{'enabled':False})
            self.assertEqual(client.get(path+'92&product=92').json(),{'enabled':False})
            with patch('scm_desk.ready',return_value=False):
                self.assertEqual(client.get(path+'92').json(),{'enabled':False})
            self.attach_seller()
            self.assertEqual(client.get(path+'92').json(),{'enabled':True})

    def test_public_read_only_flag_does_not_reveal_seller_or_change_preferences(self):
        self.attach_seller()
        server=FastMCP('switches',stateless_http=True,json_response=True)
        offers.install(server,base.KEY,self.engine)
        path='/scm/offers/availability?product=92'
        with TestClient(server.streamable_http_app()) as client:
            resp=client.get(path,headers={'Origin':HOST})
            self.assertEqual(resp.json(),{'enabled':True})
            self.assertIn('no-store',resp.headers['Cache-Control'])
            self.assertEqual(resp.headers['Access-Control-Allow-Origin'],HOST)
            self.assertFalse(client.get(path+'&product=93').json()['enabled'])
            self.assertEqual(client.post(path,json={'enabled':False}).status_code,405)
            self.assertEqual(client.options(path).status_code,204)
            self.save('92',False,0)
            self.assertEqual(client.get(path).json(),{'enabled':False})
            self.assertNotIn('44',client.get(path).text)
