"""Local Sapo simulator only. No credentials, network traffic or real product writes."""
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
import uuid

import scm_partner_catalog as catalog
from scm_identity import Stop, ADMIN, HOST
import test_scm_desk as fixture
from test_scm_desk import PHOTO


class Sapo:
    def __init__(self):
        self.products={1:dict(id=1,name='Hàng cũ SCM',alias='hang-cu',published_on='2025-01-01')}
        self.collections=[dict(id=81,alias='accessories'),dict(id=82,alias='toploaders')]
        self.images={}
        self.collects=[]
        self.requests=[]
        self.interrupt=None
        self.before=None
        self.after=None

    @contextmanager
    def client(self):
        yield self

    def read(self,c,path,**args):
        if path=='products.json':
            result={'products':list(self.products.values())}
        elif path=='custom_collections.json':
            result={'custom_collections':self.collections}
        elif path=='collects.json':
            result={'collects':self.collects}
        elif path.endswith('/images.json'):
            result={'images':self.images[int(path.split('/')[1])]}
        else:
            result={'product':self.products[int(path.split('/')[1].split('.')[0])]}
        if args.get('page',1)>1:return {k:[] for k in result}
        return deepcopy(result)

    def request(self,method,url,json):
        if not url.startswith(ADMIN):raise RuntimeError('unexpected host')
        path=url[len(ADMIN):]
        if self.before:self.before(path)
        self.requests.append((method,path))
        if path=='products.json':
            pid=max(self.products)+1
            product=deepcopy(json['product'])
            product['id']=pid
            for index,v in enumerate(product['variants']):v['id']=pid*100+index
            self.products[pid]=product
            self.images[pid]=[]
            out={'product':product}
        elif path=='collects.json':
            item=dict(json['collect'],id=len(self.collects)+1)
            self.collects.append(item)
            out={'collect':item}
        elif path.endswith('/images.json'):
            pid=int(path.split('/')[1])
            img=json['image']
            self.images[pid].append(dict(id=500+img['position'],src='https://cdn.test/'+img['filename']+'?v=1',position=img['position']))
            out=dict(image=dict(id=self.images[pid][-1]['id']))
        else:
            product=json['product']
            self.products[product['id']].update(product)
            out={'product':self.products[product['id']]}
        if self.after:self.after(path)
        if self.interrupt==path:
            self.interrupt=None
            raise TimeoutError()
        return SimpleNamespace(json=lambda:out,raise_for_status=lambda:None)


