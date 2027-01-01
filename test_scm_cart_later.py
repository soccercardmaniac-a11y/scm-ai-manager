"""Signed buy-now bookmarks in a temporary ledger, with an offline Sapo fixture."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import scm_offers as offers
import test_scm_offers as base
from scm_identity import Stop


def item(variant='88',quantity=2,rev='',product='92'):
    return dict(product=product,variant=variant,quantity=quantity,rev=rev)


def removal(row):
    return dict(variant=row['variant'],rev=row['rev'])


class SavedCart(TestCase):
    setUp=base.Offers.setUp
    call=base.Offers.call
    new=base.Offers.new
    accept=base.Offers.accept

    def basket(self,actor=None):
        return self.call(actor or self.actor,'basket')

    def save(self,*lines,actor=None):
        return self.call(actor or self.actor,'saveLater',lines=list(lines))

    def drop(self,*rows,actor=None):
        return self.call(actor or self.actor,'dropLater',lines=[removal(r) for r in rows])

    def test_catalog_only_public_fields_and_independent_quantity(self):
        src='https://bizweb.dktcdn.net/100/731/089/products/cover.png'
        self.api.product['image']=dict(id=34,product_id=92,src=src+'?secret=not-saved')
        self.v['price']='35000.00'
        snapshot=deepcopy(self.api.product)
        result=self.save(item())
        self.assertEqual(set(result),{'now','saved'})
        self.assertEqual(result['now'],self.t)
        row,=result['saved']
        self.assertRegex(row['rev'],'^[a-f0-9]{24}$')
        self.assertEqual(row,dict(item(rev=row['rev']),price=35000,title='Toploader SCM',option='Trắng',
                                  url='/scm-toploader',image=src))
        self.assertEqual(self.basket(),dict(result,items=[],more=False))
        self.assertEqual(self.api.product,snapshot)
        self.assertFalse(self.api.posts)
        self.assertFalse(self.api.orders)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_buy_offer'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_winpay'))

    def test_rev_on_every_save_and_stale_edits_deletes_or_replays_rejected(self):
        first,=self.save(item())['saved']
        with self.assertRaisesRegex(Stop,'changed'):self.save(item())
        self.v.update(price=40000,inventory_quantity=0)
        edited=item(quantity=5,rev=first['rev'])
        second,=self.save(edited)['saved']
        self.assertNotEqual(first['rev'],second['rev'])
        self.assertEqual((second['price'],second['quantity']),(40000,5))
        with self.assertRaisesRegex(Stop,'changed'):self.save(edited)
        with self.assertRaisesRegex(Stop,'changed'):self.save(dict(edited,rev=second['rev'],product='93'))
        with self.assertRaisesRegex(Stop,'changed'):self.drop(first)
        with patch.object(self.api,'client',side_effect=AssertionError('must not read catalog')):
            self.assertEqual(self.drop(second),dict(now=self.t,saved=[]))
            with self.assertRaisesRegex(Stop,'changed'):self.drop(second)
        third,=self.save(item())['saved']
        self.assertNotIn(third['rev'],(first['rev'],second['rev']))
        with self.assertRaisesRegex(Stop,'changed'):self.drop(second)
        self.assertEqual(self.basket()['saved'],[third])

    def test_cross_account_token_is_useless_even_for_same_variant_or_owner(self):
        first,=self.save(item())['saved']
        for other in (self.alt,base.OWNER):
            self.assertEqual(self.basket(other)['saved'],[])
            with self.assertRaisesRegex(Stop,'changed'):self.drop(first,actor=other)
            another,=self.save(item(quantity=1),actor=other)['saved']
            self.assertNotEqual(first['rev'],another['rev'])
            with self.assertRaisesRegex(Stop,'changed'):self.drop(first,actor=other)
            with self.assertRaisesRegex(Stop,'changed'):self.save(item(rev=first['rev']),actor=other)
            self.assertEqual(self.basket(other)['saved'],[another])
            self.assertEqual(self.basket()['saved'],[first])

    def test_strict_shape_and_signed_actor(self):
        invalid=[None,{},[],[None],[item(),item()],[item(str(n)) for n in range(1,12)]]
        for invalid_value in (0,-1,True,'2',1.5,10000,None):
            invalid.append([item(quantity=invalid_value)])
        for changes in (dict(variant=88),dict(product=92),dict(product='092'),dict(variant='88 '),
                        dict(rev=None),dict(rev=2),dict(rev='A'*24),dict(rev='bad'),dict(cid=self.alt),
                        dict(title='Gift'),dict(sku='SCM-OTHER'),dict(price=1),dict(properties={'name':'A'})):
            invalid.append([dict(item(),**changes)])
        with patch.object(self.api,'client',side_effect=AssertionError('bad payload reached provider')):
            for lines in invalid:
                with self.subTest(lines=lines),self.assertRaisesRegex(Stop,'invalid'):
                    self.call(self.actor,'saveLater',lines=lines)
            for lines in ([],[removal(item())],[item(rev='a'*24)],[dict(variant='88',rev=None)]):
                with self.assertRaisesRegex(Stop,'invalid'):self.call(self.actor,'dropLater',lines=lines)
            with self.assertRaisesRegex(Stop,'invalid'):
                self.call(self.actor,'saveLater',lines=[item()],cid=self.alt)
            with self.assertRaisesRegex(Stop,'session'):
                offers.handle(base.KEY,self.engine,dict(op='saveLater',lines=[item()]))
            with self.assertRaisesRegex(Stop,'session'):
                offers.handle(base.KEY,self.engine,dict(op='saveLater',proof={},lines=[item()]))
        self.assertEqual(self.basket()['saved'],[])

    def test_http_requires_signed_customer_and_store_origin(self):
        srv=base.FastMCP('later',stateless_http=True,json_response=True)
        offers.install(srv,base.KEY,self.engine)
        with base.TestClient(srv.streamable_http_app()) as client:
            def post(payload,origin=base.HOST):
                return client.post('/scm/offers',json=payload,headers={'Origin':origin})
            payload=dict(op='saveLater',proof=base.sign(self.actor),lines=[item()])
            self.assertEqual(post(payload,'https://other.example').status_code,403)
            self.assertEqual(post(dict(payload,owner=True)).status_code,400)
            accepted=post(payload)
            self.assertIn('no-store',accepted.headers['cache-control'])
            self.assertEqual(accepted.status_code,200)
            self.assertEqual(post(payload).status_code,409)
            row,=accepted.json()['saved']
            self.assertEqual(post(dict(op='dropLater',proof=base.sign(self.actor),lines=[removal(row)])).json(),
                             dict(now=self.t,saved=[]))

    def test_atomic_batch_guarded_catalog_and_cas_delete(self):
        self.api.product['variants'].append(dict(self.v,id=89,title='Xanh',requires_shipping=False))
        lines=[item(),item('89',3)]
        with self.assertRaises(Stop):self.save(*lines)
        self.assertEqual(self.basket()['saved'],[])
        self.api.product['variants'][1]['requires_shipping']=True
        with patch.object(self.api,'read',wraps=self.api.read) as read:
            a,b=self.save(*lines)['saved']
            self.assertEqual(read.call_count,1)
        self.assertNotEqual(a['rev'],b['rev'])
        self.assertEqual(b['option'],'Xanh')
        with self.assertRaisesRegex(Stop,'changed'):self.drop(a,dict(b,rev='a'*24))
        self.assertEqual(self.basket()['saved'],[a,b])
        self.assertEqual(self.drop(a)['saved'],[b])
        self.assertEqual(self.drop(b)['saved'],[])

    def test_accepted_offer_excluded_without_removing_other_items_or_deals(self):
        self.api.product['variants'].append(dict(self.v,id=89,title='Xanh'))
        deal=self.accept()
        with self.assertRaisesRegex(Stop,'unavailable'):self.save(item('89'),item())
        self.assertEqual(self.basket()['saved'],[])
        saved=self.save(item('89'))['saved']
        mine=self.basket()
        self.assertEqual(mine['saved'],saved)
        self.assertEqual([i['id'] for i in mine['items']],[deal['id']])
        self.assertEqual(self.save(item(),actor=self.alt)['saved'][0]['price'],35000)
        self.assertFalse(self.basket(self.alt)['items'])
        self.assertEqual(self.basket(),mine)

    def test_reject_hidden_private_service_unpublished_gift_or_unbound_partner(self):
        for change in (dict(product_id=91),dict(gift_card=True),dict(requires_shipping=False),
                       dict(is_service=True),dict(sku='SCM-WIN-'+'A'*24),dict(sku='SCM-AUCTION-HOLD'),
                       dict(sku='SCM-ADMIN-1'),dict(sku='SCM-SP-3'),dict(sku='SCM-STACK-2'),
                       dict(sku='SCM-OFFER-3'),dict(title='Phí vận chuyển'),dict(price='0.00'),
                       dict(price='35000.01'),dict(hidden=True),dict(sku='SCM-FEE-1')):
            with self.subTest(change=change),patch.dict(self.v,change),self.assertRaises(Stop):
                self.save(item())
        for change in (dict(name='Thanh toán phiên đấu giá'),dict(name='Phí ship Keep Stack'),
                       dict(product_type='Gift card'),dict(alias='scm-private-1'),dict(published_on=None),
                       dict(is_gift=True),dict(variants=[self.v,self.v])):
            with self.subTest(change=change),patch.dict(self.api.product,change),self.assertRaises(Stop):
                self.save(item())
        for pid,vid in [('100249666','88'),('100742234','88'),('101907332','88'),
                        ('92','244307329'),('92','246378251')]:
            private=dict(self.api.product,id=int(pid),variants=[dict(self.v,product_id=int(pid),id=int(vid))])
            with patch.object(self.api,'read',return_value=dict(product=private)),self.assertRaises(Stop):
                self.save(item(variant=vid,product=pid))
        self.assertFalse(self.basket()['saved'])

    def test_partner_must_be_active_visible_bound_and_not_the_buyer(self):
        self.v.update(sku='SCM-SP-1')
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES('44','op','abc','token','92','Goods',35000,?,'published','{"88":"SCM-SP-1"}')""",self.t)
        with self.assertRaises(Stop):self.save(item(),actor='44')
        with patch.dict(self.v,sku='SCM-SP-2'),self.assertRaises(Stop):self.save(item())
        with self.db.tx() as tx:tx.do("INSERT INTO scma_retail_hidden VALUES('92',?,'hiding')",self.t)
        with self.assertRaises(Stop):self.save(item())
        with self.db.tx() as tx:tx.do("DELETE FROM scma_retail_hidden WHERE pid='92'")
        row,=self.save(item())['saved']
        with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0 WHERE cid='44'")
        with self.assertRaises(Stop):self.save(item(rev=row['rev']))
        self.assertEqual(self.drop(row)['saved'],[])

    def test_batch_and_user_caps_allow_updates_and_free_space(self):
        self.api.product['variants']=[dict(self.v,id=n) for n in range(1000,1101)]
        for start in range(1000,1100,10):
            result=self.save(*(item(str(n),1) for n in range(start,start+10)))
            self.assertEqual(len(result['saved']),start-990)
        a=result['saved'][0]
        self.assertEqual(len({r['rev'] for r in result['saved']}),100)
        with self.assertRaisesRegex(Stop,'saved_limit'):self.save(item('1100'))
        edited=self.save(item(a['variant'],4,a['rev']))['saved']
        self.assertEqual(len(edited),100)
        self.assertEqual(edited[0]['quantity'],4)
        self.assertEqual(len(self.save(item('1100'),actor=self.alt)['saved']),1)
        self.assertEqual(len(self.drop(*edited[:10])['saved']),90)
        self.assertEqual(len(self.save(item('1100'))['saved']),91)

    def test_simultaneous_creates_and_drop_during_catalog_read_cannot_resurrect(self):
        def run(_):
            try:return self.save(item())['saved'][0]
            except Stop as exc:return exc.reason
        with ThreadPoolExecutor(2) as pool:rows=list(pool.map(run,range(2)))
        self.assertIn('changed',rows)
        a,=[r for r in rows if type(r) is dict]
        original=self.api.read
        def read(*args,**kw):
            self.drop(a)
            return original(*args,**kw)
        with patch.object(self.api,'read',side_effect=read),self.assertRaisesRegex(Stop,'changed'):
            self.save(item(rev=a['rev']))
        self.assertFalse(self.basket()['saved'])
