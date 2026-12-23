"""Offline product attributes, publishing and draft round trips."""
from unittest import TestCase
import scm_desk as desk
from scm_identity import Stop
import test_scm_sale_desk
import test_scm_nonpayment


class Details(TestCase):
    fixture=test_scm_sale_desk.SaleDesk
    setUp=fixture.setUp
    tearDown=fixture.tearDown
    write=fixture.write
    start=fixture.start

    def test_product_visibility(self):
        spec=dict(boxes=2,packs=6,cards=4,notes='Nội dung ngẫu nhiên.')
        lot=self.write('save',**self.fields,specs=spec)
        self.assertFalse(self.db.snapshot()['lots'])
        self.assertEqual(desk.detail(self.db,dict(id=lot))['item']['specs'],spec)
        self.write('preview',id=lot,rev=1)
        guest=self.db.snapshot()['lots'][0]
        self.assertEqual(guest['specs'],spec)
        self.assertEqual(desk.detail(self.db,dict(id=lot))['item']['shareCode'],guest['shareCode'])
        self.write('publishSale',id=lot,rev=2)
        self.assertEqual(self.db.snapshot()['lots'][0]['specs'],spec)
        self.assertRaisesRegex(Stop,'locked',self.write,'save',**self.fields,id=lot,rev=3,specs={})

    def test_optional_attributes_and_old_client(self):
        lot=self.write('save',**self.fields)
        def detail():return desk.detail(self.db,dict(id=lot))['item']
        self.assertNotIn('specs',detail())
        self.write('save',**self.fields,id=lot,rev=1,specs={'notes':'  25 cái/gói  '})
        self.write('save',**self.fields,id=lot,rev=2)
        self.assertEqual(detail()['specs'],{'notes':'25 cái/gói'})
        self.write('save',**self.fields,id=lot,rev=3,specs={'packs':3,'cards':5})
        self.assertEqual(detail()['specs'],{'packs':3,'cards':5})
        self.write('save',**self.fields,id=lot,rev=4,specs={})
        with self.db.tx() as tx:self.assertEqual(desk.get_specs(tx,lot),{})
        self.assertNotIn('specs',detail())

    def test_reject_untrusted_fields_or_invalid_amounts(self):
        lot=self.write('save',**self.fields,specs={'cards':4})
        for invalid in [None,[],True,42,{'orderId':1},{'boxes':True},{'cards':'3'},{'cards':2.7},
                        {'graded':0},{'graded':True},{'packs':6,'cards':4,'graded':25},
                        {'packs':0},{'cards':-3},{'packs':10001},{'notes':'x'*801},{'notes':'a\x00'},{'notes':4}]:
            with self.subTest(invalid=invalid):
                self.assertRaisesRegex(Stop,'invalid',self.write,'save',**self.fields,id=lot,rev=1,specs=invalid)
                item=desk.detail(self.db,dict(id=lot))['item']
                self.assertEqual(item['rev'],1)
                self.assertEqual(item['specs'],{'cards':4})


class Relist(TestCase):
    fixture=test_scm_nonpayment.Nonpayment
    setUp=fixture.setUp
    tearDown=fixture.tearDown
    start=fixture.start
    action=fixture.action
    won=fixture.won
    execute=fixture.execute
    call=fixture.call
    item=fixture.item

    def test_draft_has_independent_copy(self):
        spec={'notes':'25 cái/gói'}
        with self.db.tx() as tx:desk.set_specs(tx,self.lot,spec)
        self.t=self.deadline
        self.execute(self.action())
        child=self.execute(self.action('relist'))
        self.assertEqual(self.item(child)['specs'],spec)
        with self.db.tx() as tx:desk.set_specs(tx,child,{})
        self.assertNotIn('specs',self.item(child))
        self.assertEqual(self.item()['specs'],spec)
