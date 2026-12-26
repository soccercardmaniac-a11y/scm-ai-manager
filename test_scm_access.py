"""Owner grants to existing SCM accounts, using a temporary ledger and a read-only Sapo stub."""
from collections import OrderedDict
from contextlib import nullcontext
import os
from unittest import TestCase
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_access as access
import scm_desk
import scm_grading
import scm_grading_photos
import scm_identity as auth
import scm_shipping
import test_scm_partner as portal
from test_scm_partner import KEY, OWNER, sign

EMAIL='mai+scm@example.test'
OTHER='90345566'


class Customers:
    def __init__(self,cid):
        self.reads=[]
        self.rows=[dict(id=int(cid),email=EMAIL.upper(),last_name='Đỗ',first_name=' Mai ',state='enabled'),
                   dict(id=OTHER,email='other@example.test',name='Other',enabled=True),
                   dict(id=OWNER,email='owner@example.test',state='enabled')]
        self.detail={}

    def client(self):
        return nullcontext(self)

    def read(self,client,path,**args):
        self.reads.append((path,args))
        if path=='customers.json':
            page,limit=args['page'],args['limit']
            return dict(customers=[{k:row[k] for k in ('id','email')}
                        for row in self.rows[(page-1)*limit:page*limit]])
        row=next(r for r in self.rows if path=='customers/'+str(r['id'])+'.json')
        return dict(customer=dict(row,**self.detail))


