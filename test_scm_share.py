"""Local link and preview lifecycle. All orders, photos and auctions are synthetic."""
import base64
import sqlite3
import unittest
from contextlib import closing

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_auctions as sale
import scm_desk as desk
from scm_identity import Stop
from scm_ledger import Ledger
from test_scm_desk import KEY, PHOTO, T
import test_scm_sale_desk


class Share(unittest.TestCase):
    fixtures=test_scm_sale_desk.SaleDesk
    setUp=fixtures.setUp
    tearDown=fixtures.tearDown
    write=fixtures.write
    start=fixtures.start
    bid=fixtures.bid

    def code(self,lot,user=None):
        return next((i.get('shareCode') for i in self.db.snapshot(user)['lots'] if i['id']==lot),None)

    def test_native_link_and_cover_while_public(self):
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        desk.install(srv,KEY,self.engine,self.info)
        with TestClient(srv.streamable_http_app()) as client:
            url='/scm/auction/share/10001.jpg'
            lot=self.write('save',**self.fields)
            self.assertEqual(client.get(url).status_code,404)
            self.write('preview',id=lot,rev=1)
            self.assertEqual(self.code(lot),10001)
            self.assertIsNone(desk.example(self.db))
            raw=base64.b64decode(PHOTO)
            image=client.get(url)
            self.assertEqual(image.status_code,200)
            self.assertEqual(image.content,raw)
            self.assertEqual(image.headers['content-type'],'image/jpeg')
            self.assertEqual(image.headers['cache-control'],'public, max-age=120')
            head=client.head(url)
            self.assertEqual(head.status_code,200)
            self.assertFalse(head.content)
            self.assertEqual(int(head.headers['content-length']),len(raw))
            self.write('hide',id=lot,rev=2)
            self.assertIsNone(self.code(lot))
            self.assertEqual(client.get(url).status_code,404)
            self.write('publishSale',id=lot,rev=3)
            self.assertEqual(self.code(lot),10001)
            self.assertEqual(client.get(url).content,raw)
            self.assertIsNone(desk.example(self.db))
            self.t=T+10
            self.assertEqual(desk.example(self.db),10001)
            self.write('cancel',id=lot,bids=0,participants=0)
            self.assertIsNone(self.code(lot))
            self.assertEqual(client.get(url).status_code,404)
            self.assertIsNone(desk.example(self.db))

    def test_never_advance_or_share_winner_only_history(self):
        lot=self.start()
        code=self.code(lot)
        self.bid(lot)
        self.t=self.fields['stop']+sale.PAYMENT_SECONDS
        self.assertRaises(Stop,desk.public_cover,self.db,code)
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT status FROM scma_sale WHERE lot=?',lot)['status'],'open')
        self.assertIsNone(self.code(lot))
        win=self.db.snapshot('222')['lots'][0]
        self.assertTrue(win['winner'])
        self.assertNotIn('shareCode',win)
        self.assertRaises(Stop,desk.public_cover,self.db,code)

    def test_code_persists_on_migration_and_restart(self):
        first=self.start()
        with self.db.tx() as tx:
            tx.do('DROP TRIGGER scma_share_on_publish')
            tx.do('DROP TABLE scma_share')
        def reopen():
            self.db=self.engine.db=Ledger(self.db.path,'',clock=lambda:self.t)
            self.db.bid_mode=self.db.live=True
        reopen()
        number=self.code(first)
        self.assertEqual(number,10001)
        second=self.start()
        self.assertEqual(self.code(second),10002)
        with closing(sqlite3.connect(self.db.path)) as db:db.execute('VACUUM')
        reopen()
        self.assertEqual(self.code(first),number)
        self.assertEqual(self.code(second),10002)
        self.assertEqual(desk.example(self.db),10002)
        self.assertEqual(self.code(self.start()),10003)
        for bad in ['010001',10000,'+10001','10001.jpg','1e4',100000000,'１２３４５',True]:
            self.assertRaises(Stop,desk.public_cover,self.db,bad)

    def test_expired_preview_and_unsold_lot_disappear(self):
        preview=self.write('save',**self.fields)
        self.write('preview',id=preview,rev=1)
        number=self.code(preview)
        lot=self.start()
        code=self.code(lot)
        self.t=self.fields['stop']
        self.assertRaises(Stop,desk.public_cover,self.db,number)
        self.assertEqual(self.code(lot),code)
        self.assertEqual(desk.public_cover(self.db,code),base64.b64decode(PHOTO))
        self.t+=sale.DAY
        self.assertIsNone(self.code(lot))
        self.assertRaises(Stop,desk.public_cover,self.db,code)
