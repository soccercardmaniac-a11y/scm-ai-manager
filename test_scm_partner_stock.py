"""Real ledger transactions, simulated Sapo, no live sellers, payments or inventory."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch
import uuid

import scm_auctions as sales
import scm_desk as desk
import scm_partner as partner
import scm_partner_catalog as catalog
import scm_partner_stock as stock
from scm_identity import Stop
from test_scm_desk import OWNER, PHOTO, cmd
import test_scm_partner_catalog as fixture


def key():
    return str(uuid.uuid4())


class Stock(TestCase):
    create=fixture.Catalog.create

    def setUp(self):
        fixture.Catalog.setUp(self)
        fixture.Catalog.setup_singles(self)
        self.db.bid_mode=self.db.live=True

    def lot(self,cid='25',**changes):
        req=dict(key=key(),title='Thẻ sưu tầm',category='single',photos=[PHOTO],
                 start=None,stop=self.t+300,opening=1000,stockCode='a-1')
        return partner._create_lot(self.engine,cid,{**req,**changes})['id']

    def write(self,op,**fields):
        return desk.mutate(self.engine,OWNER,cmd(op,**fields))['id']

    def test_private_code_and_batch_inventory(self):
        for bad in (None,True,12,'','_-. ','‑','Á1','x'*49,'a/b','雪','A\x00B'):
            self.assertRaisesRegex(Stop,'stock_code',self.create,'25',stockCode=bad)
            self.assertRaisesRegex(Stop,'stock_code',self.lot,stockCode=bad)
        self.assertFalse(self.api.requests)
        payload=dict(variants=[dict(stock=2,label='PSA 9'),dict(stock=6,label='PSA 10')],
                     stockCode='  BIN_10-x.2  ')
        answer=self.create('25',**payload)
        self.assertEqual(self.create('25',**payload),answer)
        self.assertRaisesRegex(Stop,'duplicate',self.create,'25',stockCode='B12')
        self.assertEqual([v['inventory_quantity'] for v in self.api.products[2]['variants']],[2,6])
        self.assertNotIn('BIN_10',str(self.api.products))
        with self.db.tx() as tx:
            self.assertEqual(catalog.list_products(tx,'25')[0]['stockCode'],'BIN_10-X.2')
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot,stockCode='bin 10x2')
        self.lot('26',stockCode='bin 10x2')
        self.assertNotIn('stockCode',str(self.db.snapshot()['lots']))

    def test_scheduled_auction_blocks_retail_and_other_auctions(self):
        lot=self.lot(start=self.t+120)
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot,title='Autograph')
        self.assertFalse(self.api.requests)
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT lot FROM scma_partner_lot'),[dict(lot=lot)])
            self.assertEqual(tx.rows('SELECT token FROM scma_partner_product'),[])
            sales.cancel(tx,lot,0,0,self.t)
        next_lot=self.lot()
        self.t+=301
        with self.db.tx() as tx:
            sales.advance(tx,self.t)
            self.assertEqual(tx.one('SELECT status FROM scma_sale WHERE lot=?',next_lot)['status'],'empty')
        self.assertTrue(self.create('25')['published'])

    def test_accidental_duplicate_identical_title_and_photos(self):
        self.create('25')
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot,title='The Yamal-2025',stockCode='copy-2')
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25',key=key(),stockCode='copy-3')
        self.lot(stockCode='copy-2',title='Khác')

    def test_legacy_auction_matches_by_title_or_photo_and_releases(self):
        lot=self.lot()
        with self.db.tx() as tx:
            tx.do('DELETE FROM scma_partner_stock WHERE lot=?',lot)
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25',stockCode='B99')
        with self.db.tx() as tx:
            sales.cancel(tx,lot,0,0,self.t)
        self.create('25')
        with self.db.tx() as tx:
            tx.do("DELETE FROM scma_partner_stock WHERE cid='25'")
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot,title='THE Yamal-2025',stockCode='B2')
        self.lot('26',title='THE Yamal-2025',stockCode='B2')

    def test_preflight_race_auction_wins_no_external_writes(self):
        read=self.api.read
        def before(c,path,**args):
            if path=='products.json' and args.get('page')==1:self.lot()
            return read(c,path,**args)
        with patch.object(self.api,'read',before):
            self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')
        self.assertFalse(self.api.requests)
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')

    def test_ambiguous_product_write_stays_locked(self):
        def before(path):
            if path=='products.json':
                self.assertRaisesRegex(Stop,'stock_conflict',self.lot)
        self.api.before=before
        self.api.interrupt='products.json'
        self.assertRaisesRegex(Stop,'service',self.create,'25')
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot)
        result=self.create('25')
        self.assertTrue(result['published'])
        self.assertEqual(self.api.requests.count(('POST','products.json')),1)
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot)

    def test_pre_upgrade_timeout_recovers_once_with_explicit_code(self):
        self.api.interrupt='products.json'
        self.assertRaisesRegex(Stop,'service',self.create,'25')
        _,values,_,_,hashes=catalog._validate(self.input,'single')
        values.pop('stockCode')
        with self.db.tx() as tx:
            tx.do("DELETE FROM scma_partner_stock WHERE cid='25'")
            tx.do("UPDATE scma_partner_product SET digest=? WHERE cid='25'",catalog._digest(values,hashes))
        self.assertRaisesRegex(Stop,'duplicate',self.create,'25',price=22000)
        self.assertTrue(self.create('25')['published'])
        self.assertRaisesRegex(Stop,'duplicate',self.create,'25',stockCode='B2')
        self.assertEqual(self.api.requests.count(('POST','products.json')),1)
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot)

    def test_concurrent_auction_claims_only_one_commits(self):
        def attempt(n):
            try:return self.lot(title=f'Card {n}')
            except Stop as exc:return exc.reason
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(attempt,range(3)))
        self.assertEqual(results.count('stock_conflict'),2)
        with self.db.tx() as tx:
            self.assertEqual(len(tx.rows('SELECT * FROM scma_sale')),1)
            self.assertEqual(len(tx.rows('SELECT * FROM scma_partner_stock')),1)

    def win(self):
        lot=self.lot()
        with self.db.tx() as tx:
            sales.place(tx,'222',dict(key=key(),price=1000,version=0,lot=lot),self.t)
            self.t+=300
            sales.advance(tx,self.t)
            return dict(id=lot,rev=2,customer='222',price=1000,
                        deadline=self.t+sales.PAYMENT_SECONDS,banApplies=False)

    def test_won_and_paid_remain_locked(self):
        win=self.win()
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sale SET status='paid' WHERE lot=?",win['id'])
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot)
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')

    def test_unpaid_only_transfers_to_reviewed_relist(self):
        win=self.win()
        self.t=win['deadline']
        with self.db.tx() as tx:sales.advance(tx,self.t)
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')
        self.write('confirmUnpaid',checkedPayment=True,**win)
        self.assertRaisesRegex(Stop,'stock_conflict',self.lot)
        draft=self.write('relist',**win)
        with self.db.tx() as tx:
            self.assertEqual(stock.lot_code(tx,draft),'A-1')
            stock.check_publish(tx,draft)
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')
        self.write('archive',id=draft,rev=1)
        self.create('25')
        self.write('restore',id=draft,rev=2)
        self.assertRaisesRegex(Stop,'stock_conflict',self.write,'preview',id=draft,rev=3)

    def test_late_payment_invalidates_archived_relist_release(self):
        win=self.win()
        self.t=win['deadline']
        self.write('confirmUnpaid',checkedPayment=True,**win)
        draft=self.write('relist',**win)
        self.write('archive',id=draft,rev=1)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sale SET status='paid' WHERE lot=?",win['id'])
        self.assertRaisesRegex(Stop,'stock_conflict',self.create,'25')
        self.assertFalse(self.api.requests)
