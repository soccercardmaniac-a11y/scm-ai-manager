"""Signed warehouse API against temporary ledgers and a simulated Sapo catalog only."""
from collections import OrderedDict
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import scm_identity as auth
import scm_offer_policy as policy
import scm_partner
import test_scm_slab_relist as fixture
from test_scm_partner import KEY,sign

OWNER,PARTNER=fixture.OWNER,fixture.PARTNER
OTHER='333'


class Catalog:
    def __init__(self):
        self.writes=[]
        self.products=[]
        self.images=[]
        self.collects=[]
        self.timeout=None

    def client(self):
        return nullcontext(self)

    def read(self,c,path,**params):
        if path=='products/70.json':return dict(product=deepcopy(self.products[0]))
        if path=='products/70/images.json':return dict(images=deepcopy(self.images))
        if params['page']>1:return {path.split('.')[0]:[]}
        if path=='custom_collections.json':return dict(custom_collections=[dict(id=22,alias='single-cards')])
        if path=='products.json':return dict(products=deepcopy(self.products))
        if path=='collects.json':return dict(collects=deepcopy(self.collects))
        raise AssertionError(path)

    def request(self,method,url,json):
        path=url.removeprefix(auth.ADMIN)
        self.writes.append((method,path,deepcopy(json)))
        if (method,path)==('POST','products.json'):
            assert not self.products
            p=deepcopy(json['product'])
            assert p['published_on'] is None
            p['id']=70
            p['variants'][0].update(id=71,product_id=70)
            self.products.append(p)
            result=dict(product=p)
        elif (method,path)==('POST','products/70/images.json'):
            img=json['image']
            assert img['attachment'] and not self.images
            photo=dict(id=72,position=img['position'],product_id=70,src='https://cdn.test/'+img['filename'])
            self.images.append(photo)
            result=dict(image=photo)
        elif (method,path)==('POST','collects.json'):
            assert not self.collects and json['collect']==dict(product_id=70,collection_id=22)
            self.collects.append(dict(json['collect'],id=73))
            result=dict(collect=self.collects[0])
        elif (method,path)==('PUT','products/70.json'):
            changes=json['product']
            assert set(changes)=={'id','published_on'} and changes['id']==70
            self.products[0].update(changes)
            result=dict(product=self.products[0])
        else:raise AssertionError(path)
        if self.timeout==path:
            self.timeout=None
            raise TimeoutError('response lost')
        return SimpleNamespace(raise_for_status=lambda:None,json=lambda:deepcopy(result))


