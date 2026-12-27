"""Offline owner-tool contract. All Sapo and CDN calls use fixtures."""
from contextlib import nullcontext
from copy import deepcopy
import base64
import json
import unittest
from unittest.mock import patch

from scm_identity import ADMIN,Stop
import scm_mcp_catalog as m
import test_scm_desk as fixture

OWNER=fixture.OWNER
IMAGE='https://bizweb.dktcdn.net/100/731/089/products/box-1.jpg?v=100'


class Response:
    status_code=200
    headers={}
    def __init__(self,data=None):self.data=data
    def json(self):return self.data
    def raise_for_status(self):pass
    def iter_raw(self,**kw):yield base64.b64decode(fixture.PHOTO)


class Catalog:
    def __init__(self):
        self.obj=dict(id=301,name='Box 1',published_on='2026-12-01',variants=[
            dict(id=i,product_id=301,sku='BOX-'+str(i),price='50000.00',title='M'+str(i),
                 requires_shipping=True,inventory_management='bizweb',inventory_policy='deny',
                 inventory_quantity=4,modified_on='2026-12-12T18:00:00+07:00') for i in (201,202)],
                 image=dict(src=IMAGE))
        self.puts=[]
        self.reads=[]
        self.mode='ok'
    def client(self):return nullcontext(self)
    def read(self,c,path,**p):
        self.reads.append(path)
        if path=='products/301.json':return dict(product=deepcopy(self.obj))
        assert path=='products.json'
        return dict(products=[deepcopy(self.obj)])
    def get(self,url,**options):
        assert url==ADMIN+'products.json' and options['params']['ids']=='301'
        assert not options['follow_redirects']
        return Response(dict(products=[deepcopy(self.obj)]))
    def put(self,url,json):
        assert url==ADMIN+'variants/202.json'
        data=json['variant']
        assert data['id']==202 and len(data)==2
        self.puts.append(data)
        if self.mode=='timeout':raise TimeoutError()
        if self.mode=='miss':return Response()
        variant=self.obj['variants'][1]
        if 'price' in data:variant['price']=data['price']
        else:variant['inventory_quantity']+=data['inventory_quantity_adjustment']
        return Response()


