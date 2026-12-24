"""Only fixture customers, local inventory and the simulated Sapo storefront."""
import unittest
import uuid

import scm_auctions
import scm_desk as desk
import scm_partner as partner
from scm_identity import Stop
from test_scm_desk import OWNER, KEY, cmd
from test_scm_partner import sign
import test_scm_partner_catalog as catalog


class Assignment(unittest.TestCase):
    def setUp(self):
        catalog.Catalog.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.info['partners']=dict(state='verified',available=['accessories','toploaders'],
                                   singles=['single-cards','football-cards'])

    def write(self,data):
        return desk.mutate(self.engine,OWNER,data)

    def draft(self,title='Toploader SCM',category='supplies'):
        data=dict(self.fields,category=category,title=title,start=None)
        return self.write(cmd('save',**data))['id']

    def view(self,who):
        return self.portal(who,'view')

    def portal(self,who,op,**kw):
        return partner.handle(KEY,self.engine,self.info,dict(op=op,proof=sign(who),**kw))

    def assign(self,who,*ids):
        return cmd('assignPartner',partnerId=who,items=[dict(id=lot,rev=1) for lot in ids])

    def test_owner_assigns_fifteen_drafts_and_partner_can_still_publish(self):
        lots=[self.draft('Toploader '+str(n),'auto') for n in range(15)]
        batch=self.assign('18',*lots)
        with self.assertRaises(Stop):
            desk.handle(KEY,self.engine,self.info,dict(batch,proof=sign('18')))
        self.assertFalse(self.view('18')['lots'])
        self.assertTrue(desk.handle(KEY,self.engine,self.info,dict(batch,proof=sign(OWNER)))['saved'])
        self.assertEqual(self.write(batch)['id'],lots[0])
        self.assertRaisesRegex(Stop,'duplicate',self.write,dict(batch,partnerId='19'))
        self.assertFalse(self.view('19')['lots'])
        self.assertEqual({r['id'] for r in self.view('18')['lots']},set(lots))
        self.assertFalse(self.db.snapshot()['lots'])
        for lot in lots:
            detail=desk.detail(self.db,dict(id=lot))
            item=detail['item']
            self.assertEqual((item['categoryMode'],item['partnerId'],item['rev']),('supplies','18',2))
            self.assertEqual(sum(r['action']=='assignPartner' for r in detail['history']),1)
        self.assertRaisesRegex(Stop,'changed',self.write,cmd('publishNow',id=lots[0],rev=1))
        self.write(cmd('publishNow',id=lots[0],rev=2))
        self.assertTrue(self.db.snapshot('18')['lots'][0]['ownListing'])
        self.assertNotIn('partnerId',str(self.db.snapshot()))
        with self.db.tx() as tx:
            bid=dict(lot=lots[0],price=1000000,version=0,key=str(uuid.uuid4()))
            with self.assertRaisesRegex(Stop,'owner_bid'):
                scm_auctions.place(tx,'18',bid,self.t)
        created=self.portal('18','createLot',key=str(uuid.uuid4()),confirm='createLot',
                            category='supplies',opening=0,stop=self.t+1800,
                            photos=self.fields['photos'],title='Sleeve')
        self.assertIn(created['id'],{r['id'] for r in self.view('18')['lots']})

    def test_atomic_rollback_wrong_kind_or_revision_revoked_and_published(self):
        a,b=self.draft(),self.draft('Pack','pack')
        self.assertRaisesRegex(Stop,'partner_category',self.write,self.assign('18',a,b))
        self.assertRaisesRegex(Stop,'changed',self.write,self.assign('18',a,a))
        self.assertRaisesRegex(Stop,'confirm',self.write,dict(self.assign('18',a),confirm='publishNow'))
        self.assertRaisesRegex(Stop,'partner_inactive',self.write,self.assign('98',a))
        self.assertFalse(self.view('18')['lots'])
        self.assertEqual(desk.detail(self.db,dict(id=a))['item']['rev'],1)
        self.write(cmd('publishNow',id=a,rev=1))
        self.assertRaisesRegex(Stop,'locked',self.write,
                                cmd('assignPartner',partnerId='18',items=[dict(id=a,rev=2)]))
        c=self.draft()
        self.write(self.assign('18',c))
        self.assertRaisesRegex(Stop,'locked',self.write,
                                cmd('assignPartner',partnerId='19',items=[dict(id=c,rev=2)]))
        self.assertRaisesRegex(Stop,'partner_category',self.write,
                                cmd('save',id=c,rev=2,category='single',**self.fields))
        self.assertRaisesRegex(Stop,'invalid',self.write,
                                cmd('save',id=c,rev=2,category='supplies',partnerId='19',**self.fields))
        self.assertEqual(desk.detail(self.db,dict(id=c))['item']['partnerId'],'18')
        self.portal(OWNER,'revoke',id='18',confirm='revoke')
        self.assertRaisesRegex(Stop,'partner_inactive',self.write,cmd('publishNow',id=c,rev=2))
        options=desk.overview(self.engine)['assignablePartners']
        self.assertEqual([p['id'] for p in options],['19'])

    def test_single_code_scope_conflicts_and_edit_before_publication(self):
        catalog.Catalog.setup_singles(self)
        a,b=self.draft('Thẻ Messi','single'),self.draft('Thẻ Rooney','single')
        batch=self.assign('25',a,b)
        self.assertRaisesRegex(Stop,'stock_code',self.write,batch)
        batch['items'][0]['stockCode']='C-101'
        batch['items'][1]['stockCode']='c101'
        self.assertRaisesRegex(Stop,'stock_conflict',self.write,batch)
        self.assertFalse(self.view('25')['lots'])
        batch['items'][1]['stockCode']='C-102'
        self.write(batch)
        # Changing a title and photos to match a different reserved single
        # must not bypass the original inventory check in the editor.
        self.assertRaisesRegex(Stop,'stock_conflict',self.write,
                                cmd('save',id=a,rev=2,**dict(self.fields,title='Thẻ Rooney',category='single')))
        self.write(cmd('save',id=a,rev=2,category='single',**self.fields))
        self.write(cmd('publishSale',id=a,rev=3))
        self.assertEqual({r['stockCode'] for r in self.view('25')['lots']},{'C-101','C-102'})
        self.assertFalse(self.view('26')['lots'])
        self.assertNotIn('C-101',str(self.db.snapshot()))
        self.assertRaisesRegex(Stop,'stock_conflict',self.portal,OWNER,'createProduct',
                              **dict(self.input,stockCode='c101',confirm='createProduct',partnerId='25'))
        self.assertFalse(self.api.requests)

    def test_delegated_catalog_and_self_listing_with_own_inventory(self):
        for who,other,kind,category in [('18','19','supplies','toploaders'),('25','26','single','football-cards')]:
            if kind=='single':catalog.Catalog.setup_singles(self)
            options=self.portal(OWNER,'catalogFor',id=who)
            self.assertEqual(options['id'],who)
            self.assertEqual(options['kind'],kind)
            self.assertIn(category,options['categories'])
            self.assertRaisesRegex(Stop,'forbidden',self.portal,who,'catalogFor',id=other)
            d=dict(self.input,key=str(uuid.uuid4()),confirm='createProduct',partnerId=who)
            self.assertRaisesRegex(Stop,'forbidden',self.portal,other,'createProduct',**d)
            self.assertRaisesRegex(Stop,'forbidden',self.portal,OWNER,'createProduct',**dict(d,confirm='none'))
            res=self.portal(OWNER,'createProduct',**d)
            count=len(self.api.requests)
            self.assertEqual(res,self.portal(OWNER,'createProduct',**d))
            self.assertRaisesRegex(Stop,'duplicate',self.portal,OWNER,'createProduct',**dict(d,partnerId=other))
            self.assertEqual(len(self.api.requests),count)
            self.assertFalse(self.view(other)['products'])
            self.assertEqual(self.view(who)['products'][0]['id'],res['id'])
            self.portal(OWNER,'revoke',id=who,confirm='revoke')
            self.assertRaisesRegex(Stop,'changed',self.portal,OWNER,'createProduct',**dict(d,key=str(uuid.uuid4())))
            self.assertEqual(len(self.api.requests),count)

    def test_delegate_role_rechecked_after_catalog_preflight(self):
        from unittest.mock import patch
        from scm_partner_catalog import _collections
        sent=[]
        def revoke(*args):
            rows=_collections(*args)
            if not sent:
                sent.append(self.portal(OWNER,'revoke',id='18',confirm='revoke'))
            return rows
        with patch('scm_partner_catalog._collections',side_effect=revoke):
            self.assertRaisesRegex(Stop,'forbidden',self.portal,OWNER,'createProduct',
                                   **dict(self.input,confirm='createProduct',partnerId='18'))
        self.assertTrue(sent)
        self.assertFalse(self.api.requests)


