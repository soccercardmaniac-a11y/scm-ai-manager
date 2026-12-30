"""Shared offer review via signed accounts, a private SQLite ledger and simulated Sapo."""
import json
import unittest
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch

import scm_offers as offers
import scm_partner as portal
import test_scm_offers as base
from scm_identity import Stop
from test_scm_partner import sign

OWNER=base.OWNER
SINGLE,SUPPLIES='44','45'
SET='setOfferReviewer'


class Reviewers(unittest.TestCase):
    call=base.Offers.call
    new=base.Offers.new

    def setUp(self):
        base.Offers.setUp(self)
        self.enterContext(patch.object(offers.auth,'_rates',OrderedDict()))
        self.engine.offers_auto=False
        self.api.product['name']='Slab A'
        self.v['sku']='SCM-SI-'+('A'*20)+'-1'
        other=deepcopy(self.api.product)
        other.update(id=93,name='Supplies B')
        other['variants'][0].update(id=89,product_id=93,sku='SCM-SP-'+('B'*20)+'-1')
        retail=deepcopy(self.api.product)
        retail.update(id=94,name='Shop C')
        retail['variants'][0].update(id=90,product_id=94,sku='SCM-REG')
        fixtures={'products/93.json':other,'products/94.json':retail}
        read=self.api.read
        def get(client,path,**kwargs):
            if path in fixtures:return dict(product=deepcopy(fixtures[path]))
            return read(client,path,**kwargs)
        self.api.read=get
        with self.db.tx() as tx:
            for who,token,product in ((SINGLE,'s-'+'a'*20,self.api.product),(SUPPLIES,'b'*20,other)):
                tx.do('INSERT INTO scma_partner(cid,name,active,since) VALUES(?,?,1,?)',who,product['name'],self.t-200)
                if who==SINGLE:tx.do('INSERT INTO scma_partner_single(cid) VALUES(?)',who)
                v=product['variants'][0]
                tx.do("""INSERT INTO scma_partner_product
                    (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                    VALUES(?,?,?,?,?,?,?,?, 'published',?)""",who,token,'abc',token,str(product['id']),
                    product['name'],v['price'],self.t-120,json.dumps({str(v['id']):v['sku']}))

    def warehouse(self,actor,op,**args):
        return portal.handle(base.KEY,self.engine,self.info,dict(op=op,proof=sign(actor),**args))

    def permission(self,actor=OWNER,**changes):
        args=dict(id=SINGLE,enabled=True,version=0,confirm=SET)
        args.update(changes)
        return self.warehouse(actor,SET,**args)

    def manager_row(self):
        return next(i for i in self.warehouse(OWNER,'view')['partners'] if i['id']==SINGLE)

    def assert_private(self,row):
        self.assertFalse(set(row)&{'customer','order','manual','suggested','coupon','code','cid',
                                   'oid','actor','partnerId','seller','rule','tag'})

    def test_only_owner_can_delegate_default_off_and_stale_updates_rejected(self):
        initial=self.manager_row()
        self.assertFalse(initial['partnerReviews'])
        self.assertEqual(initial['reviewVersion'],0)
        partner=self.warehouse(SINGLE,'view')
        self.assertFalse(partner['partnerReviews'])
        self.assertTrue(partner['shopOffers'] and partner['warehouseOffers'])
        offer=self.new()
        for actor in (self.actor,SINGLE,SUPPLIES):
            with self.assertRaises(Stop):self.permission(actor)
            with self.assertRaises(Stop):self.call(actor,'inbox')
            with self.assertRaises(Stop):self.call(actor,'accept',offer)
        for bad in (dict(id=self.actor),dict(id=OWNER),dict(id=44),dict(confirm='grant'),
                    dict(enabled=1),dict(version=True),dict(version=77),dict(override=True)):
            with self.assertRaises(Stop):self.permission(**bad)
        saved=self.permission()
        self.assertEqual(saved['id'],SINGLE)
        self.assertTrue(saved['partnerReviews'])
        self.assertGreater(saved['reviewVersion'],0)
        self.assertEqual(saved['reviewVersion'],self.manager_row()['reviewVersion'])
        self.assertTrue(self.warehouse(SINGLE,'view')['partnerReviews'])
        self.assertFalse(self.warehouse(SUPPLIES,'view')['partnerReviews'])
        with self.assertRaises(Stop):self.permission(enabled=False)
        self.assertTrue(self.call(SINGLE,'mine')['partnerReviews'])
        self.assertEqual(self.call(SINGLE,'inbox')['items'][0]['id'],offer['id'])
        self.assertTrue(self.call(OWNER,'inbox')['owner'])

    def test_scoped_inbox_actions_and_separate_buyer_context(self):
        self.permission()
        self.permission(id=SUPPLIES)
        mine=self.new()
        theirs=self.call(self.actor,'create',product='93',variant='89',price=21000)['offer']
        scm=self.call(self.actor,'create',product='94',variant='90',price=22000)['offer']
        personal=self.call(SINGLE,'create',product='93',variant='89',price=20000)['offer']
        with self.assertRaises(Stop):self.new(SINGLE)
        inbox=self.call(SINGLE,'inbox')
        self.assertTrue(inbox['partnerReviews'])
        self.assertFalse(inbox['owner'])
        self.assertEqual([i['id'] for i in inbox['items']],[mine['id']])
        self.assert_private(inbox['items'][0])
        self.assertEqual([i['id'] for i in self.call(SINGLE,'mine')['items']],[personal['id']])
        self.assertCountEqual([i['id'] for i in self.call(SUPPLIES,'inbox')['items']],
                              [personal['id'],theirs['id']])
        self.assertEqual(len(self.call(OWNER,'inbox')['items']),4)
        for row in (theirs,scm,personal):
            for op,args in [('accept',{}),('decline',{}),('counter',dict(price=29000))]:
                with self.assertRaises(Stop):self.call(SINGLE,op,row,**args)
        with self.assertRaises(Stop):self.call(SINGLE,'accept',mine,owner=True)
        with self.assertRaises(Stop):self.call(SINGLE,'inbox',id=SUPPLIES)
        with self.assertRaises(Stop):self.call(SINGLE,'settings')
        with self.assertRaises(Stop):self.call(SINGLE,'configure',product='all',enabled=False,rev=0)
        with self.assertRaises(Stop):self.call(SINGLE,'withdraw',mine)
        counter=self.call(SUPPLIES,'counter',personal,price=26000)['offer']
        self.assert_private(counter)
        self.assertEqual((counter['side'],counter['state']),('shop','counter'))
        self.assertEqual(self.call(SINGLE,'accept',counter)['offer']['state'],'accepted')
        self.assertEqual(self.call(SINGLE,'decline',mine)['offer']['state'],'declined')

    def test_each_party_can_reply_only_on_their_turn_and_coupons_stay_private(self):
        self.permission()
        pending=self.new()
        counter=self.call(SINGLE,'counter',pending,price=31000)['offer']
        self.assert_private(counter)
        self.assertEqual(self.call(OWNER,'inbox')['items'][0]['customer'],self.actor)
        self.assert_private(self.call(self.actor,'mine')['items'][0])
        for actor,row in ((OWNER,pending),(OWNER,counter),(SINGLE,counter)):
            with self.assertRaises(Stop):self.call(actor,'accept',row)
        again=self.call(self.actor,'counter',counter,price=29000)['offer']
        accepted=self.call(SINGLE,'accept',again)['offer']
        self.assertEqual((accepted['price'],accepted['expires']),(29000,self.t+43200))
        self.assert_private(accepted)
        self.assert_private(self.call(SINGLE,'inbox')['items'][0])
        suggested=self.call(OWNER,'inbox')['items'][0]['suggested']
        with self.assertRaises(Stop):self.call(SINGLE,'pay',accepted)
        with self.assertRaises(Stop):self.call(SINGLE,'attach',accepted,coupon=suggested)
        self.assertTrue(self.call(self.actor,'pay',accepted)['manual'])
        attached=self.call(OWNER,'attach',accepted,coupon=suggested)['offer']
        self.assertEqual(self.call(self.actor,'pay',attached)['coupon'],suggested)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_buy_offer SET state='ordered',oid='987' WHERE id=?",pending['id'])
        self.assertEqual(self.call(OWNER,'inbox')['items'][0]['order'],'987')
        for row in self.call(SINGLE,'inbox')['items']:self.assert_private(row)
        self.assertFalse(self.api.posts)

    def test_intake_and_permission_change_independently(self):
        pending=self.new()
        self.warehouse(SINGLE,'setWarehouseOffers',enabled=False,version=0,confirm='setWarehouseOffers')
        saved=self.permission()
        self.assertFalse(self.warehouse(SINGLE,'view')['warehouseOffers'])
        with self.assertRaisesRegex(Stop,'disabled'):self.new(self.alt)
        counter=self.call(SINGLE,'counter',pending,price=31000)['offer']
        latest=self.call(self.actor,'counter',counter,price=28000)['offer']
        self.permission(enabled=False,version=saved['reviewVersion'])
        with self.assertRaises(Stop):self.call(SINGLE,'inbox')
        with self.assertRaises(Stop):self.call(SINGLE,'accept',latest)
        self.assertEqual(self.call(OWNER,'accept',latest)['offer']['state'],'accepted')
        view=self.warehouse(SINGLE,'view')
        self.warehouse(SINGLE,'setWarehouseOffers',enabled=True,version=view['warehouseOfferVersion'],
                       confirm='setWarehouseOffers')
        self.assertEqual(self.new(self.alt)['state'],'pending')
        self.assertFalse(self.warehouse(SINGLE,'view')['partnerReviews'])
        rev=self.call(OWNER,'settings',q='92')['rev']
        self.call(OWNER,'configure',product='all',enabled=False,rev=rev)
        self.assertFalse(self.warehouse(SINGLE,'view')['shopOffers'])

    def test_variant_must_still_be_owned_and_published(self):
        self.permission()
        row=self.new()
        for stage,variant in [('uploading','88'),('published','89')]:
            with self.db.tx() as tx:
                tx.do('UPDATE scma_partner_product SET stage=?,variants=? WHERE pid=?',
                      stage,json.dumps({variant:self.v['sku']}),'92')
            self.assertEqual(self.call(SINGLE,'inbox')['items'],[])
            with self.assertRaises(Stop):self.call(SINGLE,'decline',row)
        self.assertEqual(self.call(OWNER,'decline',row)['offer']['state'],'declined')

    def test_inbox_filters_before_paging_and_rechecks_when_account_is_blocked(self):
        self.permission()
        first=self.new()
        self.t+=1
        self.call(self.actor,'create',product='93',variant='89',price=21000)
        self.t+=1
        last=self.new(self.alt)
        self.t+=1
        self.call(self.alt,'create',product='94',variant='90',price=24000)
        with patch.object(offers,'PAGE',1):
            page=self.call(SINGLE,'inbox')
            self.assertEqual([r['id'] for r in page['items']],[last['id']])
            self.assertTrue(page['more'])
            page=self.call(SINGLE,'inbox',offset=1)
            self.assertEqual([r['id'] for r in page['items']],[first['id']])
            self.assertFalse(page['more'])
        with patch('scm_nonpayment.blocked',side_effect=lambda tx,cid:cid==SINGLE):
            with self.assertRaises(Stop):self.call(SINGLE,'inbox')
            with self.assertRaises(Stop):self.call(SINGLE,'decline',first)
        self.assertEqual(self.call(OWNER,'decline',first)['offer']['state'],'declined')

    def test_delegation_does_not_allow_responding_to_ones_own_open_offer(self):
        row=self.new()
        # Simulate a legacy reassignment after a buyer sent the original offer.
        with self.db.tx() as tx:
            tx.do('UPDATE scma_buy_offer SET cid=? WHERE id=?',SINGLE,row['id'])
        self.permission()
        self.assertEqual(self.call(SINGLE,'inbox')['items'],[])
        for op,args in [('accept',{}),('decline',{}),('counter',dict(price=29000))]:
            with self.assertRaises(Stop):self.call(SINGLE,op,row,**args)
        with self.assertRaises(Stop):self.call(SINGLE,'withdraw',row)
        self.assertEqual(self.call(SINGLE,'mine')['items'][0]['state'],'pending')

    def test_warehouse_regrant_does_not_restore_review_power(self):
        self.permission()
        row=self.new()
        self.warehouse(OWNER,'revoke',id=SINGLE,confirm='revoke')
        with self.assertRaises(Stop):self.call(SINGLE,'inbox')
        with self.assertRaises(Stop):self.call(SINGLE,'decline',row)
        code=self.warehouse(SINGLE,'pair')['code']
        self.warehouse(OWNER,'grant',id=SINGLE,code=code,name='Slab A',kind='single',confirm='grant')
        self.assertFalse(self.warehouse(SINGLE,'view')['partnerReviews'])
        with self.assertRaises(Stop):self.call(SINGLE,'inbox')
        with self.assertRaises(Stop):self.call(SINGLE,'accept',row)
        self.assertEqual(self.call(OWNER,'accept',row)['offer']['state'],'accepted')

    def test_revocation_between_catalog_read_and_commit(self):
        saved=self.permission()
        row=self.new()
        lookup=offers._listing
        def revoke(*args):
            result=lookup(*args)
            self.permission(enabled=False,version=saved['reviewVersion'])
            return result
        with patch.object(offers,'_listing',side_effect=revoke),self.assertRaises(Stop):
            self.call(SINGLE,'accept',row)
        self.assertFalse(self.manager_row()['partnerReviews'])
        self.assertEqual(self.call(OWNER,'inbox')['items'][0]['state'],'pending')

    def test_first_committed_response_wins_and_is_attributed_to_its_actor(self):
        self.permission()
        row=self.new()
        def reply(actor):
            try:
                result=self.call(actor,'accept' if actor==SINGLE else 'decline',row)
                return actor,result['offer']['state']
            except Stop as exc:return actor,exc.reason
        with ThreadPoolExecutor(2) as pool:
            decisions=dict(pool.map(reply,[OWNER,SINGLE]))
        self.assertEqual(list(decisions.values()).count('changed'),1)
        actor=next(cid for cid,outcome in decisions.items() if outcome!='changed')
        with self.db.tx() as tx:
            events=tx.rows('SELECT actor,action FROM scma_buy_event WHERE offer=? AND rev>1',row['id'])
        self.assertEqual(events,[dict(actor=actor,action='accept' if actor==SINGLE else 'decline')])
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['state'],decisions[actor])