class Catalog(TestCase):
    def setUp(self):
        fixture.Desk.setUp(self)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_partner(cid,active) VALUES(?,1)','18')
            tx.do('INSERT INTO scma_partner(cid,active) VALUES(?,1)','19')
        self.api=self.engine.provider=Sapo()
        mock=patch.object(catalog.time,'sleep',lambda _:None)
        mock.start()
        self.addCleanup(mock.stop)
        self.input=dict(key=str(uuid.uuid4()),name='Toploader SCM mới',description='<b>Mới</b>\nBịch 25 cái',
                        category='toploaders',price=35000,compare=50000,grams=140,photos=[PHOTO],
                        variants=[dict(label='Trắng trong',stock=215),dict(label='Xanh trong',stock=381)])

    def create(self,cid='18',**changes):
        return catalog.create(self.engine,cid,dict(self.input,**changes))

    def setup_singles(self):
        self.api.collections.extend([dict(id=91,alias='single-cards'),dict(id=92,alias='football-cards'),
                                     dict(id=93,alias='numbered'),dict(id=94,alias='base-insert',published_on=None)])
        with self.db.tx() as tx:
            for cid in ('25','26'):
                tx.do('INSERT INTO scma_partner(cid,active) VALUES(?,1)',cid)
                tx.do('INSERT INTO scma_partner_single(cid) VALUES(?)',cid)
        self.input.update(name='Thẻ Yamal 2025',description='Tình trạng như hình',category='football-cards',
                          variants=[dict(stock=1)],price=12000,grams=25,compare=0,stockCode='A1')

    def test_independent_sellers_same_card_name_and_key(self):
        self.setup_singles()
        first=self.create('25')
        preserved=deepcopy(self.api.products[2])
        second=self.create('26',price=15500)
        self.assertEqual(self.api.products[2],preserved)
        self.assertEqual(self.create('26',price=15500),second)
        self.assertNotEqual(first['url'],second['url'])
        self.assertNotEqual(self.api.products[2]['variants'][0]['sku'],self.api.products[3]['variants'][0]['sku'])
        for cid,answer,price in [('25',first,12000),('26',second,15500)]:
            pid=int(answer['id'])
            p=self.api.products[pid]
            self.assertRegex(answer['url'],r'/scm-single-[0-9a-f]{20}$')
            self.assertEqual(answer['url'],HOST+'/'+p['alias'])
            self.assertEqual(p['product_type'],'Thẻ lẻ')
            self.assertEqual(p['vendor'],'SCM Hobby Store')
            self.assertIn('scm-single',p['tags'].split(', '))
            self.assertNotIn('partner',p['tags'])
            self.assertNotIn('supplies',str(p).lower())
            self.assertIn(catalog.SINGLE_NOTICE,p['content'])
            self.assertNotRegex(p['content'],r'(?i)doi-tac|uy-tin|giao riêng|đối tác')
            variant=p['variants'][0]
            self.assertRegex(variant['sku'],r'^SCM-SI-[0-9A-F]{20}-1$')
            self.assertEqual((variant['inventory_quantity'],variant['price']),(1,price))
            self.assertEqual({c['collection_id'] for c in self.api.collects if c['product_id']==pid},{91,92})
            with self.db.tx() as tx:
                self.assertEqual(catalog.list_products(tx,cid),[dict(id=str(pid),name=p['name'],price=price,
                                                                     stage='published',url=answer['url'],stockCode='A1',
                                                                     photo='',visible=True,visibilityPending=False,
                                                                     allowOffers=True,offerVersion=0)])
                self.assertEqual(catalog.list_products(tx,'18'),[])
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25',key=str(uuid.uuid4()))
        self.assertEqual(len(self.api.products),3)

    def test_retail_scope_and_unavailable_collections_fail_closed(self):
        self.setup_singles()
        for alias in catalog.SINGLE_CATEGORIES:
            self.assertRaisesRegex(Stop,'invalid',self.create,'18',category=alias)
        for alias in (*catalog.CATEGORIES,'box-pack','scm-original-products','sale','auto'):
            self.assertRaisesRegex(Stop,'invalid',self.create,'25',category=alias)
        for field in (dict(kind='supplies'),dict(cid='26'),dict(pid=1),dict(tags='scm-partner-supplies'),
                      dict(collection_id=81),dict(alias='fake'),dict(sku='SCM-SP-other')):
            self.assertRaisesRegex(Stop,'invalid',catalog.create,self.engine,'25',dict(self.input,**field))
        status=catalog.preflight(self.api)
        self.assertEqual(status['available'],['accessories','toploaders'])
        self.assertEqual(status['singles'],['single-cards','football-cards','numbered'])
        self.assertRaisesRegex(Stop,'review',self.create,'25',key=str(uuid.uuid4()),category='base-insert')
        self.api.collections.append(dict(id=95,alias='single-cards'))
        self.assertEqual(catalog.preflight(self.api)['singles'],[])
        self.assertRaisesRegex(Stop,'review',self.create,'25')
        self.assertEqual(self.api.requests,[])

    def test_single_retry_binds_original_role_after_remote_write(self):
        self.setup_singles()
        def switch(path):
            if path=='products.json':
                with self.db.tx() as tx:tx.do("DELETE FROM scma_partner_single WHERE cid='25'")
        self.api.after=switch
        self.assertRaisesRegex(Stop,'forbidden',self.create,'25')
        self.assertEqual(self.api.requests,[('POST','products.json')])
        self.assertIsNone(self.api.products[2]['published_on'])
        request=dict(self.input,category='accessories')
        del request['stockCode']
        self.assertRaisesRegex(Stop,'forbidden',catalog.create,self.engine,'25',request)
        with self.db.tx() as tx:tx.do("INSERT INTO scma_partner_single(cid) VALUES('25')")
        self.api.interrupt='products/2/images.json'
        self.assertRaisesRegex(Stop,'image_pending',self.create,'25')
        self.assertTrue(self.create('25')['published'])
        self.assertEqual(len(self.api.requests),5)
        self.assertEqual(len(self.api.images[2]),1)

    def test_singles_work_independently_of_supplies(self):
        self.setup_singles()
        self.api.collections=[dict(id=91,alias='single-cards')]
        self.assertEqual(catalog.preflight(self.api)['singles'],['single-cards'])
        self.input.pop('category')
        self.assertTrue(self.create('25')['published'])
        self.assertEqual([c['collection_id'] for c in self.api.collects],[91])

    def test_create_publish_multivariant_images_and_existing_stock_untouched(self):
        original=deepcopy(self.api.products[1])
        self.api.before=lambda path:self.assertIsNone(self.api.products[2]['published_on']) if path!='products.json' else None
        r=self.create()
        self.assertTrue(r['published'])
        self.assertEqual(r['id'],'2')
        self.assertEqual(self.api.products[1],original)
        p=self.api.products[2]
        self.assertEqual(r['url'],HOST+'/'+p['alias'])
        self.assertEqual(p['vendor'],'SCM Hobby Store')
        self.assertIn('scm-supplies',p['tags'].split(', '))
        self.assertNotIn('partner',p['tags'])
        self.assertNotRegex(p['content'],r'(?i)doi-tac|uy-tin|giao riêng|đối tác')
        self.assertIn(catalog.NOTICE,p['content'])
        self.assertIn('&lt;b&gt;',p['content'])
        self.assertNotIn('<b>',p['content'])
        self.assertEqual([v['inventory_quantity'] for v in p['variants']],[215,381])
        self.assertEqual([v['option1'] for v in p['variants']],['Trắng trong','Xanh trong'])
        for v in p['variants']:
            self.assertTrue(v['sku'].startswith('SCM-SP-'))
            self.assertTrue(v['requires_shipping'])
            self.assertEqual((v['price'],v['compare_at_price'],v['inventory_management'],v['inventory_policy']),
                            (35000,50000,'bizweb','deny'))
        self.assertEqual({c['collection_id'] for c in self.api.collects},{81,82})
        self.assertEqual(len(self.api.images[2]),1)
        self.assertEqual(self.api.requests[-1],('PUT','products/2.json'))
        with self.db.tx() as tx:
            self.assertEqual(catalog.list_products(tx,'19'),[])
            self.assertEqual(catalog.list_products(tx,'18'),[dict(id='2',name=p['name'],price=35000,stage='published',url=r['url'],
                    photo='',visible=True,visibilityPending=False,allowOffers=True,offerVersion=0)])
            row=tx.one('SELECT variants FROM scma_partner_product WHERE cid=?','18')
            self.assertEqual(json.loads(row['variants']),{str(v['id']):v['sku'] for v in p['variants']})
        self.assertEqual(self.create(),r)
        self.assertEqual(len(self.api.requests),5)
        self.assertRaisesRegex(Stop,'duplicate',self.create,price=30000)
        self.assertRaisesRegex(Stop,'duplicate',self.create,key=str(uuid.uuid4()))
        self.assertEqual(len(self.api.requests),5)

    def test_single_no_compare(self):
        self.create(variants=[dict(stock=8)],category='accessories',compare=0)
        p=self.api.products[2]
        self.assertNotIn('options',p)
        self.assertNotIn('compare_at_price',p['variants'][0])
        self.assertEqual(len(self.api.collects),1)

    def test_conflicting_inputs_or_wrong_role_rejected_before_write(self):
        for field in (dict(name='HÀNG CŨ SCM'),dict(price=0),dict(grams=True),dict(pid='1'),dict(alias='hang-cu'),dict(compare=1),
                      dict(category='football'),dict(key='wrong'),dict(photos=[]),dict(photos=[PHOTO,PHOTO]),
                      dict(variants=[dict(stock=0)]),dict(variants=[dict(stock=4,sku='SCM-OLD')]),
                      dict(variants=[dict(label='N',stock=1),dict(label='n',stock=2)]),
                      dict(description='https://example.org'),dict(name='<script>'),dict(photos=['https://example.org'])):
            with self.subTest(field=list(field)):self.assertRaises(Stop,self.create,**field)
        self.assertRaisesRegex(Stop,'forbidden',self.create,'222')
        self.assertEqual(self.api.requests,[])

    def test_recovery_without_replaying_sapo_writes(self):
        for step in ('products.json','products/2/images.json','collects.json','products/2.json'):
            self.api.interrupt=step
            self.assertRaisesRegex(Stop,'image_pending' if step.endswith('/images.json') else 'service',self.create)
        self.assertTrue(self.create()['published'])
        self.assertEqual(len(self.api.requests),5)
        self.assertEqual(len(self.api.images[2]),1)
        self.assertEqual(len(self.api.collects),2)

    def test_uncertain_request_never_repeats_writes_if_no_readback(self):
        self.api.interrupt='products.json'
        self.assertRaisesRegex(Stop,'service',self.create)
        del self.api.products[2]
        self.assertRaisesRegex(Stop,'review',self.create)
        self.assertEqual(len(self.api.requests),1)

    def test_changed_draft_not_published_or_repaired(self):
        self.api.interrupt='products/2/images.json'
        self.assertRaisesRegex(Stop,'image_pending',self.create)
        self.api.products[2]['variants'][0]['inventory_quantity']=0
        self.assertRaisesRegex(Stop,'review',self.create)
        self.assertIsNone(self.api.products[2]['published_on'])
        self.assertEqual(len(self.api.requests),2)

    def test_revocation_before_next_write(self):
        def revoke(path):
            if path=='products/2/images.json':
                with self.db.tx() as tx:
                    tx.do("UPDATE scma_partner SET active=0 WHERE cid='18'")
        self.api.after=revoke
        self.assertRaisesRegex(Stop,'forbidden',self.create)
        self.assertIsNone(self.api.products[2]['published_on'])
        self.assertEqual(len(self.api.requests),2)
        self.assertRaisesRegex(Stop,'forbidden',self.create)

    def test_cdn_renames_verified_by_sapo_receipt(self):
        def rename(path):
            if path=='products/2/images.json':
                self.api.images[2][0]['src']='https://cdn.test/renamed.jpg'
        self.api.after=rename
        self.assertTrue(self.create()['published'])

    def test_incorrect_receipt_never_publishes(self):
        def mismatch(path):
            if path=='products/2/images.json':
                self.api.images[2][0]['id']=987
        self.api.after=mismatch
        self.assertRaisesRegex(Stop,'catalog_image',self.create)
        self.assertIsNone(self.api.products[2]['published_on'])

    def test_preflight_readonly_public_aliases_only(self):
        self.api.collections.extend([dict(id=83,alias='sleeves',published_on=None),
                                     dict(id=84,alias='secret-other')])
        status=catalog.preflight(self.api)
        self.assertEqual(status['state'],'partial')
        self.assertEqual(status['available'],['accessories','toploaders'])
        self.assertNotIn('secret-other',str(status))
        self.assertIn('sleeves',status['missing'])
        self.api.collections.append(dict(id=91,alias='accessories'))
        self.assertEqual(catalog.preflight(self.api)['state'],'unavailable')
        self.assertRaisesRegex(Stop,'review',self.create)
        self.api.collections=[dict(id=k,alias=a) for k,a in enumerate(catalog.CATEGORIES,1)]
        self.assertEqual(catalog.preflight(self.api)['state'],'verified')
        self.assertEqual(self.api.requests,[])
        with patch.object(self.api,'read',side_effect=TimeoutError('private detail')):
            failure=catalog.preflight(self.api)
            self.assertEqual(failure['state'],'unavailable')
            self.assertNotIn('private',str(failure))