class PrivateHTTP(unittest.TestCase):
    def test_prior_owner_seller_and_guest_views_are_distinct_after_win(self):
        from test_scm_contact import BidderContacts
        from test_scm_phone import NUMBER
        BidderContacts.setUp(self)
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,name,active) VALUES('88','Internal X',1)")
            tx.do("INSERT INTO scma_partner_single VALUES('88')")
        def request(path,who,op,**values):
            if who:values.update(proof=sign(who))
            response=self.client.post('/scm/auction/'+path,json=dict(op=op,**values))
            self.assertEqual(response.status_code,200,response.text[:90])
            self.assertIn('no-store',response.headers['cache-control'])
            return response.json()
        lot=request('desk',OWNER,**cmd('save',**dict(self.fields,category='single',start=None)))['id']
        request('desk',OWNER,**cmd('assignPartner',partnerId='88',
                                     items=[dict(id=lot,rev=1,stockCode='INTERNAL-778')]))
        self.assertEqual(request('desk',OWNER,'detail',id=lot)['item']['partnerName'],'Internal X')
        self.assertEqual(request('partner','88','view')['lots'][0]['stockCode'],'INTERNAL-778')
        self.assertNotIn(lot,str(request('v1',None,'view')))
        def public(who):
            if who:BidderContacts.customer(self,who,'guest@example.org',NUMBER)
            response=request('v1',who,'view')
            row=next(r for r in response['lots'] if r['id']==lot)
            for k in ('ownListing','partnerId','partnerName','sellerRating','partnerSupply','partnerSingle',
                      'stockCode','seller','cid','leader'):
                self.assertNotIn(k,row)
            self.assertNotIn('Internal X',str(response))
            self.assertNotIn('INTERNAL-778',str(response))
            return row
        request('desk',OWNER,**cmd('preview',id=lot,rev=2))
        self.assertEqual(public(None)['status'],'preview')
        request('desk',OWNER,**cmd('publishNow',id=lot,rev=3))
        BidderContacts.customer(self,'88','seller@example.org',NUMBER)
        own=next(r for r in request('v1','88','view')['lots'] if r['id']==lot)
        self.assertTrue(own['ownListing'])
        for who in (None,'789',None):
            self.assertEqual(public(who)['status'],'open')
        with self.db.tx() as tx:
            scm_auctions.place(tx,'789',dict(key=str(uuid.uuid4()),lot=lot,version=0,price=1000000),self.t)
            self.t+=600
            scm_auctions.advance(tx,self.t)
        self.assertTrue(public('789')['winner'])
        self.assertFalse(public(None).get('winner'))
        self.assertEqual(request('partner','88','view')['lots'][0]['status'],'won')
