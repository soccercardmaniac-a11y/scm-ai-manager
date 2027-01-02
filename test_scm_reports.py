"""Read-only snapshots and real SCM payment validation against isolated test ledgers."""
from contextlib import nullcontext
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import time

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

from scm_identity import HOST, Stop
from scm_ledger import Ledger
import scm_reports as reports
import scm_winpay
import test_scm_winpay as auctions


def register():
    cards = {f'SCGR{i}':dict(player='Joško Gvardiol', series='2023/24 Finest',
             insert='Blue '+str(i)+'/25', grade=grade, code=f'SCGR{i}', notes='secret')
             for i,grade in enumerate(['9','9','9.5','10','10'],start=1)}
    cards['SCGR6'] = dict(cards['SCGR1'], insert='Red /25')
    cards['SCGR7'] = dict(cards['SCGR1'], series='2024/25 Finest')
    return SimpleNamespace(lock=threading.RLock(), cards=cards, hidden={'SCGR4'}, pending={'SCGR5':{}},
                           revision='1', version='1', updated=1700000000)


class Grades(unittest.TestCase):
    def test_exact_match_and_pending(self):
        pop = reports.Population()
        registry = register()
        get = lambda code: pop.query(registry,dict(kind='population',code=code))['items']
        self.assertEqual(get('#SCGR1'),[dict(player='Joško Gvardiol',series='2023/24 Finest',
            insert='Blue /25',total=3,grades={'9':2,'9.5':1},same=2,higher=1,grade='9')])
        self.assertEqual(get('4'),[])
        self.assertEqual(get('5'),[])
        registry.revision='2'
        registry.pending={}
        self.assertEqual(get('2')[0]['higher'],2)
        self.assertEqual(get('3')[0]['total'],4)
        self.assertEqual(reports._parallel('Chrome 2023/24 #07/49'),'Chrome 2023/24 /49')

    def test_route(self):
        server=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        reports.install(server,SimpleNamespace(grade_registry=register()))
        url='/scm/reports'
        with TestClient(server.streamable_http_app()) as client:
            self.assertEqual(client.post(url,json={}).status_code,403)
            client.headers.update({'origin':HOST})
            self.assertEqual(client.options(url).status_code,204)
            data=dict(kind='population',q='josko Blue',page=0)
            res=client.post(url,json=data)
            self.assertEqual(res.status_code,200)
            self.assertEqual(res.headers['access-control-allow-origin'],HOST)
            self.assertEqual(res.headers['cache-control'],'no-store')
            self.assertEqual(res.json()['total'],2)
            self.assertNotIn('SCGR',res.text)
            self.assertNotIn('secret',res.text)
            for bad in ({'page':-1},{'page':False},{'code':'SCGR1'},{'q':None},{'order':{}}):
                self.assertEqual(client.post(url,json={**data,**bad}).status_code,400)
            self.assertEqual(client.post(url,json=dict(data,q='x'*1400)).status_code,413)


