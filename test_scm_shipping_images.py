"""Optional SCM shipping pictures. Offline, with local ledger and stubbed catalog GETs."""
import json
import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import scm_shipping_orders as feed
import test_scm_shipping as sample
import test_scm_winbatch as wins

CDN='https://bizweb.dktcdn.net/100/731/089/products/'


def result(**body):
    return SimpleNamespace(raise_for_status=lambda:None,json=lambda:body)


class ShippingImages(unittest.TestCase):
    setUp=sample.Parcels.setUp
    act=sample.Parcels.act
    add=sample.Parcels.add
    send=sample.Parcels.send

    def get(self,callback):
        return self.enterContext(patch.object(self.f.api,'get',side_effect=callback,create=True))

    def test_safe_projection_and_sensitive_fields(self):
        raw=self.now['line_items'][0]
        raw['image']=dict(src='//bizweb.dktcdn.net/thumb/large/100/731/089/products/card.jpg?v=123',
                          token='PRIVATE',alt='SECRET')
        row=feed._project(self.now)
        self.assertEqual(row['line_items'][0]['image'],CDN+'card.jpg?v=123')
        self.assertNotRegex(str(row),'PRIVATE|SECRET')
        for value in [CDN+'card.jpg?token=SECRET',CDN+'card.jpg?v=123&secret=SECRET']:
            raw['image']=value
            self.assertEqual(feed._line_photo(raw),CDN+'card.jpg')
        for bad in ['javascript:alert(1)',CDN+'card.svg',CDN+'../bad.jpg',CDN+'%2fsecret.png',
                    CDN.replace('731','000')+'card.jpg',CDN.replace('.net/','.net@invalid/')+'card.jpg',
                    CDN.replace('.net/','.net.invalid/')+'card.jpg',
                    dict(src=CDN+'card.jpg',product_id=9876),['PRIVATE'],None,True]:
            raw['image']=bad
            self.assertNotIn('image',feed._project(self.now)['line_items'][0])

    def test_correct_lot_pictures_through_grouped_paid_stack(self):
        q=self.f.paid()
        prepared=self.act('preview',ids=['s'+q])
        group=next(r for r in self.act()['rows'] if r['id']=='s'+q)
        self.assertEqual(len(group['lines']),4)
        self.assertEqual(group['lines'],prepared['lines'])
        for line in group['lines']:
            self.assertRegex(line['image'],r'^https://scm-ai-manager\.onrender\.com/scm/auction/media/SCM-[A-F0-9]{12}/[a-f0-9]{64}\.jpg$')
            lot=line['image'].split('/')[-2]
            self.assertEqual(line['name'],self.f.view()[lot]['title'])
        with self.db.tx() as tx:
            self.assertTrue(all('image' not in r['lines'] for r in tx.rows('SELECT lines FROM scma_partner_stack')))

    def test_catalog_batched_by_product_cached_and_variant_specific(self):
        self.f.add_partner()
        self.f.add_retail()
        def catalog(url,*,params,timeout,follow_redirects):
            # Prove no lock is held during this read.
            c=sqlite3.connect(self.db.path,timeout=0)
            try:c.execute('BEGIN IMMEDIATE')
            finally:c.close()
            def product(pid,vid):
                return dict(id=pid,image=dict(src=CDN+'cover.jpg'),
                    images=[dict(id=88,src=CDN+str(vid)+'.jpg')],
                    variants=[dict(id=vid,image_id=88),dict(id=vid+1,image_id=None)])
            return result(products=[product(1001,991),product(1002,992),product(5567,33456)])
        get=self.get(catalog)
        rows=self.act()['rows']
        pictures={r['number']:r['lines'][0]['image'] for r in rows}
        self.assertEqual(pictures['#1401'],CDN+'991.jpg')
        self.assertEqual(pictures['#1402'],CDN+'992.jpg')
        self.assertEqual(pictures['#601'],CDN+'33456.jpg')
        self.assertEqual(get.call_args.args,(feed.ADMIN+'products.json',))
        self.assertFalse(get.call_args.kwargs['follow_redirects'])
        self.assertCountEqual(get.call_args.kwargs['params']['ids'].split(','),['5567','1001','1002'])
        parcel=self.act('preview',ids=['o601','h1402','h501'])
        self.assertEqual(parcel['lines'][0]['image'],CDN+'33456.jpg')
        self.assertEqual(parcel['lines'][1]['image'],CDN+'992.jpg')
        self.assertEqual(get.call_count,1)
        self.assertNotRegex(json.dumps(parcel['lines']),'product_id|variant_id|sku|token|seller')

    def test_no_booking_or_reservation_dependency_on_catalog(self):
        def unavailable(*args,**kwargs):
            raise TimeoutError('private cause')
        get=self.get(unavailable)
        ids=['o601','h501']
        first=self.act('preview',ids=ids)
        self.assertNotIn('image',first['lines'][0])
        self.assertEqual(get.call_count,1)
        self.now['line_items'][0]['image']=CDN+'cover.png'
        second=self.act('preview',ids=ids)
        self.assertEqual(first['binding'],second['binding'])
        self.assertEqual(second['lines'][0]['image'],CDN+'cover.png')
        self.now['line_items'][0].pop('image')
        self.assertTrue(self.send(second,ids)['saved'])
        self.assertEqual(get.call_count,1)

    def test_older_stack_requires_correct_order_and_buyer(self):
        self.f.add_retail()
        old=self.f.retail
        old['line_items'][0]['image']=CDN+'retail.png'
        self.f.api.orders.remove(old)
        self.now['line_items'][0]['image']=CDN+'immediate.png'
        get=self.get(lambda *a,**k:result(orders=[old]))
        def held():return next(r for r in self.act()['rows'] if r['number']=='#1402')['lines'][0]
        self.assertEqual(held()['image'],CDN+'retail.png')
        self.assertEqual(get.call_args.args,(feed.ADMIN+'orders.json',))
        self.assertEqual(get.call_args.kwargs['params']['ids'],'1402')
        old['customer']=dict(id=333)
        self.assertNotIn('image',held())
        old['customer']=dict(id=222)
        old['line_items'].append(dict(old['line_items'][0],variant_id=777,image=CDN+'other.png'))
        self.assertNotIn('image',held())


class ShipNow(unittest.TestCase):
    setUp=wins.CombinedWins.setUp
    tearDown=wins.CombinedWins.tearDown
    call=wins.CombinedWins.call
    view=wins.CombinedWins.view
    order=wins.CombinedWins.order
    batch=wins.CombinedWins.batch
    sweep=wins.CombinedWins.sweep

    def test_auction_order_images_bound_by_variant_not_row_position(self):
        order,_=self.order(self.batch())
        order['shipping_address']=dict(name='An',phone='0900000000',address1='8 Phố Mới')
        self.sweep()
        with feed.pictures(self.api,[order]) as pictures,self.db.tx() as tx:
            row=feed.verify(tx,order,self.t)
            pictures.add(row)
            pictures.prepare(tx)
            self.assertNotIn('image',row['lines'][0])
        titles={k:v['title'] for k,v in self.view().items()}
        self.assertEqual(len(row['lines']),4)
        for line in row['lines']:
            self.assertEqual(line['name'],titles[line['image'].split('/')[-2]])
