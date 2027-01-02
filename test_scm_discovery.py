"""Public catalog tests with a temporary ledger and paginated, synthetic provider."""
import json
import unittest
from unittest.mock import patch
from copy import deepcopy

import scm_discovery as d
import test_scm_offers as base
from scm_identity import Stop
from test_scm_ledger import iso

CDN='https://bizweb.dktcdn.net/100/731/089/products/'
TITLE='Pablo Maia – 2025/26 Panini Select Few Signatures Silver Prizm RC SF-PM 17/25 | Brazil'


class Index(unittest.TestCase):
    def setUp(self):
        base.Offers.setUp(self)
        snap=patch.object(d,'_snapshot',None)
        snap.start()
        self.addCleanup(snap.stop)

    def index(self,products=None,single=False):
        def read(c,path,**kw):
            kind=path.split('.')[0]
            if kind=='products':
                self.assertEqual(kw['published_status'],'published')
                self.assertIn('alias',kw['fields'].split(','))
            rows={'custom_collections':[dict(id=12,alias='single-cards')],
                  'collects':[dict(id=22,collection_id=12,product_id=92)] if single else [],
                  'products':products if products is not None else [self.api.product]}[kind]
            return {kind:rows[kw['page']-1:kw['page']]}
        with patch.object(self.api,'read',side_effect=read):
            d.refresh(self.engine)
        return d.catalog()

    def test_brands_price_variants_and_photo_allowlist(self):
        self.v.update(compare_at_price=35000,price=27000)
        self.api.product['variants'].extend([
            dict(self.v,id=87,price=19000,inventory_quantity=0),
            dict(self.v,id=89,price=49000,title='Xanh trong')])
        self.api.product.update(vendor='sensitive-vendor',tags='supplier-tag-name',
            images=[dict(src='https://example.org/private.png'),dict(src=CDN+'wrong.png',product_id=1234),
                    dict(src=CDN+'a.jpg?v=123'),dict(src=CDN+'a.jpg'),dict(src=CDN+'b.jpg?secret=42')])
        p,=self.index()
        self.assertEqual((p['image'],p['back']),(CDN+'a.jpg?v=123',CDN+'b.jpg'))
        self.assertEqual((p['price'],p['compare'],p['kind']),(27000,35000,'accessories'))
        self.assertEqual(p['url'],'/scm-toploader')
        for term in ('supplier','sensitive','SCM-REG','secret','inventory','sku','tags'):
            self.assertNotIn(term,json.dumps(p))
        for category in ('all','sale','toploaders','accessories','scm-exclusive','new-arrivals'):
            self.assertTrue(d.matches(p,dict(category=category,stock='ready',min='27000',max='27000')))
        self.assertTrue(d.matches(p,dict(min='49000',q='xanh')))
        self.assertFalse(d.matches(p,dict(max='19000')))
        self.assertFalse(d.matches(p,dict(stock='order')))
        self.assertFalse(d.single_skus())

    def test_singles_and_private_map(self):
        self.api.product.update(name=TITLE)
        self.v.update(sku='SCM-M4-12345')
        p,=self.index()
        self.assertTrue(p['order'] and p['single'] and p['lead'] and p['quick'])
        self.assertFalse(p['offer'])
        self.assertEqual((p['number'],p['serial'],p['run'],p['season']),('SF-PM','17/25',25,'2025/26'))
        self.assertTrue(d.matches(p,dict(category='single',q='tân binh chữ ký',player='maia',
            brand='panini',set='select',nation='Brasil',run='<=25',type='Auto,RC,Numbered,Parallel',
            stock='order',grade='raw',offer='0',season='2025/26')))
        for f in (dict(run='24'),dict(run='<=24'),dict(team='Brazil'),dict(type='RPA'),
                  dict(stock='ready'),dict(offer='1'),dict(grade='graded'),dict(q='/26')):
            self.assertFalse(d.matches(p,f),f)
        self.v.update(inventory_quantity=0)
        sold,=self.index()
        self.assertFalse(sold['quick'])
        self.assertTrue(d.matches(sold,dict(stock='sold')))
        self.assertEqual(d.single_skus(),{'92':{'88':'SCM-M4-12345'}})
        self.assertNotIn('SCM-M4',json.dumps(sold))

    def test_quick_and_lead_without_publication_flag(self):
        self.assertNotIn('published',self.api.product)
        self.assertFalse(self.index()[0]['quick'])
        self.api.product.update(name=TITLE,tags='single-cards, pre-order')
        p,=self.index()
        self.assertTrue(p['quick'] and p['order'])
        self.assertFalse(p['lead'])
        self.v.update(sku='SCM-R7-12345',inventory_quantity=23)
        p,=self.index()
        self.assertTrue(p['quick'] and p['lead'])
        self.assertNotIn('inventory_quantity',json.dumps(p))
        for key,value in [('price',1),('inventory_quantity',0),('available',False)]:
            with patch.dict(self.v,{key:value}):
                self.assertFalse(self.index()[0]['quick'])
        self.api.product['variants'].append(dict(self.v,id=89,sku='SCM-REG'))
        p,=self.index()
        self.assertFalse(p['quick'] or p['lead'])

    def test_partner_can_disable_offer_or_hide_without_refresh(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,pid,name,price,created,stage,variants)
                VALUES('44','a','abc','def','92','Toploader',35000,?,'published',?)""",
                self.t-120,json.dumps({'88':'SCM-SI-1'}))
        self.v['sku']='SCM-SI-1'
        self.api.product.update(name=TITLE)
        p,=self.index(single=True)
        self.assertTrue(p['single'] and p['offer'])
        with self.db.tx() as tx:d.policy.set_seller(tx,'44',False,'33',self.t)
        self.assertFalse(d.catalog()[0]['offer'])
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_retail_hidden VALUES('92',?,'hidden')",self.t)
        self.assertEqual(d.catalog(),[])
        self.assertFalse(d.single_skus())

    def test_private_rows_filtered_and_no_partial_publication(self):
        products=[self.api.product]
        for i,(key,value) in enumerate([('name','Phí ship Keep Stack'),('sku','SCM-WIN-1234'),
            ('product_type','internal'),('test',True),('requires_shipping',False),
            ('published',False),('sku','XSCM-TOPUP25'),('sku','Xscm-hold-1'),
            ('published_on',None),('published_on',iso(self.t+3600)),('tags','auction'),
            ('sku','SCM-SI-11'),('name','Thanh toán offer riêng'),('sku','SCMO'+'a'*24),
            ('alias','https://invalid.example'),('price',None)],100):
            p=deepcopy(self.api.product)
            v=p['variants'][0]
            v.update(id=i+100,product_id=i)
            p.update(id=i)
            if key in v:v[key]=value
            else:p[key]=value
            products.append(p)
        self.assertEqual([p['id'] for p in self.index(products)],['92'])
        with self.assertRaises(Stop):self.index([self.api.product]*2)
        self.assertEqual([p['id'] for p in d.catalog()],['92'])
        with patch.object(d.time,'monotonic',return_value=d._snapshot[0]+901):
            self.assertEqual(d.catalog(),[])

    def test_aliases_print_run_and_grade(self):
        name='Cristiano Ronaldo – 2022/2023 Topps Finest Auto #A-JV PSA 10 | Man Utd'
        p=dict(title=name,**d.attributes(name))
        self.assertTrue(d.matches(p,dict(q='CR7 MU chữ ký',team='Quỷ đỏ',player='CR7',grade='PSA')))
        self.assertTrue(d.matches(p,dict(grade='Graded')))
        self.assertFalse(p['run'])
        self.assertEqual(p['number'],'A-JV')
        self.assertFalse(d.matches(dict(title='Jamal Musiala'),dict(q='MU')))
        name='João Cancelo – 2025 Topps Chrome /49 | Bồ Đào Nha'
        p=dict(title=name,**d.attributes(name))
        self.assertTrue(d.matches(p,dict(q='joao',nation='Portugal',run='/49')))
        self.assertFalse(d.matches(p,dict(q='/50')))

    def test_grade_in_final_segment_keeps_team_and_nation(self):
        card=d.attributes('Loïs Openda – 2024 Topps Chrome Auto 07/10 | Belgium | PSA 9')
        self.assertEqual((card['grade'],card['serial'],card['nation']),('PSA 9','07/10','Belgium'))
        self.assertTrue(d.matches(card,dict(grade='PSA',type='Auto,Numbered')))
        self.assertEqual(d.attributes('Ronaldo – 2024 Panini | Manchester United | BGS 9.5')['team'],'Manchester United')
        self.assertFalse(d.matches(card,dict(grade='Raw')))

    def test_public_auction_predicate(self):
        lot=dict(shareCode=10045,title=TITLE,category='single',price=83500,bids=4,end=self.t+20)
        self.assertTrue(d.matches_auction(lot,dict(q='#10045',category='auction',type='Auto',
                         player='Pablo',max='83500',run='<=25',stock='available')))
        for f in (dict(stock='order'),dict(stock='ready'),dict(min='83501'),
                  dict(category='sale'),dict(offer='1'),dict(category='box')):
            self.assertFalse(d.matches_auction(lot,f))
        box=dict(lot,category='pack',title='Panini Prizm Auto Hobby Pack')
        self.assertTrue(d.matches_auction(box,dict(category='box',brand='Panini')))
        self.assertFalse(d.matches_auction(box,dict(type='Auto')))