class PaidSales(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=Ledger(temp.name+'/demo','')
        self.title='Joško Gvardiol – 2023/24 Finest | Man City'
        self.products=[dict(single=True,id='95',title=self.title,order=True)]
        self.skus={'95':{'101':'SCM-M4-0001'}}
        self.line=dict(product_id=95,variant_id=101,quantity=1,price='280000.00',
                       sku='SCM-M4-0001',requires_shipping=True,title=self.title)
        self.order=dict(id=10001,currency='VND',source_name='web',financial_status='paid',
                        created_on='2025-01-01T17:30:00Z',cancelled_on=None,test=False,
                        total_discounts=0,discount_codes=[],total_price=300000,refunds=[],
                        shipping_lines=[dict(price=20000)],line_items=[self.line],
                        email='private@example.org',customer={'id':1234},note='Private note')
        self.now=int(time.time())

    def view(self,*orders):
        return [r for key,r in reports._collect(self.db,orders,self.products,self.skus,self.now)]

    def test_retail_privacy(self):
        self.assertEqual(self.view(self.order),[dict(channel='retail',price=280000,
            title=self.title,date='2025-01-02')])
        self.assertEqual(self.view(self.order,self.order),[])
        self.assertFalse(self.view(self.order,dict(self.order,financial_status='refunded')))
        self.products[0]['single']=False
        self.assertFalse(self.view(self.order))

    def test_reject_unclear(self):
        for change in (dict(financial_status='partially_paid'),dict(financial_status='pending'),
                       dict(note='Đơn thử'),dict(source_name='pos'),dict(test=True),dict(tags='test'),
                       dict(returns=[{}]),dict(refunds=[{}]),dict(cancelled_on='2025-02-01T00:00:00Z'),
                       dict(total_discounts=1),dict(total_price=123),dict(total_outstanding=1),
                       dict(discount_codes=[{'code':'SCMO'+'B'*24}]),dict(_offer_tag='private')):
            with self.subTest(change=change):
                self.assertFalse(self.view(dict(self.order,**change)))
        for change in (dict(price=0),dict(total_discount=100),dict(returned_quantity=1),
                       dict(variant_id=1),dict(sku='SCM-WIN-'+'A'*24),dict(title='Phí ship'),
                       dict(is_gift=True),dict(product_id=100742234),dict(order_id='11')):
            with self.subTest(change=change):
                self.assertFalse(self.view(dict(self.order,line_items=[dict(self.line,**change)])))
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_buy_offer(id,cid,product,variant,title,option,url,image,listed,
                   price,state,side,rev,created,updated,expires,oid)
                   VALUES('deal','1234','95','101','hidden','','','',300000,280000,
                          'paid','buyer',1,1,1,1,'10001')""")
        self.assertFalse(self.view(self.order))

    def test_sales_paging_and_failure(self):
        calls=[]
        def read(client,path,limit,page):
            calls.append((path,limit,page))
            return {'orders':[dict(self.order,id=page*100+i) for i in range(100)]}
        engine=SimpleNamespace(db=self.db,provider=SimpleNamespace(client=nullcontext,read=read))
        req=dict(kind='sales',q='josko',channel='retail',page=0)
        with patch.object(reports,'_sales',None),patch('scm_discovery.catalog',return_value=self.products), \
             patch('scm_discovery.single_skus',return_value=self.skus):
            self.assertTrue(reports.refresh(engine))
            self.assertEqual(calls,[('orders.json',100,1),('orders.json',100,2)])
            self.assertEqual(reports.sales(req)['total'],200)
            self.assertEqual(len(reports.sales(dict(req,page=19))['items']),10)
            self.assertFalse(reports.sales(dict(req,channel='auction'))['items'])
            self.assertEqual(len(calls),2)
            with patch('scm_reports.time.time',return_value=time.time()+1000):
                self.assertRaises(Stop,reports.sales,req)
            engine.provider.read=None
            self.assertRaises(Stop,reports.refresh,engine)
            self.assertRaises(Stop,reports.sales,req)

    def test_verified_auction(self):
        fixture=auctions.Payment()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        order,_=fixture.rows(True)
        order['line_items'][0]['product_id']=10
        query=lambda o: reports._collect(fixture.db,[o],[],{},fixture.t)
        self.assertFalse(query(order))
        scm_winpay.sweep(fixture.engine)
        self.assertEqual(fixture.won()['status'],'paid')
        row=query(order)[0][1]
        self.assertEqual(set(row),{'title','channel','price','date'})
        self.assertEqual(row['channel'],'auction')
        self.assertEqual(row['price'],order['line_items'][0]['price'])
        self.assertFalse(query(dict(order,customer={'id':333})))
        self.assertFalse(query(dict(order,refunds=[{}])))
        with fixture.db.tx() as tx:
            tx.do("UPDATE scma_win_receipt SET match_state='review'")
        self.assertFalse(query(order))


if __name__=='__main__':
    unittest.main()
