"""Synthetic Keep Stack, collection and consultation flows. No network."""
import json
import unittest
from unittest.mock import patch

from scm_identity import Stop
import scm_partner_stack as stack
import scm_shipping_orders as feed
import scm_vault as vault
import test_scm_partner_stack as portal


class Vault(unittest.TestCase):
    def setUp(self):
        w=self.w=portal.Warehouse('test_two_sellers_one_order_no_leakage')
        self.addCleanup(w.doCleanups)
        w.setUp()
        self.engine=w.engine
        self.db=w.db
        self.enterContext(patch.object(stack,'discover_mine'))
        self.batch=self.enterContext(patch.object(feed,'_batch',return_value={}))
        self.card=dict(id='0'*32,name='Autograph',detail='/25',quantity=2,price=200000)

    def request(self,cid,op,/,**fields):
        return vault.handle(self.engine,cid,dict(op='vault'+op,**fields),cid=='111')

    def load(self,cid='222'):
        return self.request(cid,'Load',page=1)

    def seed(self):
        with self.db.tx() as tx:
            stack._insert(tx,'scm','222','retail',dict(id='9999',number='#123',created=self.w.t,
                lines=[dict(name='Thẻ lẻ Auto',variant='',quantity=1)]),'sig','kept')
            return dict(token=tx.one("SELECT token FROM scma_partner_stack WHERE oid='9999'")['token'],pos=0)

    def test_private_manual_cards_and_revision(self):
        self.request('222','Create',**self.card)
        self.assertEqual(self.load('333')['cards'],[])
        self.assertEqual(self.load('111')['cards'],[])
        self.assertEqual(len(self.load()['cards']),1)
        self.assertRaises(Stop,self.request,'222','Create',**self.card)
        self.assertRaises(Stop,self.request,'333','Edit',rev=1,**self.card)
        self.request('222','Edit',rev=1,**dict(self.card,quantity=1))
        self.assertRaises(Stop,self.request,'222','Edit',rev=1,**self.card)
        self.assertEqual(self.load()['cards'][0]['quantity'],1)
        self.assertRaises(Stop,self.request,'333','Remove',rev=2,id=self.card['id'])
        self.request('222','Remove',rev=2,id=self.card['id'])
        self.assertEqual(self.load()['cards'],[])

    def test_bad_inputs(self):
        for updated in [dict(name='<a>'),dict(name=' '),dict(quantity=True),dict(price=-1),
                        dict(cid='111'),dict(owner=True),dict(image='https://example.org/a.jpg')]:
            self.assertRaises(Stop,self.request,'222','Create',**dict(self.card,**updated))
        self.assertRaises(Stop,self.load,None)
        self.assertRaises(Stop,self.request,'222','Load',page=True)
        self.assertRaises(Stop,self.request,'222','Inbox')

    def test_private_receipt(self):
        self.w.complete()
        self.w.receive()
        self.w.line.update(image='https://bizweb.dktcdn.net/100/731/089/products/card.jpg')
        self.w.order.update(total_discounts='10000')
        self.batch.return_value={'1401':feed._project(self.w.order)}
        line=self.load()['items'][0]
        self.assertEqual(line['price'],30000)
        self.assertEqual(line['image'],self.w.line['image'])
        self.assertNotRegex(json.dumps(line),'PRIVATE|SECRET|0900000000|customer|seller')
        self.assertFalse(line['mayAsk'])
        ref=dict(token=line['token'],pos=0)
        self.assertRaises(Stop,self.request,'222','Ask',**ref)
        self.assertRaises(Stop,self.request,'333','Copy',page=1,**ref)
        self.assertEqual(self.load('333')['items'],[])
        self.assertEqual(self.load('111')['items'],[])
        self.request('222','Copy',page=1,**ref)
        self.assertRaises(Stop,self.request,'222','Copy',page=1,**ref)
        self.assertEqual(self.load()['cards'][0]['price'],30000)
        self.w.order['customer']['id']=333
        self.batch.return_value={'1401':feed._project(self.w.order)}
        line=self.load()['items'][0]
        self.assertNotIn('image',line)
        self.assertNotIn('price',line)

    def test_grading_scopes_and_no_side_effects(self):
        ref=self.seed()
        original=self.w.mine()
        self.assertTrue(self.load()['items'][0]['mayAsk'])
        self.assertRaises(Stop,self.request,'333','Ask',**ref)
        self.request('222','Ask',**ref)
        self.assertRaises(Stop,self.request,'222','Ask',**ref)
        row=self.request('111','Inbox')['requests'][0]
        self.assertEqual(row['name'],'Thẻ lẻ Auto')
        key=row['id']
        with self.db.tx() as tx:
            self.assertFalse(list(vault.events(tx,'333',0)))
            self.assertEqual(len(list(vault.events(tx,'111',0,True))),1)
        self.assertRaises(Stop,self.request,'333','Stage',id=key,stage='cancelled')
        self.assertRaises(Stop,self.request,'222','Stage',id=key,stage='seen')
        self.assertRaises(Stop,self.request,'111','Stage',id=key,stage='closed')
        for stage in ('seen','closed'):
            self.request('111','Stage',id=key,stage=stage)
            self.assertEqual(self.load()['items'][0]['enquiry']['stage'],stage)
        self.assertEqual(self.request('111','Inbox')['requests'],[])
        self.assertEqual(self.w.mine(),original)
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT * FROM scma_ship_line'),[])

    def test_cancel_then_ask_again(self):
        ref=self.seed()
        self.request('222','Ask',**ref)
        key=self.request('111','Inbox')['requests'][0]['id']
        self.request('222','Stage',id=key,stage='cancelled')
        self.assertEqual(self.request('111','Inbox')['requests'],[])
        self.assertTrue(self.load()['items'][0]['mayAsk'])
        self.request('222','Ask',**ref)
        self.assertNotEqual(self.request('111','Inbox')['requests'][0]['id'],key)
        self.assertRaises(Stop,self.request,'111','Stage',id=key,stage='seen')

    def test_copy_survives_pickup_token_rotation(self):
        ref=self.seed()
        self.request('222','Copy',page=1,**ref)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_stack SET token=?,state='requested' WHERE token=?",'a'*32,ref['token'])
        snapshot=self.load()
        self.assertTrue(snapshot['items'][0]['copied'])
        self.assertNotIn('source',snapshot['cards'][0])
        self.assertFalse(snapshot['items'][0]['mayAsk'])
        self.assertRaises(Stop,self.request,'222','Copy',page=1,token='a'*32,pos=0)

    def test_stale_request(self):
        ref=self.seed()
        self.request('222','Ask',**ref)
        key=self.request('111','Inbox')['requests'][0]['id']
        with self.db.tx() as tx:tx.do("UPDATE scma_partner_stack SET valid=0 WHERE oid='9999'")
        self.assertEqual(self.load()['items'],[])
        self.assertTrue(self.request('111','Inbox')['requests'][0]['stale'])
        self.assertRaises(Stop,self.request,'111','Stage',id=key,stage='seen')
        self.request('111','Stage',id=key,stage='declined')


if __name__=='__main__':unittest.main()
