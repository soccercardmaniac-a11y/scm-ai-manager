"""SCM's own singles, a disposable ledger, signed owner requests and an offline Sapo double."""
import base64
from collections import OrderedDict
from contextlib import nullcontext
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import scm_desk as desk
import scm_identity as auth
import scm_mcp
import scm_single_priced as singles
import test_scm_desk as fixtures
from test_scm_mcp_catalog import Response
from test_scm_partner import KEY, OWNER, sign


FRONT = 'https://img.alicdn.com/bao/uploaded/i3/1234/O1CN01card_!!56789-0-xy_item.jpg_Q90.jpg_.webp'
BACK = 'https://bizweb.dktcdn.net/100/731/089/products/back-1.jpg?v=300'


def card(n=1):
    return dict(sku=('SCM-M4-' if n==1 else 'SCM-R7-')+f'{n:04}',name=f'Thẻ cầu thủ {n}',
                description='Topps Chrome · Đức & Pháp', price=120000*n,
                tags=['football-cards','numbered'] if n==1 else ['autograph'],
                photos=[FRONT.replace('card',f'card{n}'), BACK.replace('back-1',f'back-{n}')])


class Store:
    def __init__(self):
        self.products, self.images = {}, {}
        self.links, self.writes, self.reads = [], [], []
        self.collections = {name:n+90 for n,name in enumerate(singles.CATEGORIES)}
        self.corrupt = self.timeout = None

    def client(self):
        return nullcontext(self)

    def read(self,c,path,**args):
        self.reads.append(path)
        if args.get('page',1)>1:
            return {path.partition('.')[0]:[]}
        if path=='products.json':
            return dict(products=deepcopy(list(self.products.values())))
        if path=='custom_collections.json':
            return dict(custom_collections=[dict(alias=a,id=n,published_on='live') for a,n in self.collections.items()])
        if path=='collects.json':
            return dict(collects=[r for r in self.links if r['product_id']==args['product_id']])
        pid=int(path.split('/')[1].split('.')[0])
        if path==f'products/{pid}/images.json':
            return dict(images=deepcopy(self.images[pid]))
        assert path==f'products/{pid}.json'
        return dict(product=deepcopy(self.products[pid]))

    def request(self,method,url,json):
        assert url.startswith(auth.ADMIN)
        path=url.removeprefix(auth.ADMIN)
        self.writes.append((method,path,deepcopy(json)))
        if (method,path)==('POST','products.json'):
            pid=100+len(self.products)
            p=deepcopy(json['product'])
            assert 'id' not in p and p['published_on'] is None
            p['id']=pid
            p['variants'][0].update(id=pid+200,product_id=pid)
            self.products[pid],self.images[pid]=p,[]
            if self.corrupt=='price':p['variants'][0]['price']+=1
            if self.corrupt=='description':p['content']=''
            result=dict(product=p)
        elif (method,path)==('POST','collects.json'):
            item=dict(json['collect'],id=500+len(self.links))
            if self.corrupt!='collection':self.links.append(item)
            result=dict(collect=item)
        else:
            pid=int(path.split('/')[1].split('.')[0])
            if (method,path)==('POST',f'products/{pid}/images.json'):
                assert json['image'].keys()=={'src'}
                n=len(self.images[pid])+1
                img=dict(id=800+2*pid+n,product_id=pid,position=n,src=BACK.replace('back-1',f'photo-{pid}-{n}'))
                self.images[pid].append(img)
                if self.corrupt=='photos' and n==2:self.images[pid][0]['position']=2
                if self.corrupt=='external':img['src']=FRONT
                if self.corrupt=='repeated':img['src']=BACK
                result=dict(image=img)
            else:
                assert (method,path)==('PUT',f'products/{pid}.json')
                assert set(json['product'])=={'id','published_on'} and json['product']['id']==pid
                assert not self.products[pid]['published_on'] and len(self.images[pid])==2
                self.products[pid].update(json['product'])
                result=dict(product=self.products[pid])
        if path==self.timeout:raise TimeoutError('ambiguous')
        return Response(deepcopy(result))


