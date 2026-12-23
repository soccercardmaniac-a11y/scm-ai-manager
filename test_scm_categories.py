"""Offline integration of category choices, auction terms, old drafts and contact-only bidding."""
from unittest import TestCase

import scm_categories
import scm_desk
import scm_ledger
from scm_identity import Stop
import test_scm_desk as desk_tests
from test_scm_desk import cmd
from test_scm_winpay import Fake


class Catalogue(TestCase):
    def setUp(self):
        desk_tests.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.engine.provider=Fake()
        self.write=lambda op,**kw:desk_tests.Desk.write(self,op,**kw)
        self.fields.update(title='1 Box DAKA FC Barcelona Final Whistle 2025–26',opening=0)

    def test_explicit_choice_persists_through_preview_and_open(self):
        lot=self.write('save',**self.fields,category='pack')
        self.write('save',id=lot,rev=1,**self.fields)
        self.write('preview',id=lot,rev=2)
        self.assertEqual(self.db.snapshot()['lots'][0]['category'],'pack')
        self.write('hide',id=lot,rev=3)
        self.write('save',id=lot,rev=4,**self.fields,category='auto')
        self.write('publishSale',id=lot,rev=5)
        self.t+=20
        card=self.db.snapshot()['lots'][0]
        self.assertEqual((card['price'],card['category']),(0,'box'))
        self.assertNotIn('categoryMode',card)
        self.assertEqual(desk_tests.Desk.get(self,lot)['item']['categoryMode'],'auto')
        with self.assertRaises(Stop): self.write('save',id=lot,rev=6,**self.fields,category='other')

    def test_ambiguous_or_bad_choice(self):
        for name,category in [('Gói thẻ DAKA','pack'),('Thẻ lẻ • Messi','single'),
                              ('SCM Toploader 35pt','supplies'),('Hộp đựng thẻ','supplies'),
                              ('1 pack bóng đá','pack'),('Cardboard','other')]:
            self.assertEqual(scm_categories.infer(name),category)
        with self.assertRaises(Stop): self.write('save',**self.fields,category='<script>')
        self.assertEqual(scm_desk.overview(self.engine)['items'],[])

    def test_no_ceiling_without_new_terms(self):
        lot=self.write('save',**self.fields)
        self.write('publishSale',id=lot,rev=1)
        self.t+=15
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_phone VALUES(?,?,?)','222','0900000222',self.t)
        req=cmd('offer',lot=lot,version=0,price=4000)
        with self.assertRaises(Stop) as error:scm_ledger.Engine.handle(self.engine,'222',req)
        self.assertEqual(error.exception.reason,'terms')
        self.assertFalse(self.db.snapshot()['lots'][0]['bids'])
        req.update(terms='responsibility-v1')
        for _ in range(2):scm_ledger.Engine.handle(self.engine,'222',req)
        with self.db.tx() as tx:
            self.assertEqual(len(tx.rows('SELECT * FROM scma_offer_terms')),1)
        self.assertEqual(self.db.snapshot()['lots'][0]['bids'],1)
