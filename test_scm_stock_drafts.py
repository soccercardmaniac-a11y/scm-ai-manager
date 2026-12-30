"""Signed warehouse API against temporary ledgers and a simulated Sapo catalog only."""
from collections import OrderedDict
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import base64
import httpx
import json

import scm_desk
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
        self.reject=[]
        self.reads=0

    def client(self):
        return nullcontext(self)

    def read(self,c,path,**params):
        if path=='products/70.json':return dict(product=deepcopy(self.products[0]))
        if path=='products/70/images.json':
            self.reads+=1
            return dict(images=deepcopy(self.images))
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
            if self.reject:
                httpx.Response(self.reject.pop(0),request=httpx.Request('POST','https://fake.invalid/')).raise_for_status()
            position=len(self.images)+1
            if 'src' in img:
                assert set(img)=={'src'} and img['src'].startswith(
                    (scm_desk.SERVICE+'/media/SCM-',scm_desk.SERVICE+'/import-photo/'))
                filename=img['src'].rsplit('/',1)[1]
            else:
                assert img['attachment'] and img['position']==position
                filename=img['filename']
            photo=dict(id=71+position,position=position,product_id=70,src='https://cdn.test/'+filename)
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
        with patch('scm_shipping_orders._batch') as fetch:
            item=self.call('view')['products'][0]
            self.assertEqual(item['photo'],self.rows[0]['photo'])
            self.assertEqual(self.call('catalogFor',OWNER,id=PARTNER)['publishedDrafts'][0]['photo'],item['photo'])
            self.assertEqual(self.call('view',OTHER)['products'],[])
            fetch.assert_not_called()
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
        self.assertEqual(hidden['photo'],self.rows[0]['photo'])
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

    def uploads(self):
        return [body['image'] for method,path,body in self.api.writes if path.endswith('/images.json')]

    def test_creation_receipt_saved_before_inspection(self):
        args=self.priced()
        read=self.api.read
        def broken(c,path,**kw):
            if path=='products/70.json':raise TimeoutError()
            return read(c,path,**kw)
        with patch.object(self.api,'read',side_effect=broken),self.assertRaisesRegex(auth.Stop,'service'):
            self.call('showDraft',**args)
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT pid,stage FROM scma_partner_product'),dict(pid='70',stage='creating'))
        self.assertTrue(self.call('showDraft',**args)['published'])
        self.assertEqual(len(self.api.products),1)

    def test_create_only_explicit_quota_can_restart_and_errors_are_redacted(self):
        args=self.priced()
        def reject(*a,**kw):
            httpx.Response(status,request=httpx.Request('POST','https://private.invalid/'),
                           json={'errors':{'sku':'private','private':'x'}}).raise_for_status()
        for status,stage in ((429,'reserved'),(422,'creating')):
            with patch.object(self.api,'request',side_effect=reject),patch('builtins.print') as log:
                with self.assertRaisesRegex(auth.Stop,'service'):self.call('showDraft',**args)
                self.assertEqual(self.publication()['stage'],stage)
                self.assertNotIn('private',str(log.call_args))
                self.assertIn('sku',str(log.call_args))
        with self.assertRaisesRegex(auth.Stop,'review'):self.call('showDraft',**args)
        self.assertFalse(self.api.products)

    def publication(self):
        with self.db.tx() as tx:
            return tx.one('SELECT stage,pending,receipts FROM scma_partner_product')

    def legacy_upload(self):
        """Reproduce an incomplete pre-upgrade attachment on an existing hidden product."""
        args=self.priced()
        with patch('scm_partner_catalog._publish_images',side_effect=auth.Stop('image_pending')):
            with self.assertRaises(auth.Stop):self.call('showDraft',**args)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_product SET pending='image-1' WHERE stage='uploading'")
        self.assertEqual(self.publication()['pending'],'image-1')
        return args

    def test_recover_legacy_once_without_new_product_and_confirm_each_image(self):
        raw=bytearray(base64.b64decode(fixture.fixture.PHOTO))
        raw[25]=4
        with self.db.tx() as tx:
            src=self.lots[0]
            keys=json.loads(tx.one('SELECT photos FROM scma_item WHERE id=?',src)['photos'])
            keys.append(scm_desk.store_photo(self.db,bytes(raw)))
            tx.do('UPDATE scma_item SET photos=? WHERE id=?',json.dumps(keys),src)
            tx.do('UPDATE scma_stock_draft SET photos=? WHERE source=?',json.dumps(keys),src)
        args=self.legacy_upload()
        post=self.api.request
        def check_reads(*args,**kwargs):
            if not self.uploads():self.assertGreaterEqual(self.api.reads,2)
            return post(*args,**kwargs)
        with patch.object(self.api,'request',side_effect=check_reads):
            self.assertTrue(self.call('showDraft',**args)['published'])
        self.assertTrue(self.call('showDraft',**args)['published'])
        self.assertEqual(self.uploads(),[dict(src=scm_desk.photo_url(src,key)) for key in keys])
        self.assertEqual(json.loads(self.publication()['receipts']),{'1':'72','2':'73'})
        self.assertEqual(len(self.api.products),1)

    def test_recover_legacy_one_attempt_only_without_repeating_rejected_attachment(self):
        args=self.legacy_upload()
        self.api.reject=[422]
        for _ in range(2):
            with self.assertRaisesRegex(auth.Stop,'catalog_image'):self.call('showDraft',**args)
        self.assertEqual(self.uploads(),[dict(src=self.rows[0]['photo'])])
        self.assertEqual(self.publication()['pending'],'rejected-image-1')
        self.assertFalse(self.api.products[0]['published_on'])

    def test_no_replacement_of_legacy_upload_with_receipt_or_foreign_photo(self):
        args=self.legacy_upload()
        with self.db.tx() as tx:
            tx.do('UPDATE scma_partner_product SET receipts=?',json.dumps({'1':'72'}))
        with self.assertRaisesRegex(auth.Stop,'image_pending'):self.call('showDraft',**args)
        self.api.images.append(dict(id=73,position=1,product_id=70,src='https://cdn.test/other.jpg'))
        with self.assertRaisesRegex(auth.Stop,'catalog_image'):self.call('showDraft',**args)
        self.assertFalse(self.uploads())
        self.assertFalse(self.api.products[0]['published_on'])

    def test_definitive_src_rejection_allows_one_confirmed_attachment(self):
        self.api.reject=[422]
        self.assertTrue(self.call('showDraft',**self.priced())['published'])
        source,attachment=self.uploads()
        self.assertEqual(source,dict(src=self.rows[0]['photo']))
        self.assertTrue(attachment['attachment'])
        self.assertEqual((len(self.api.images),attachment['position']),(1,1))

    def test_missing_src_response_reconciles_exact_hash_and_persists_receipt(self):
        self.api.timeout='products/70/images.json'
        args=self.priced()
        with self.assertRaisesRegex(auth.Stop,'image_pending'):self.call('showDraft',**args)
        photo=self.api.images[0]
        for change in [dict(position=2),dict(product_id=71),dict(src='https://cdn.test/unknown.jpg')]:
            with patch.dict(photo,change),self.assertRaisesRegex(auth.Stop,'catalog_image'):
                self.call('showDraft',**args)
        self.assertTrue(self.call('showDraft',**args)['published'])
        self.assertEqual(json.loads(self.publication()['receipts']),{'1':'72'})
        self.assertEqual(len(self.uploads()),1)

    def test_uncertain_write_never_repeats_or_falls_back_on_ambiguous_error(self):
        self.api.reject=[503]
        args=self.priced()
        for _ in range(2):
            with self.assertRaisesRegex(auth.Stop,'image_pending'):self.call('showDraft',**args)
        self.assertEqual(len(self.uploads()),1)
        self.assertEqual(self.publication()['pending'],'src-image-1')
        self.assertFalse(self.api.products[0]['published_on'])

    def test_explicit_rate_limit_permits_later_retry_after_readback(self):
        args=self.priced()
        self.api.reject=[429]
        with self.assertRaisesRegex(auth.Stop,'image_pending'):self.call('showDraft',**args)
        self.assertIsNone(self.publication()['pending'])
        self.assertEqual((len(self.uploads()),len(self.api.images)),(1,0))
        self.assertTrue(self.call('showDraft',**args)['published'])
        self.assertEqual((len(self.api.products),len(self.api.images)),(1,1))

    def test_legacy_quota_keeps_original_guard_on_retry(self):
        args=self.legacy_upload()
        self.api.reject=[429,422]
        with self.assertRaisesRegex(auth.Stop,'image_pending'):self.call('showDraft',**args)
        self.assertEqual(self.publication()['pending'],'image-1')
        with self.assertRaisesRegex(auth.Stop,'catalog_image'):self.call('showDraft',**args)
        self.assertEqual(self.uploads(),[dict(src=self.rows[0]['photo'])]*2)
        self.assertFalse(self.api.images)
