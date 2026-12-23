"""Offline migrations for historical receipts and auction payment windows."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_identity
import scm_auctions
from scm_disk import backup, DIR
import test_scm_public as public
from scm_ledger import HOLD, Ledger
from scm_identity import Stop
from test_scm_desk import cmd,proof,KEY,OWNER


class PaymentWindowMigration(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=str(Path(temp.name)/'auction.db')
        self.now=1_800_000_000
        self.old_end=self.now-60
        self.new_end=self.now+60
        legacy=scm_auctions.SCHEMA.replace('deadline-stop IN (43200,86400)','deadline=stop+86400')
        self.assertIn('deadline=stop+86400',legacy)
        with patch.object(scm_auctions,'SCHEMA',legacy):
            db=Ledger(self.path,'')
        with db.tx() as tx:
            for n,(lot,status,stop) in enumerate([('daka-barca','won',self.old_end),
                                                  ('next-box','open',self.new_end)],1):
                tx.do("""INSERT INTO scma_item VALUES(?,?,'',?,?,?,?,1000,'listed',3,?)""",
                      lot,lot,'["'+'a'*64+'"]',self.now-600,stop,5000,self.now-600)
                tx.do("""INSERT INTO scma_sale(rowid,lot,start,stop,opening,status,leader,price,bids,deadline)
                         VALUES(?,?,?,?,5000,?,'222',5000,1,?)""",
                      n*10,lot,self.now-600,stop,status,stop+86400 if status=='won' else None)
                tx.do("INSERT INTO scma_sale_offer VALUES(?,1,'222',9000,?,?,0)",lot,stop-100,lot+'-bid')
                tx.do("INSERT INTO scma_sale_bid VALUES(?,1,'222',5000,?)",lot,stop-100)
            tx.do("INSERT INTO scma_sale_finish VALUES('daka-barca',?,?)",self.now+600,self.old_end)
            tx.do("""INSERT INTO scma_winpay(lot,cid,sku,started,until_ts,state,oid)
                     VALUES('daka-barca','222','WIN-FIXTURE',?,?,'pending','500')""",
                  self.old_end+5,self.now+60)
            tx.do("INSERT INTO scma_void_order VALUES('499','daka-barca',?)",self.old_end+1)
            tx.do("CREATE INDEX extra_owner ON scma_sale(leader,price) WHERE status='won'")
            tx.do("CREATE TRIGGER extra_check AFTER UPDATE ON scma_sale BEGIN SELECT 1; END")
        self.before=self.contents(self.path)

    def contents(self,path):
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
            objects=db.execute("""SELECT name,sql FROM sqlite_master WHERE type IN ('index','trigger')
                                  AND tbl_name='scma_sale' ORDER BY name""").fetchall()
            tables=['scma_item','scma_sale','scma_sale_finish','scma_sale_offer','scma_sale_bid',
                    'scma_winpay','scma_void_order']
            rows={name:db.execute('SELECT rowid,* FROM '+name+' ORDER BY rowid').fetchall() for name in tables}
            refs={name:db.execute('PRAGMA foreign_key_list('+name+')').fetchall() for name in tables}
        return objects,rows,refs

    def test_existing_winner_preserved_and_next_winner_gets_twelve_hours(self):
        ledger=Ledger(self.path,'',clock=lambda:self.now,before_upgrade=backup)
        ledger.bid_mode=True
        self.assertEqual(self.contents(self.path),self.before)
        snapshots=list((Path(self.path).parent/DIR).glob('snapshot-*.sqlite3'))
        self.assertEqual(len(snapshots),1)
        self.assertEqual(self.contents(snapshots[0]),self.before)
        # No new snapshot or table rebuild on reopening an upgraded store.
        Ledger(self.path,'',before_upgrade=lambda *a,**kw:self.fail('unexpected second migration'))
        self.now=self.new_end
        cards={i['id']:i for i in ledger.snapshot('222')['lots']}
        for lot,hours,stop in [('daka-barca',24,self.old_end),('next-box',12,self.new_end)]:
            self.assertTrue(cards[lot]['winner'])
            self.assertEqual((cards[lot]['paymentHours'],cards[lot]['deadline']),(hours,stop+hours*3600))
        self.assertEqual(cards['daka-barca']['orderId'],'500')
        self.now=self.new_end+43200
        with ledger.tx() as tx:
            self.assertEqual(tx.one('PRAGMA foreign_keys')['foreign_keys'],1)
            items=scm_auctions.admin(tx,self.now)
            self.assertEqual((items['daka-barca']['status'],items['daka-barca']['paymentHours']),('won',24))
            self.assertEqual((items['next-box']['status'],items['next-box']['paymentHours']),('expired',12))
            with self.assertRaises(sqlite3.IntegrityError):
                tx.do("UPDATE scma_sale SET deadline=stop+123 WHERE lot='next-box'")
        self.now=self.old_end+86400
        self.assertEqual(ledger.snapshot('222')['lots'][0]['status'],'expired')
        self.assertEqual([i['status'] for i in ledger.snapshot('222')['lots']],['expired','expired'])

    def test_failed_rebuild_rolls_back_every_change(self):
        connect=sqlite3.connect
        def fail_index(*args,**kwargs):
            db=connect(*args,**kwargs)
            def authorize(op,name,*rest):
                if op==sqlite3.SQLITE_CREATE_INDEX and name=='extra_owner':
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK
            db.set_authorizer(authorize)
            return db
        with patch.object(sqlite3,'connect',fail_index),self.assertRaises(sqlite3.DatabaseError):
            Ledger(self.path,'')
        self.assertEqual(self.contents(self.path),self.before)
        with closing(connect(self.path)) as db:
            self.assertIn('deadline=stop+86400',db.execute(
                "SELECT sql FROM sqlite_master WHERE name='scma_sale'").fetchone()[0])
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='scma_sale_upgrade'").fetchone())


class Migration(unittest.TestCase):
    setUp=public.Public.setUp
    tearDown=public.Public.tearDown
    reopen=public.Public.reopen
    make_order=public.Public.make_order
    day_request=public.Public.day_request

    def pending(self,stage='receipt'):
        self.lot=public.mutate(self.engine,OWNER,self.day_request('public'))['id']
        q=self.engine.handle('22',cmd('join',lot=self.lot,method='qr',amount=HOLD))['ticket']
        self.old=q['code']
        self.transfer=self.make_order(self.old,'22')
        order=dict(self.transfer[2],financial_status='pending',paid_on=None)
        self.api.orders=[order]
        self.api.payment=[]
        with self.db.tx() as tx:tx.do("INSERT INTO scma_inline VALUES(?,?)",self.old,stage)
        self.t+=4
        self.db.reconcile(self.old,'501',order,[])
        self.req=cmd('topup',amount=HOLD,lot=self.lot,previous=self.old)
        self.join=cmd('join',amount=HOLD,method='wallet',lot=self.lot,previous=self.old)
        self.assertRaises(Stop,self.engine.handle,'22',self.req)
        self.t=q['expires']+8
        self.db.tick()

    def test_switch_bound_order_only_then_no_duplicate_money(self):
        self.pending()
        view=self.db.snapshot('22')
        self.assertTrue(view['lots'][0]['intent']['legacySwitch'])
        self.assertTrue(view['lots'][0]['topupReady'])
        self.assertNotIn(self.old,str(self.db.snapshot('33')))
        self.assertRaises(Stop,self.engine.handle,'33',self.req)
        self.assertRaises(Stop,self.engine.handle,'22',dict(self.req,previous='wrong'))
        self.assertRaises(Stop,self.engine.handle,'22',dict(self.req,previous=None))
        self.assertRaises(Stop,self.db.command,'22',self.req)
        self.assertRaises(Stop,self.engine.handle,'22',self.join)
        t=self.engine.handle('22',self.req)['ticket']
        self.assertNotEqual(t['code'],self.old)
        self.engine.handle('22',dict(op='checkout',code=t['code']))
        new=self.make_order(t['code'],'22',502,702)
        self.t+=4
        self.db.reconcile(*new)
        self.assertRaises(Stop,self.engine.handle,'22',dict(self.join,previous=None))
        self.assertEqual(self.db.snapshot('22')['wallet']['free'],HOLD)
        for _ in range(2):
            out=self.engine.handle('22',self.join)
            self.assertTrue(out['lots'][0]['held'])
        # Old delayed proof can never double-fund or auto-bid.
        self.db.reconcile(*self.transfer)
        view=self.db.snapshot('22')
        self.assertEqual(view['wallet']['free'],0)
        self.assertEqual(view['wallet']['held'],HOLD)
        self.assertEqual(view['lots'][0]['bids'],0)
        self.assertEqual(public.overview(self.engine)['review'][0]['code'],self.old)
        self.t=view['lots'][0]['end']
        self.assertEqual(self.db.snapshot('22')['wallet']['free'],HOLD)

    def test_cannot_switch_if_order_already_paid_or_wrong_buyer(self):
        self.pending()
        orig=self.api.orders[0]
        for o in (self.transfer[2],dict(orig,customer={'id':33}),dict(orig,note='other')):
            self.api.orders=[o]
            self.assertRaises(Stop,self.engine.handle,'22',self.req)
        self.assertIsNone(self.db.snapshot('22')['wallet']['topup'])
        self.assertFalse(self.api.writes)

    def test_image_success_never_offers_switch(self):
        self.pending('image')
        self.assertNotIn('legacySwitch',self.db.snapshot('22')['lots'][0]['intent'])
        self.assertRaises(Stop,self.engine.handle,'22',self.req)

    def test_signed_http_checkout(self):
        lot=public.mutate(self.engine,OWNER,self.day_request('public'))['id']
        app=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_identity.install(app,'test',KEY,self.engine.info,self.engine)
        with TestClient(app.streamable_http_app()) as c:
            def send(**req):return c.post('/scm/auction/v1',json=req,headers={'origin':scm_identity.HOST})
            req=cmd('topup',amount=HOLD,lot=lot)
            self.assertFalse(send(**req).is_success)
            self.assertFalse(send(**cmd('join',lot=lot,method='qr',amount=HOLD,proof=proof('22'))).is_success)
            r=send(**req,proof=proof('22')).json()
            self.assertTrue(r['verified'])
            self.assertTrue(r['lots'][0]['topupReady'])
            self.assertEqual(r['wallet']['topup'],r['ticket'])
            code=r['ticket']['code']
            self.assertFalse(send(op='directQR',proof=proof('22'),code=code).is_success)
            self.assertFalse(send(op='checkout',proof=proof('33'),code=code).is_success)
            self.assertFalse(self.api.writes)
            r=send(op='checkout',proof=proof('22'),code=code).json()
            self.assertTrue(r['ready'] and r['verified'])
            self.assertEqual(self.db.snapshot('22')['wallet']['free'],0)