class SCMPriced(TestCase):
    def setUp(self):
        fixtures.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.api=self.engine.provider=Store()
        self.g=self.engine.mcp_gateway=scm_mcp.Gateway(self.engine,KEY)
        self.enterContext(patch.object(auth,'_rates',OrderedDict()))
        self.enterContext(patch.object(singles.time,'sleep'))
        self.cmd=dict(op=singles.OP,published=True,items=[card(),card(2)])

    def owner(self,mode,who=OWNER,**args):
        return desk.handle(KEY,self.engine,self.engine.info,dict(op='mcp',mode=mode,proof=sign(who),**args))

    def approve(self,plan):
        result=self.owner('approve',ref=plan['ref'],confirm='apply',approval=plan['approval'])
        return result['result']

    def test_only_owner_can_review_current_pair_and_source_is_locked(self):
        ref=self.g.request([self.cmd])['review'].split('#')[-1]
        with patch.object(singles,'preview_photo',return_value={'src':'data:image/jpeg;base64,...'}) as read:
            with self.assertRaises(auth.Stop):self.owner('photo',ref=ref,index=0,side=0)
            self.owner('preview',ref=ref)
            with self.assertRaises(auth.Stop):self.owner('photo','7234',ref=ref,index=1,side=0)
            for change in (dict(index=2,side=0),dict(index=-1,side=0),dict(index=0,side=True),
                           dict(index=0,side=0,url=BACK)):
                with self.assertRaises(auth.Stop):self.owner('photo',ref=ref,**change)
            read.assert_not_called()
            self.owner('photo',ref=ref,index=1,side=0)
            read.assert_called_once_with(card(2)['photos'][0])
        self.assertFalse(self.api.writes)

    def test_crop_transport_does_not_replace_other_side_or_expose_images(self):
        job=self.g.request([self.cmd])
        plan=self.owner('preview',ref=job['review'].split('#')[-1])
        args=dict(ref=plan['ref'],confirm='apply',approval=plan['approval'])
        for invalid in ([],[[None,None]],[[None,None],[None,'bad']],
                        [[fixtures.PHOTO,fixtures.PHOTO],[None,None]]):
            with self.assertRaises(auth.Stop):self.owner('approve',**args,photoEdits=invalid)
        self.assertFalse(self.api.writes)
        transfer=[]
        original=self.api.request
        def inspect(method,url,json):
            if '/images.json' in url and '/import-photo/' in json['image']['src']:
                ticket,name=json['image']['src'].split('/')[-2:]
                key=name[:-4]
                self.assertEqual(singles.partner.transfer_photo(ticket,key),desk.safe_jpeg(fixtures.PHOTO))
                transfer.append((ticket,key))
            return original(method,url,json)
        with patch.object(self.api,'request',side_effect=inspect):
            result=self.owner('approve',**args,photoEdits=[[fixtures.PHOTO,None],[None,None]])
        self.assertTrue(result['result'][singles.OP]['verified'])
        self.assertEqual(len(transfer),1)
        self.assertIsNone(singles.partner.transfer_photo(*transfer[0]))
        data=str(self.g.result(job['receipt']))
        self.assertNotIn(transfer[0][0],data)
        self.assertNotIn(fixtures.PHOTO,data)
        images=[j['image']['src'] for _,path,j in self.api.writes if path.endswith('/images.json')]
        self.assertEqual(images[1:],[card()['photos'][1],*card(2)['photos']])
        with self.assertRaises(auth.Stop):self.owner('approve',**args)

    def test_cdn_fallback_no_redirect_or_unapproved_origin(self):
        with patch.object(singles.httpx,'stream') as stream:
            for url in ('https://other.example/1.jpg',FRONT+'?redirect=bad'):
                with self.assertRaises(auth.Stop):singles.preview_photo(url)
            stream.assert_not_called()
            response=stream.return_value.__enter__.return_value
            response.headers={}
            response.status_code=302
            with self.assertRaises(auth.Stop):singles.preview_photo(FRONT)
            self.assertFalse(stream.call_args.kwargs['follow_redirects'])
            response.status_code=200
            response.iter_raw.return_value=[b'<html>']
            with self.assertRaises(auth.Stop):singles.preview_photo(FRONT)
            response.headers={'content-length':str(7*1024**2)}
            with self.assertRaises(auth.Stop):singles.preview_photo(FRONT)
            response.headers={}
            response.iter_raw.return_value=[base64.b64decode(fixtures.PHOTO)]
            self.assertEqual(singles.preview_photo(FRONT)['src'],'data:image/jpeg;base64,'+fixtures.PHOTO)

    def test_web_collections_and_description(self):
        groups = ['graded-cards','base','insert','parallel','case-hit']
        request = dict(self.cmd,items=[dict(card(),tags=groups)])
        job=self.g.request([request])
        preview=self.owner('preview',ref=job['review'].split('#')[-1])
        self.assertEqual(set(preview['preview'][singles.OP]['collections']),{'single-cards',*groups})
        self.assertTrue(self.approve(preview)[singles.OP]['verified'])
        content=next(iter(self.api.products.values()))['content']
        self.assertTrue(content.startswith('<p><strong>Thời gian giao hàng dự kiến 3–7 ngày</strong></p>'))
        self.assertNotIn('PRE-ORDER',content.upper())

    def test_signed_preview_then_two_products_in_distinct_collections(self):
        self.assertEqual(self.g.brief(singles.OP)['mode'],'change')
        job=self.g.request([self.cmd])
        ref=job['review'].split('#')[-1]
        self.assertFalse(self.api.reads)
        with self.assertRaisesRegex(auth.Stop,'forbidden'):self.owner('preview','7234',ref=ref)
        r=self.owner('preview',ref=ref)
        plan=r['preview'][singles.OP]
        self.assertTrue(plan['published'])
        self.assertEqual(plan['items'][0]['description'],'\n'.join([singles.HEADER,card()['description'],singles.FOOTER]))
        self.assertEqual(plan['items'][0]['photos'],card()['photos'])
        with self.assertRaisesRegex(auth.Stop,'confirm'):
            self.owner('approve',ref=ref,confirm='apply',approval='wrong')
        self.assertFalse(self.api.writes)
        self.assertEqual(self.g.result(job['receipt']),{'status':'waiting_owner'})
        out=self.approve(r)[singles.OP]
        self.assertTrue(out['verified'])
        self.assertEqual(self.g.result(job['receipt'])[singles.OP],out)
        self.assertEqual(out['created'],2)
        self.assertNotIn('alicdn',str(out))
        with self.db.tx() as tx:
            self.assertFalse(tx.rows('SELECT 1 FROM scma_partner_product'))
            self.assertFalse(tx.rows('SELECT 1 FROM scma_item'))
            for i,row in enumerate(out['items'],1):
                pid=int(row['id'])
                p=self.api.products[pid]
                self.assertEqual(p['product_type'],'Thẻ lẻ')
                self.assertTrue(p['published_on'])
                self.assertEqual(row['url'],auth.HOST+'/'+p['alias'])
                self.assertTrue(p['alias'].endswith(card(i)['sku'].lower()))
                self.assertEqual(set(p['tags'].split(', ')),{'single-cards','Pre-order',*card(i)['tags']})
                self.assertEqual({r['collection_id'] for r in self.api.links if r['product_id']==pid},
                                 {self.api.collections[t] for t in ['single-cards',*card(i)['tags']]})
                self.assertIn('Đức &amp; Pháp',p['content'])
                self.assertTrue(p['content'].startswith('<p><strong>Thời gian giao hàng dự kiến 3–7 ngày</strong></p>'))
                self.assertNotIn('PRE-ORDER',p['content'].upper())
                self.assertNotIn('alicdn',p['content'])
                v=singles.catalog._retail(tx,p)[row['variant']]
                self.assertEqual((v['sku'],v['price'],v['inventory_quantity']),(card(i)['sku'],card(i)['price'],1))
                self.assertEqual([j['image']['src'] for _,path,j in self.api.writes
                                  if path==f'products/{pid}/images.json'],card(i)['photos'])

    def test_hidden_is_explicit_and_price_is_final(self):
        resized=FRONT.replace('_Q90','_790x10000Q90')
        cmd=dict(self.cmd,published=False,items=[dict(card(),price=10000,brand='Topps',photos=[resized,BACK])])
        result=self.approve(self.owner('local',calls=[cmd]))[singles.OP]
        self.assertTrue(result['verified'])
        self.assertNotIn('url',result['items'][0])
        self.assertEqual(self.api.products[100]['vendor'],'Topps')
        self.assertEqual(self.api.products[100]['variants'][0]['price'],10000)
        self.assertIsNone(self.api.products[100]['published_on'])
        self.assertFalse(any(method=='PUT' for method,*_ in self.api.writes))

    def test_invalid_items_and_cdn_limits_before_any_lookups(self):
        for data in (dict(price=0),dict(price=9999),dict(price=129000),dict(price=True),dict(price='90000'),dict(price=10**9+1),
                     dict(id='33'),dict(name='Đấu giá thẻ 1'),dict(description='<script>'),
                     dict(name='PRE-ORDER Thẻ'),dict(description='Xianyu'),
                     dict(brand='https://x.test'),dict(photos=[FRONT]),dict(sku='SCM-SP-1000'),
                     dict(photos=[FRONT,FRONT.split('_Q90')[0]]),dict(photos=[BACK,BACK.split('?')[0]]),
                     dict(tags=['accessories']),dict(stock=5),dict(tags=['numbered','numbered'])):
            with self.assertRaises(auth.Stop):self.g.request([dict(self.cmd,items=[dict(card(),**data)])])
        for image in [FRONT.replace('https:','http:'),FRONT.replace('.com/','.com.evil.test/'),
                      FRONT.replace('.com/','.com@evil.test/'), FRONT+'?to=other', BACK+'#more',
                      BACK.replace('731','777'),FRONT.replace('1234','..'),FRONT.replace('1234','%2e%2e')]:
            with self.assertRaises(auth.Stop):self.g.request([dict(self.cmd,items=[dict(card(),photos=[image,BACK])])])
        for data in [dict(published=1),dict(items=[]),dict(items=[card(n) for n in range(1,10)]),
                     dict(items=[card(),card()]),dict(items=[card(),dict(card(2),photos=card()['photos'])])]:
            with self.assertRaises(auth.Stop):self.g.request([dict(self.cmd,**data)])
        self.assertFalse(self.api.reads or self.api.writes)

    def test_changed_collection_and_hidden_sku_conflict_abort_before_any_write(self):
        plan=self.owner('local',calls=[self.cmd])
        self.api.collections['autograph']=555
        self.assertEqual(self.approve(plan)['reason'],'changed')
        self.api.products[199]=dict(id=199,alias='different',name='Hidden',published_on=None,
                                    variants=[dict(sku=card(2)['sku'].lower())])
        with self.assertRaisesRegex(auth.Stop,'duplicate'):self.owner('local',calls=[self.cmd])
        self.assertFalse(self.api.writes)

    def test_ambiguous_result_stops_batch_and_survives_a_different_request(self):
        self.api.timeout='products/101/images.json'
        cmd=dict(self.cmd,items=[card(),card(2),card(3)])
        result=self.approve(self.owner('local',calls=[cmd]))[singles.OP]
        self.assertEqual((result['created'],result['check_sku'],result['remaining']),(1,card(2)['sku'],1))
        self.assertTrue(result['review'])
        self.assertFalse(result['retry'])
        self.assertFalse(self.api.products[101]['published_on'])
        self.assertEqual(len(self.api.images[101]),1)
        self.api.products.clear()
        for item in (dict(card(2),price=200000),dict(card(4),photos=card(2)['photos'])):
            with self.assertRaisesRegex(auth.Stop,'duplicate'):self.owner('local',calls=[dict(cmd,items=[item])])

    def test_readback_must_match_before_publishing(self):
        for n,issue in enumerate(('description','photos','price','collection','external','repeated'),1):
            self.api.corrupt=issue
            cmd=dict(self.cmd,items=[card(n)])
            self.assertTrue(self.approve(self.owner('local',calls=[cmd]))[singles.OP]['review'])
        self.assertFalse(any(method=='PUT' for method,*_ in self.api.writes))