class PartnerDrafts(TestCase):
    def setUp(self):
        self.enterContext(patch.object(auth,'_rates',OrderedDict()))
        self.enterContext(patch('scm_partner_catalog.time.sleep'))
        self.case=fixture.TestSlabDrafts()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.db=self.case.db
        self.engine=self.case.engine
        self.api=self.engine.provider=Catalog()
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,name,active) VALUES(?,'Other',1)",OTHER)
            tx.do("INSERT INTO scma_partner_single(cid) VALUES(?)",OTHER)
        self.lots=[self.case.sale(),self.case.sale()]
        self.case.submit(self.case.request())
        self.rows=self.call('view')['drafts']

    def call(self,op,actor=PARTNER,**args):
        if op not in ('view','catalogFor'):args.setdefault('confirm',op)
        return scm_partner.handle(KEY,self.engine,self.engine.info,
                                  dict(op=op,proof=sign(actor),**args))

    def prices(self):
        return [dict(id=d['id'],version=d['version'],price=70000+n*5000,allowOffers=bool(n))
                for n,d in enumerate(self.rows)]

    def priced(self,offers=True):
        self.call('saveDraftPrices',rows=[dict(self.prices()[0],allowOffers=offers)])
        row=self.call('view')['drafts'][0]
        return dict(id=row['id'],version=row['version'])

    def test_scope_and_unpriced_items(self):
        self.assertEqual(len(self.rows),2)
        self.assertTrue(all(d['price'] is None and d['allowOffers'] and d['photo'] and not d['locked']
                            for d in self.rows))
        self.assertEqual(self.rows,self.call('catalogFor',OWNER,id=PARTNER)['drafts'])
        self.assertEqual(self.call('view',OTHER)['drafts'],[])
        for who in [OTHER,OWNER,'666','777','999']:
            with self.assertRaises(auth.Stop):self.call('saveDraftPrices',who,rows=self.prices())
            with self.assertRaises(auth.Stop):
                self.call('showDraft',who,id=self.rows[0]['id'],version=self.rows[0]['version'])
        with self.assertRaises(auth.Stop):
            self.call('showDraft',id=self.rows[0]['id'],version=self.rows[0]['version'])
        with self.assertRaises(auth.Stop):self.call('saveDraftPrices',rows=self.prices(),partnerId=OTHER)
        with self.assertRaises(auth.Stop):self.call('saveDraftPrices',rows=self.prices(),confirm='save')
        self.assertEqual(self.rows,self.call('view')['drafts'])
        self.assertFalse(self.api.writes)

    def test_bulk_is_private_atomic_and_versioned(self):
        a,b=self.prices()
        for bad in [dict(price=0),dict(price=True),dict(price='7000'),dict(price=10**9+1),
                    dict(version=999),dict(allowOffers=1),dict(id='foreign'),dict(name='injected')]:
            with self.assertRaises(auth.Stop):self.call('saveDraftPrices',rows=[a,dict(b,**bad)])
        for bad in [[],[a]*101,[a,dict(a,version=a['version']+1)]]:
            with self.assertRaises(auth.Stop):self.call('saveDraftPrices',rows=bad)
        self.assertEqual(self.rows,self.call('view')['drafts'])
        self.assertEqual(self.call('saveDraftPrices',rows=[a,b]),dict(saved=True,count=2))
        with self.assertRaises(auth.Stop):self.call('saveDraftPrices',rows=[a,b])
        fresh=self.call('view')
        self.assertEqual([(r['price'],r['allowOffers']) for r in fresh['drafts']],[(70000,False),(75000,True)])
        self.assertFalse(fresh['products'])
        self.assertFalse(self.api.writes)

    def test_sale_rechecked_before_sapo_publication(self):
        args=self.priced()
        with self.assertRaises(auth.Stop):self.call('showDraft',**dict(args,version=args['version']-1))
        with self.assertRaises(auth.Stop):self.call('showDraft',OTHER,**args)
        with self.assertRaises(auth.Stop):self.call('showDraft',**args,price=1000)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sale SET price=12000 WHERE lot=?",self.lots[0])
        with self.assertRaisesRegex(auth.Stop,'review'):self.call('showDraft',**args)
        self.assertFalse(self.api.writes)

    def test_one_product_with_image_and_selected_offer_preference_even_if_post_times_out(self):
        args=self.priced(False)
        self.api.timeout='products.json'
        with self.assertRaisesRegex(auth.Stop,'service'):self.call('showDraft',**args)
        self.assertTrue(self.call('view')['drafts'][0]['locked'])
        with self.assertRaises(auth.Stop):self.call('saveDraftPrices',rows=[dict(args,price=1000,allowOffers=True)])
        result=self.call('showDraft',**args)
        self.assertEqual(result,dict(saved=True,published=True,id='70'))
        self.assertEqual(result,self.call('showDraft',**args))
        self.assertEqual([r[1] for r in self.api.writes],
                         ['products.json','products/70/images.json','collects.json','products/70.json'])
        p=self.api.products[0]
        self.assertTrue(p['published_on'])
        self.assertEqual(p['name'],self.rows[0]['name'])
        self.assertEqual([(v['inventory_quantity'],v['price']) for v in p['variants']],[(1,70000)])
        self.assertEqual(self.call('view')['drafts'],self.rows[1:])
        item=self.call('view')['products'][0]
        self.assertTrue(item['visible'])
        self.assertFalse(item['allowOffers'])
        self.assertFalse(policy.availability(self.db,'70'))

    def test_hide_reveal_and_retry_never_reset_stock_or_price(self):
        args=self.priced()
        self.call('showDraft',**args)
        self.assertTrue(policy.availability(self.db,'70'))
        visibility=lambda flag:self.call('setVisibility',id='70',visible=flag)
        for who in [OTHER,OWNER,'666','777','999']:
            with self.assertRaises(auth.Stop):self.call('setVisibility',who,id='70',visible=False)
        with self.assertRaises(auth.Stop):visibility(0)
        self.api.writes.clear()
        original=deepcopy(self.api.products[0]['variants'])
        self.api.timeout='products/70.json'
        with self.assertRaisesRegex(auth.Stop,'service'):visibility(False)
        self.assertFalse(policy.availability(self.db,'70'))
        self.assertEqual(visibility(False),dict(saved=True,visible=False))
        hidden=self.call('view')['products'][0]
        self.assertFalse(hidden['visible'])
        self.assertIsNone(hidden['url'])
        self.assertEqual(visibility(True),dict(saved=True,visible=True))
        self.assertTrue(policy.availability(self.db,'70'))
        self.assertTrue(self.call('view')['products'][0]['visible'])
        self.assertEqual(len(self.api.writes),2)
        self.assertEqual(self.api.products[0]['variants'],original)

    def test_refuse_hiding_active_negotiation_and_revealing_changed_or_sold_item(self):
        self.call('showDraft',**self.priced())
        self.api.writes.clear()
        now=self.db.now()
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_buy_offer(id,cid,product,variant,title,option,url,image,
                   listed,price,state,side,rev,created,updated,expires) VALUES
                   ('a','999','70','71','Slab','','','',70000,65000,'accepted','buyer',1,?,?,?)""",now,now,now+1000)
        with self.assertRaisesRegex(auth.Stop,'active_offer'):self.call('setVisibility',id='70',visible=False)
        self.assertFalse(self.api.writes)
        with self.db.tx() as tx:tx.do("UPDATE scma_buy_offer SET state='withdrawn'")
        self.call('setVisibility',id='70',visible=False)
        variant=self.api.products[0]['variants'][0]
        for key,value in [('inventory_quantity',0),('price',1),('sku','foreign')]:
            with patch.dict(variant,{key:value}):
                with self.assertRaises(auth.Stop):self.call('setVisibility',id='70',visible=True)
        self.assertEqual(len(self.api.writes),1)
        self.assertFalse(self.api.products[0]['published_on'])
