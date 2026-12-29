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