class EmailAccess(TestCase):
    call=portal.Portal.call

    def setUp(self):
        portal.Portal.setUp(self)
        self.enterContext(patch.dict(os.environ,SCM_SHIPPING_MEMBER='',SCM_SHIPPING_EMAIL=''))
        self.enterContext(patch.object(auth,'_rates',OrderedDict()))
        self.enterContext(patch.object(auth,'_challenges',OrderedDict()))
        self.cid='9007199254740993'
        self.api=self.engine.provider=Customers(self.cid)
        self.gr=scm_grading.Registry(self.db,KEY,{})
        self.gr.cards={'SCGR17':{'code':'SCGR17','grade':'8.5','player':'Test'}}
        self.engine.grading_photos=self.gr.photos=scm_grading_photos.Photos(self.gr)
        self.assertTrue(self.gr.photos.ready)

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def lookup(self,email=EMAIL):
        return self.call(OWNER,'lookupEmail',email=email)

    def pending(self,role='shipping',email=EMAIL,**extra):
        result=self.lookup(email)
        return dict(id=result['id'],email=result['email'],token=result['token'],role=role,confirm='grant',**extra)

    def grant(self,*args,**kwargs):
        self.assertEqual(self.call(OWNER,'grantEmail',**self.pending(*args,**kwargs)),dict(saved=True))

    def revoke(self,role):
        op='revoke' if role=='partner' else 'revokeStaff'
        self.assertTrue(self.call(OWNER,op,id=self.cid,confirm='revoke',
                                  **({} if role=='partner' else dict(role=role)))['saved'])

    def test_only_signed_owner_can_search_grant_or_revoke(self):
        app=FastMCP('access',host='0.0.0.0',stateless_http=True,json_response=True)
        auth.install(app,'local',KEY,{},self.engine)
        scm_desk.install(app,KEY,self.engine,self.info)
        with TestClient(app.streamable_http_app()) as c:
            url='/scm/auction/partner'
            self.assertEqual(c.post(url,json=dict(op='lookupEmail',email=EMAIL,proof=sign(OWNER))).status_code,403)
            c.headers['origin']=auth.HOST
            self.assertEqual(c.post(url,json=dict(op='lookupEmail',email=EMAIL)).status_code,401)
            for op in access.OPS:
                r=c.post(url,json=dict(op=op,email=EMAIL,proof=sign(self.cid),manager=True,cid=OWNER))
                self.assertEqual(r.status_code,403)
                self.assertNotIn(EMAIL,r.text)
            self.assertFalse(self.api.reads)
            preview=c.post(url,json=dict(op='lookupEmail',email=EMAIL,proof=sign(OWNER)))
            self.assertIn('no-store',preview.headers['cache-control'])
            self.assertEqual(preview.json()['id'],self.cid)
            def role():
                r=c.post('/scm/auction/v1',json=dict(op='role',proof=sign(self.cid),partner=True,shipping=True))
                self.assertEqual(r.status_code,200)
                self.assertIn('no-store',r.headers['cache-control'])
                return r.json()
            member=dict(verified=True,manager=False)
            self.assertEqual(role(),member)
            self.grant('partner',kind='single',name='Thẻ A')
            self.grant('shipping')
            self.grant('grading')
            self.assertEqual(role(),dict(member,partner=True,shipping=True,gradingCamera=True))
            self.assertNotIn('staff',self.call(self.cid,'view'))
            self.assertNotIn(EMAIL,str(self.db.snapshot(self.cid)))
            for op in access.OPS:
                self.assertRaisesRegex(auth.Stop,'forbidden',self.call,self.cid,op,id=self.cid,email=EMAIL)
            self.revoke('shipping')
            self.assertEqual(role(),dict(member,partner=True,gradingCamera=True))
            self.revoke('partner')
            self.assertEqual(role(),dict(member,gradingCamera=True))
            self.revoke('grading')
            self.assertEqual(role(),member)

    def test_exact_paginated_match_and_duplicate_on_later_page(self):
        other=[dict(id=10000+i,email='other%d@example.test'%i) for i in range(250)]
        self.api.rows=other+self.api.rows
        value=self.lookup('  '+EMAIL.upper()+' ')
        self.assertEqual(value.pop('id'),self.cid)
        self.assertRegex(value.pop('token'),'^[a-f0-9]{48}$')
        self.assertEqual(value,dict(email=EMAIL,name='Đỗ Mai',roles=[],kind=None,partnerName=''))
        self.assertEqual(self.api.reads,[('customers.json',dict(page=n,limit=250,fields='id,email'))
                                         for n in (1,2)]+[('customers/'+self.cid+'.json',{})])
        self.api.rows[0]['email']=EMAIL
        self.assertRaisesRegex(auth.Stop,'email_ambiguous',self.lookup)
        self.assertEqual(self.api.reads[-1][0],'customers.json')
        self.api.rows[0]['id']=self.api.rows[-3]['id']
        self.assertRaisesRegex(auth.Stop,'lookup_failed',self.lookup)

    def test_no_guessing_missing_inactive_blocked_or_mismatched_accounts(self):
        for value in ('invalid',None,[],EMAIL+',other@example.test'):
            self.assertRaisesRegex(auth.Stop,'email_invalid',self.lookup,value)
        self.assertFalse(self.api.reads)
        self.assertRaisesRegex(auth.Stop,'email_not_found',self.lookup,'mai@example.test')
        self.assertRaisesRegex(auth.Stop,'self',self.lookup,'owner@example.test')
        for reason,change in [('email_inactive',dict(state='disabled')),('email_inactive',dict(enabled=False)),
                              ('email_inactive',dict(state=None)),('email_changed',dict(email='other@example.test')),
                              ('email_changed',dict(id=OTHER))]:
            self.api.detail=change
            self.assertRaisesRegex(auth.Stop,reason,self.lookup)
        self.api.detail={}
        pending=self.pending()
        with patch('scm_nonpayment.blocked',return_value=True):
            self.assertRaisesRegex(auth.Stop,'blocked',self.lookup)
            self.assertRaisesRegex(auth.Stop,'blocked',self.call,OWNER,'grantEmail',**pending)
        self.assertFalse(self.call(OWNER,'view')['staff'])

    def test_grant_revalidates_identity_and_preview_is_expiring_single_use(self):
        old=self.pending()
        pending=self.pending()
        self.assertRaisesRegex(auth.Stop,'lookup_expired',self.call,OWNER,'grantEmail',**old)
        for override,why in ((dict(role='owner'),'invalid'),(dict(wide=True),'invalid'),(dict(confirm=''),'confirm'),
                             (dict(token=''),'lookup_expired'),(dict(id=OWNER),'self'),
                             (dict(id=OTHER),'lookup_expired'),(dict(email='other@example.test'),'email_changed')):
            self.assertRaisesRegex(auth.Stop,why,self.call,OWNER,'grantEmail',**dict(pending,**override))
        self.api.detail=dict(first_name='Changed')
        self.assertRaisesRegex(auth.Stop,'lookup_expired',self.call,OWNER,'grantEmail',**pending)
        self.api.detail=dict(state='disabled')
        self.assertRaisesRegex(auth.Stop,'email_inactive',self.call,OWNER,'grantEmail',**pending)
        self.api.detail={}
        self.t+=300
        self.assertRaisesRegex(auth.Stop,'lookup_expired',self.call,OWNER,'grantEmail',**pending)
        self.assertFalse(self.call(OWNER,'view')['staff'])
        fresh=self.pending()
        self.call(OWNER,'grantEmail',**fresh)
        self.assertRaisesRegex(auth.Stop,'lookup_expired',self.call,OWNER,'grantEmail',**dict(fresh,role='grading'))
        self.assertRaisesRegex(auth.Stop,'role_exists',self.grant,'shipping')
        self.assertRaisesRegex(auth.Stop,'confirm',self.call,OWNER,'revokeStaff',id=self.cid,role='shipping')
        self.assertTrue(scm_shipping._staff(self.engine,self.cid))
        self.api.detail=dict(email='different@example.test')
        self.assertFalse(scm_shipping._staff(self.engine,self.cid))
        self.api.detail={}
        self.revoke('shipping')
        self.assertFalse(scm_shipping._staff(self.engine,self.cid))
        self.assertRaisesRegex(auth.Stop,'changed',self.revoke,'shipping')

    def test_partner_scope_and_supplies_exclusivity_survive_revoke(self):
        self.grant('partner',kind='supplies',name='Kho A')
        self.assertRaisesRegex(auth.Stop,'partner_exists',self.grant,'partner',
                               'other@example.test',kind='supplies',name='Kho B')
        self.grant('partner','other@example.test',kind='single',name='Kho B')
        self.assertEqual(self.call(OTHER,'view')['kind'],'single')
        self.assertEqual(self.lookup()['roles'],['partner'])
        self.revoke('partner')
        self.assertEqual(self.call(self.cid,'view'),dict(role='member'))
        value=self.lookup()
        self.assertEqual((value['roles'],value['kind'],value['partnerName']),([],'supplies','Kho A'))
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.grant,'partner',kind='single',name='Kho A')
        self.grant('partner',kind='supplies',name='Kho A')
        self.assertEqual(self.call(self.cid,'view')['kind'],'supplies')

    def test_camera_only_grant_needs_no_prior_application_and_never_implies_review(self):
        def photo(op):
            return self.gr.manage(dict(op=op,proof=sign(self.cid),code='SCGR17'))
        self.assertFalse(photo('photo_access')['allowed'])
        self.grant('grading')
        self.assertTrue(photo('photo_access')['allowed'])
        self.assertEqual(photo('photo_card')['card']['code'],'SCGR17')
        self.assertRaisesRegex(auth.Stop,'forbidden',photo,'photo_status')
        self.assertFalse(scm_shipping._staff(self.engine,self.cid))
        self.assertEqual(self.call(OWNER,'view')['staff'],
                         [dict(id=self.cid,role='grading',name='Đỗ Mai',email=EMAIL)])
        self.revoke('grading')
        self.assertFalse(photo('photo_access')['allowed'])
        self.assertRaisesRegex(auth.Stop,'forbidden',photo,'photo_card')

    def test_legacy_staff_migrate_without_privilege_resurrection(self):
        self.enterContext(patch.dict(os.environ,SCM_SHIPPING_MEMBER=self.cid,SCM_SHIPPING_EMAIL=EMAIL))
        with self.db.tx() as tx:
            tx.do("INSERT INTO scmg_photo_access VALUES(?,'staff',?)",self.cid,self.t)
            tx.do("INSERT INTO scmg_photo_access VALUES(?,'applicant',?)",OTHER,self.t)
        self.assertCountEqual(self.lookup()['roles'],['grading','shipping'])
        self.assertEqual(self.lookup('other@example.test')['roles'],[])
        self.grant('grading','other@example.test')
        self.assertTrue(self.gr.photos.role(OTHER))
        self.assertTrue(scm_shipping._staff(self.engine,self.cid))
        stale=self.pending('grading')
        self.revoke('grading')
        self.assertRaisesRegex(auth.Stop,'lookup_expired',self.call,OWNER,'grantEmail',**stale)
        self.assertFalse(self.gr.photos.role(self.cid))
        self.revoke('shipping')
        self.assertFalse(scm_shipping._staff(self.engine,self.cid))
        self.assertEqual(self.lookup()['roles'],[])
        self.grant('shipping')
        self.assertTrue(scm_shipping._staff(self.engine,self.cid))
        self.engine.provider=None
        self.assertFalse(self.call(OWNER,'view')['lookupReady'])
        self.revoke('shipping')
        self.assertEqual(access.account_roles(self.engine,self.cid),{})
        self.assertEqual([s['id'] for s in self.call(OWNER,'view')['staff']],[OTHER])

    def test_camera_unavailable_does_not_prevent_shipping_grants(self):
        self.gr.photos.ready=False
        self.assertFalse(self.call(OWNER,'view')['gradingReady'])
        self.assertRaisesRegex(auth.Stop,'grading_offline',self.grant,'grading')
        self.grant('shipping')
        self.assertEqual(self.lookup()['roles'],['shipping'])
