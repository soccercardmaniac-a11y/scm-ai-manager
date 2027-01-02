"""SCM discovery, real identity checks and private in-site notification tests.
Uses a temporary ledger and synthetic products. Never calls Sapo or sends messages.
"""
import sys
from types import SimpleNamespace
import unittest
import uuid
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_collector as collector
import scm_desk
import scm_discovery as discovery
import scm_identity as auth
import scm_notices
from test_scm_partner import sign
import test_scm_desk as fixture


URL='/scm/collect'
KEY=fixture.KEY


class Collector(unittest.TestCase):
    def setUp(self):
        fixture.Desk.setUp(self)
        self.db.bid_mode=True
        self.cid=str(1000+uuid.uuid4().int%10**9)
        self.other=str(int(self.cid)+1)
        self.cards=[self.card('101'),self.card('102',available=False),
                    self.card('103',player='Bobby Zamora',run=49,price=180000)]
        self.enterContext(patch.object(discovery,'catalog',return_value=self.cards))

    def card(self,pid,player='Pablo Maia',**fields):
        row=dict(id=pid,title=player+' – 2025/26 Panini Select Auto',price=190000,
                 available=True,order=False,created=self.t-20,single=True,player=player,run=25,
                 categories=['single','trading-cards'],types=['Auto'],grade='raw')
        row.update(fields)
        row['search']=discovery.search_text(row)
        return row

    def call(self,op,*,who=None,**fields):
        data=dict(op=op,proof=sign(who or self.cid),**fields)
        return collector.handle(self.engine,KEY,data)

    def notices(self,who=None,op='list',**fields):
        return scm_notices.handle(KEY,self.engine,dict(op=op,proof=sign(who or self.cid),**fields))

    def search(self,**fields):
        return collector.handle(self.engine,KEY,dict(op='search',filters=fields))['ids']

    def test_authentication_and_account_boundaries(self):
        for proof in (None,{},fixture.proof(),dict(challenge='expired',responses=[])):
            with self.assertRaisesRegex(auth.Stop,'session'):
                collector.handle(self.engine,KEY,dict(op='mine',proof=proof))
        self.assertRaises(auth.Stop,self.call,'mine',cid=self.other)
        self.assertRaises(auth.Stop,self.call,'follow',kind='card',ref='101',owner=True)
        self.assertRaises(auth.Stop,self.call,'vaultInbox')
        self.assertEqual(self.call('vaultInbox',who=fixture.OWNER),{'requests':[]})
        self.assertFalse(self.call('vaultLoad',page=1)['owner'])
        self.db.bid_mode=False
        self.assertRaisesRegex(auth.Stop,'service',self.call,'mine')

    def test_favourites_are_idempotent_private_and_not_subscriptions(self):
        saved=self.call('follow',kind='card',ref='101')
        self.t+=4
        self.assertEqual(saved,self.call('follow',kind='card',ref='101'))
        self.assertEqual(saved['items'],[dict(kind='card',ref='101',filters={},at=self.t-4)])
        self.assertFalse(self.notices()['items'])
        self.assertEqual(self.call('mine',who=self.other),{'items':[]})
        self.call('unfollow',who=self.other,kind='card',ref='101')
        self.assertEqual(self.call('mine'),saved)
        for ref in ('0','0101','10000000000000','',101,{},'../101'):
            self.assertRaises(auth.Stop,self.call,'follow',kind='card',ref=ref)
        self.assertRaisesRegex(auth.Stop,'unavailable',self.call,'follow',kind='card',ref='900')
        self.cards.clear()
        self.assertEqual(self.call('unfollow',kind='card',ref='101'),{'items':[]})

    def test_quota_rolls_back_only_the_extra_subscription(self):
        with patch.dict(collector.LIMITS,card=1):
            saved=self.call('follow',kind='card',ref='101')
            self.assertRaisesRegex(auth.Stop,'limit',self.call,'follow',kind='card',ref='103')
            self.assertEqual(self.call('mine'),saved)
            self.assertEqual(len(self.call('follow',kind='card',ref='103',who=self.other)['items']),1)

    def test_public_filter_combinations_and_input_checks(self):
        self.assertEqual(self.search(q='Chữ ký',player='  Maia  ',run='<=25',stock='ready',
                                     min='190000',max='190000',category='single',type='Auto'),['101'])
        self.assertEqual(self.search(stock='sold'),['102'])
        self.assertEqual(self.search(q='Bobby',max='180000'),['103'])
        self.assertEqual(self.search(q='/25',max='179999'),[])
        for fields in [dict(min='100',max='1'),dict(max='-1'),dict(q='x'*121),dict(q='abc\n'),
                       dict(q=[]),dict(account='123'),dict(run='Any'),dict(run='/0'),
                       dict(run='1234567'),dict(offer=True)]:
            self.assertRaises(auth.Stop,self.search,**fields)
        self.assertRaises(auth.Stop,self.call,'follow',kind='search',filters={'category':'all'})
        self.assertRaises(auth.Stop,self.call,'follow',kind='search',filters={'q':' '})

    def test_empty_catalog_preserves_preferences_and_does_not_imply_zero_results(self):
        fav=self.call('follow',kind='card',ref='101')
        self.cards.clear()
        self.assertRaisesRegex(auth.Stop,'starting',self.search,q='Maia')
        self.assertEqual(self.call('mine'),fav)
        self.assertRaises(auth.Stop,self.call,'follow',kind='card',ref='102')

    def test_saved_search_opt_in_new_stock_dedupe_and_unsubscribe(self):
        first=self.call('follow',kind='search',filters=dict(player='  Maia ',run='/25'))
        self.t+=1
        self.assertEqual(first,self.call('follow',kind='search',filters=dict(run='/25',player='Maia')))
        self.call('follow',kind='search',filters=dict(q='Pablo'))
        self.cards.extend([self.card('104',created=self.t+1),
                           self.card('105',created=self.t+1,available=False),
                           self.card('106',created=self.t+1,player='Bobby Zamora')])
        self.assertEqual(self.notices(),dict(items=[],unread=0))
        self.t+=2
        note,=self.notices()['items']
        self.assertEqual(note['target'],'/account#scm-saved-104')
        self.assertEqual(note['kind'],'discovery')
        self.assertEqual(self.notices(self.other),dict(items=[],unread=0))
        self.notices(self.other,'read',ids=[note['id']])
        self.assertEqual(self.notices()['unread'],1)
        self.assertEqual(self.notices(op='read',ids=[note['id']])['unread'],0)
        for subscription in self.call('mine')['items']:
            self.call('unfollow',kind='search',ref=subscription['ref'])
        self.assertEqual(self.notices()['items'],[])

    def test_public_active_lots_respect_card_filters_and_exclude_retail_fields(self):
        self.db.live=True
        card=dict(shareCode=10012,title='Pablo Maia – Panini Select Auto 17/25 | Brazil',
                  category='single',price=150000,image='/cover.jpg',bids=2,end=self.t+360)
        box=dict(card,shareCode=10013,title='Hobby Box',category='box')
        def lots(**filters):
            return collector.handle(self.engine,KEY,dict(op='lots',filters=filters))['lots']
        featured=SimpleNamespace(read_lots=lambda db,now:[card,box])
        with patch.dict(sys.modules,scm_featured=featured):
            self.assertEqual(lots(player='Maia',run='/25',max='150000'),[card])
            self.assertEqual(lots(q='10013'),[box])
            self.assertFalse(lots(stock='ready'))
            self.assertFalse(lots(offer='1'))
            self.assertFalse(lots(category='single',max='120000'))

    def test_auction_favourite_is_private_and_separate_from_reminder(self):
        self.db.live=True
        self.engine.provider=object()
        lot=fixture.Desk.write(self,'save',**dict(self.fields,stop=self.t+1800))
        fixture.Desk.write(self,'publishSale',id=lot,rev=1)
        with self.db.tx() as tx:
            ref=str(tx.one("SELECT id FROM scma_share WHERE lot=?",lot)['id']+scm_desk.SHARE_OFFSET)
        self.t+=1250
        saved=self.call('follow',kind='lot',ref=ref)
        self.assertEqual(saved['items'],[dict(kind='lot',ref=ref,filters={},at=self.t)])
        self.assertEqual(saved,self.call('follow',kind='lot',ref=ref))
        self.assertEqual(self.call('mine',who=self.other)['items'],[])
        self.assertRaises(auth.Stop,self.call,'unfollow',kind='card',ref='lot:'+ref)
        self.assertEqual(self.notices()['items'],[])
        self.assertEqual(len(self.call('follow',kind='sale',ref=ref)['items']),2)
        self.assertEqual(self.call('unfollow',kind='lot',ref=ref)['items'][0]['kind'],'sale')
        self.assertEqual(len(self.notices()['items']),1)
        self.call('follow',kind='lot',ref=ref)
        self.assertEqual(self.call('unfollow',kind='sale',ref=ref),saved)
        self.t+=600
        self.assertRaisesRegex(auth.Stop,'closed',self.call,'follow',kind='lot',ref=ref)
        self.assertEqual(self.call('unfollow',kind='lot',ref=ref)['items'],[])

    def test_watched_auction_only_in_last_ten_minutes(self):
        self.db.live=True
        self.engine.provider=object()
        lot=fixture.Desk.write(self,'save',**dict(self.fields,stop=self.t+1800))
        fixture.Desk.write(self,'publishSale',id=lot,rev=1)
        with self.db.tx() as tx:
            ref=str(tx.one("SELECT id FROM scma_share WHERE lot=?",lot)['id']+scm_desk.SHARE_OFFSET)
        self.assertRaisesRegex(auth.Stop,'closed',self.call,'follow',kind='sale',ref=ref)
        self.t+=100
        self.assertEqual(self.call('follow',kind='sale',ref=ref)['items'][0]['ref'],ref)
        self.assertEqual(self.notices()['items'],[])
        self.t+=1100
        note,=self.notices()['items']
        self.assertEqual(note['target'],'/dau-gia?page='+ref)
        self.assertEqual(note['kind'],'bid')
        self.assertEqual(self.notices(self.other)['items'],[])
        self.t+=600
        self.assertEqual(self.notices()['items'],[])
        self.assertRaisesRegex(auth.Stop,'closed',self.call,'follow',kind='sale',ref=ref)
        self.assertEqual(self.call('unfollow',kind='sale',ref=ref)['items'],[])

    def test_endpoint_origin_body_size_and_no_private_caching(self):
        app=FastMCP('test',stateless_http=True,json_response=True)
        with patch.object(collector,'Thread'):
            collector.install(app,KEY,self.engine)
        with TestClient(app.streamable_http_app()) as client:
            self.assertEqual(client.post(URL,json={'op':'mine'}).status_code,403)
            client.headers.update({'origin':auth.HOST})
            self.assertEqual(client.options(URL).status_code,204)
            self.assertEqual(client.post(URL,json={'op':'mine'}).status_code,401)
            self.assertEqual(client.post(URL,content='{}').status_code,415)
            self.assertEqual(client.post(URL,json={'op':'search','filters':dict(q='a'*8300)}).status_code,413)
            response=client.post(URL,json=dict(op='mine',proof=sign(self.cid)))
            self.assertEqual(response.json(),{'items':[]})
            self.assertIn('no-store',response.headers['cache-control'])
            self.assertEqual(response.headers['access-control-allow-origin'],auth.HOST)
            self.assertNotIn(KEY,response.text)
            self.assertEqual(client.get(URL).json(),self.cards)


if __name__=='__main__':unittest.main()