class TestCommands(unittest.TestCase):
    def setUp(self):
        case=self.case=fixture.Desk()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.db=case.db
        self.engine=case.engine
        self.db.bid_mode=self.db.live=True
        self.api=self.engine.provider=Catalog()

    def preview(self,op,p):
        return m.WRITES[op](self.engine,OWNER,p)

    def apply(self,op,p,expected):
        return m.WRITES[op](self.engine,OWNER,p,apply=True,expected=expected)

    def submit(self,op,p):
        return self.apply(op,p,self.preview(op,p))

    def draft(self,t='Box mẫu'):
        return self.case.write('save',**dict(self.case.fields,title=t,opening=0))

    def test_50_drafts_schedule_same_order_same_open_and_spaced_ends(self):
        ids=[self.draft('Box mẫu '+str(i)) for i in range(50)]
        t=self.db.now()
        args=dict(ids=ids,end=t+5000,start=t+150,gap=60)
        plan=self.preview('auction_batch',args)
        self.case.t+=10
        self.assertEqual(plan,self.preview('auction_batch',args))
        self.assertLess(len(json.dumps(plan).encode()),32000)
        with self.db.tx() as tx:self.assertFalse(tx.one('SELECT 1 FROM scma_sale'))
        output=self.apply('auction_batch',args,plan)
        self.assertEqual(output['ids'],ids)
        self.assertLess(len(json.dumps(output).encode()),6000)
        page=m.list_auctions(self.engine,OWNER,dict(state='scheduled',category='box',limit=3))
        self.assertEqual(page['next_offset'],3)
        self.assertEqual(len(page['rows']),3)
        self.assertTrue(all(row[-1]>10000 for row in page['rows']))
        indexed=m.list_auctions(self.engine,OWNER,dict(state='scheduled',ids_only=True))
        self.assertEqual(set(indexed['ids']),set(ids))
        self.assertNotRegex(json.dumps(page),'leader|ceiling|customer')
        with self.db.tx() as tx:
            rows=tx.rows('SELECT * FROM scma_sale ORDER BY stop')
            self.assertEqual([x['lot'] for x in rows],ids)
            self.assertTrue(all(x['opening']==1000 and x['start']==t+150 for x in rows))
            self.assertEqual(rows[-1]['stop'],args['end']+49*60)
        with self.assertRaises(Stop):self.apply('auction_batch',args,plan)

    def test_stale_proof_conflicting_slot_or_other_error_rolls_back_all(self):
        first,second=self.draft(),self.draft('Box 2')
        p=dict(ids=[first,second],end=self.db.now()+360)
        old=self.preview('auction_batch',p)
        with self.db.tx() as tx:tx.do('UPDATE scma_item SET rev=rev+1 WHERE id=?',second)
        with self.assertRaisesRegex(Stop,'changed'):self.apply('auction_batch',p,old)
        real=m.desk.write
        def fail(*args):
            if args[2]['id']==second:raise Stop('test')
            return real(*args)
        with patch.object(m.desk,'write',side_effect=fail):
            with self.assertRaisesRegex(Stop,'test'):self.submit('auction_batch',p)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_sale'))
            self.assertFalse(tx.one("SELECT 1 FROM scma_staff_log WHERE action='mcpPublish'"))
        self.submit('auction_batch',dict(p,ids=[first]))
        with self.assertRaisesRegex(Stop,'time_conflict'):
            self.preview('auction_batch',dict(p,ids=[second]))
        for bad in (dict(p,ids=[second,second]),dict(p,start=0),dict(p,gap=False),dict(p,opening=-1)):
            with self.assertRaises(Stop):self.preview('auction_batch',bad)

    def test_unsold_reuse_preserves_media_and_does_not_relist_twice(self):
        key=self.draft()
        self.submit('auction_batch',dict(ids=[key],end=self.db.now()+100))
        self.case.t+=101
        with self.db.tx() as tx:self.db.advance(tx,self.db.now())
        p=dict(ids=[key],end=self.db.now()+200,opening=2000)
        new=self.submit('auction_batch',p)['ids'][0]
        self.assertNotEqual(key,new)
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT status FROM scma_sale WHERE lot=?',key)['status'],'empty')
            self.assertEqual(tx.one('SELECT opening FROM scma_sale WHERE lot=?',new)['opening'],2000)
            self.assertEqual(len(tx.rows('SELECT DISTINCT photos FROM scma_item')),1)
        with self.assertRaisesRegex(Stop,'locked'):
            self.preview('auction_batch',dict(p,end=p['end']+200))

    def test_expired_requires_existing_review_and_explicit_confirmation_no_ban(self):
        lot=self.draft()
        now=self.db.now()
        self.submit('auction_batch',dict(ids=[lot],end=now+100))
        self.case.t+=50000
        with self.db.tx() as tx:
            tx.do("""UPDATE scma_sale SET leader='333',bids=1,price=3000,status='expired',
                     deadline=stop+43200 WHERE lot=?""",lot)
        p=dict(ids=[lot],end=self.db.now()+900,checked_payment=True)
        with self.assertRaisesRegex(Stop,'review'):self.preview('auction_batch',p)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_unpaid VALUES(?,?,?,?,?,?,?,?)',
                  lot,'333',OWNER,self.db.now(),now+43300,3000,0,'no_checkout')
        with self.assertRaises(Stop):self.preview('auction_batch',dict(p,checked_payment=False))
        plan=self.preview('auction_batch',p)
        self.assertNotIn('leader',plan['lots'][0])
        child=self.apply('auction_batch',p,plan)['ids'][0]
        with self.db.tx() as tx:
            self.assertNotEqual(child,lot)
            self.assertEqual(tx.one('SELECT child FROM scma_relist WHERE source=?',lot)['child'],child)
            self.assertFalse(m.unpaid.blocked(tx,'333'))
            self.assertEqual(tx.one('SELECT bids FROM scma_sale WHERE lot=?',child)['bids'],0)

        # A relist of a relist must reconcile all older checkouts before its own.
        previous=self.db.now()
        self.case.t+=50000
        with self.db.tx() as tx:
            tx.do("""UPDATE scma_sale SET leader='222',bids=1,price=3000,status='expired',
                     deadline=stop+43200 WHERE lot=?""",child)
            tx.do('INSERT INTO scma_unpaid VALUES(?,?,?,?,?,?,?,?)',
                  child,'222',OWNER,self.db.now(),previous+44100,3000,0,'no_checkout')
        p=dict(ids=[child],end=self.db.now()+1200,checked_payment=True)
        with patch.object(m.unpaid,'preflight',wraps=m.unpaid.preflight) as preflight:
            grandchild=self.submit('auction_batch',p)['ids'][0]
        self.assertNotEqual(grandchild,child)
        self.assertEqual([c.args[2] for c in preflight.call_args_list],['publishSale','relist'])

    def test_draft_without_photo_and_one_time_batch_key(self):
        p=dict(items=[dict(title='Card '+str(n),category='single') for n in range(8)])
        plan=self.preview('draft_batch',p)
        self.assertEqual(m.list_auctions(self.engine,OWNER,{})['rows'],[])
        out=self.apply('draft_batch',p,plan)
        self.assertEqual(out['needs_photo'],out['ids'])
        with self.assertRaisesRegex(Stop,'duplicate'):self.apply('draft_batch',p,plan)
        self.assertEqual(len(m.list_auctions(self.engine,OWNER,dict(batch=out['batch']))['rows']),8)
        with self.assertRaisesRegex(Stop,'photo_required'):
            self.preview('auction_batch',dict(batch=out['batch'],end=self.db.now()+500))
        with self.assertRaises(Stop):m.list_auctions(self.engine,'123',dict(batch=out['batch']))

    def test_draft_product_images_from_internal_cdn_and_publish(self):
        p=dict(items=[dict(product='301',variant=i) for i in (201,202)])
        plan=self.preview('draft_batch',p)
        self.assertEqual(plan['drafts'][0]['photo'],IMAGE)
        with patch('scm_mcp_catalog.httpx.Client') as client:
            cdn=client.return_value.__enter__.return_value
            cdn.stream.return_value=nullcontext(Response())
            out=self.apply('draft_batch',p,plan)
            client.assert_called_once_with(trust_env=False,follow_redirects=False,timeout=4)
            cdn.stream.assert_called_once_with('GET',IMAGE,headers={'Accept-Encoding':'identity'})
        self.assertFalse(out['needs_photo'])
        result=self.submit('auction_batch',dict(batch=out['batch'],end=self.db.now()+600))
        self.assertEqual(result['ids'],out['ids'])
        self.assertFalse(self.api.puts)

    def test_no_user_supplied_urls_or_non_scm_images(self):
        p=dict(items=[dict(product=301,variant=201)])
        self.api.obj['image']['src']='https://invalid.example/a.jpg'
        with patch('scm_mcp_catalog.httpx.Client') as client:
            out=self.submit('draft_batch',p)
            client.assert_not_called()
            self.assertEqual(out['ids'],out['needs_photo'])
        with self.assertRaises(Stop):
            self.preview('draft_batch',dict(items=[dict(title='A',photo=IMAGE)]))

    def test_products_skips_protected_pages_and_resumes_within_real_page(self):
        pages=[]
        def read(c,path,**opts):
            pages.append(opts['page'])
            return {'products':[dict(self.api.obj,name='SCM - Thanh toán phiên')] * 50
                    if opts['page']<5 else [self.api.obj]}
        with patch.object(self.api,'read',side_effect=read):
            a=m.products(self.engine,OWNER,{})
            self.assertEqual((pages,a['rows'],a['next_page'],a['next_offset']),([1,2,3,4],[],5,0))
            b=m.products(self.engine,OWNER,dict(page=5,limit=1))
            self.assertEqual((b['next_page'],b['next_offset'],b['rows'][0][1]),(5,1,'201'))
            c=m.products(self.engine,OWNER,dict(page=5,offset=1,limit=1))
            self.assertEqual(c['rows'][0][1],'202')
            self.assertNotIn('next_page',c)
            self.assertFalse(self.api.puts)

    def test_products_price_update_only_one_sku_delta_without_absolute_stock(self):
        out=m.products(self.engine,OWNER,dict(q='box-202',stock_max=4))
        self.assertEqual(out['rows'],[['301','202','Box 1','M202','BOX-202',50000,4]])
        p=dict(id=301,variant=202,expect_price=50000,price=45000)
        plan=self.preview('product_update',p)
        self.assertEqual(self.api.puts,[])
        other=deepcopy(self.api.obj['variants'][0])
        self.assertTrue(self.apply('product_update',p,plan)['verified'])
        self.assertEqual(self.api.puts,[dict(id=202,price=45000)])
        with self.assertRaisesRegex(Stop,'changed'):self.apply('product_update',p,plan)
        p=dict(id=301,variant=202,expect_stock=4,delta=-2)
        self.assertEqual(self.submit('product_update',p)['stock'],2)
        self.assertEqual(self.api.puts[-1],dict(id=202,inventory_quantity_adjustment=-2))
        self.assertEqual(other,self.api.obj['variants'][0])

    def test_invalid_actor_stale_sku_and_non_boolean_apply_cannot_write(self):
        p=dict(id=301,variant=202,expect_stock=4,delta=1)
        plan=self.preview('product_update',p)
        with self.assertRaises(Stop):m.product_update(self.engine,'',p,apply=True,expected=plan)
        with self.assertRaises(Stop):m.product_update(self.engine,OWNER,p,apply=1,expected=plan)
        self.api.obj['variants'][1]['sku']='DIFFERENT'
        with self.assertRaisesRegex(Stop,'changed'):self.apply('product_update',p,plan)
        self.assertFalse(self.api.puts)
        self.api.mode='miss'
        with self.assertRaisesRegex(Stop,'review'):self.submit('product_update',p)
        self.assertEqual(len(self.api.puts),1)

    def test_provider_failure_cannot_be_retried_blindly(self):
        p=dict(id='301',variant='202',expect_stock=4,delta=1)
        plan=self.preview('product_update',p)
        self.api.mode='timeout'
        with self.assertRaisesRegex(Stop,'review'):self.apply('product_update',p,plan)
        with self.assertRaisesRegex(Stop,'duplicate'):self.apply('product_update',p,plan)
        self.assertEqual(len(self.api.puts),1)

    def test_protected_private_untracked_foreign_and_ambiguous_updates(self):
        p=dict(id=301,variant=202,expect_stock=4,delta=1)
        for changes in (dict(requires_shipping=False),dict(sku='SCM-WIN-000'),
                        dict(sku='SCM-SI-123'),dict(inventory_management=None),dict(product_id=302)):
            before=deepcopy(self.api.obj)
            self.api.obj['variants'][1].update(changes)
            with self.assertRaises(Stop):self.preview('product_update',p)
            self.api.obj=before
        for bad in (dict(p,id='../abc'),dict(p,expect_stock=True),dict(p,stock=10),
                    dict(p,price=1000),dict(p,delta=-5),dict(p,delta=0)):
            with self.assertRaises(Stop):self.preview('product_update',bad)
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_partner_product
                  (cid,opkey,digest,token,pid,name,price,created,stage)
                  VALUES('888','abc','abc','abc','301','X',10,1,'published')""")
        self.assertFalse(m.products(self.engine,OWNER,{})['rows'])
        with self.assertRaisesRegex(Stop,'protected_product'):self.preview('product_update',p)
        self.assertFalse(self.api.puts)
