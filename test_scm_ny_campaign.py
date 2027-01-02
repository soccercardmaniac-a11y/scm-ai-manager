import hmac, time, unittest
from contextlib import nullcontext
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_identity as auth
import scm_newyear as ny
from scm_my_coupons import list_mine
import scm_ny_campaign as promo
from scm_ledger import Ledger
import test_scm_offer_codes as mock_codes
from test_scm_newyear import Sapo, order


class Store(Sapo):
    def __init__(self):
        super().__init__()
        self.coupons=mock_codes.Fake()

    def client(self):
        return nullcontext(self.coupons)

    def read(self, c, path, **kw):
        if path.startswith('price_rules'):return self.coupons.read(c,path,**kw)
        return super().read(c,path,**kw)


class Campaign(unittest.TestCase):
    secret='local-unit-test-only'
    def setUp(self):
        w=TemporaryDirectory()
        self.addCleanup(w.cleanup)
        self.now=ny.START+12700
        self.api=Store()
        self.api.orders=[order('421234')]
        self.app=SimpleNamespace(db=Ledger(w.name+'/ny.db','offline',clock=lambda:self.now),provider=self.api)
        self.p=self.api.coupons
        auth._rates.clear()
        for mock in (patch.object(promo,'LIVE',True),patch.object(mock_codes,'CODE','SCM27'+'EF'*9),
                     patch.object(ny.secrets,'choice',lambda choices:choices[-1]),
                     patch.object(promo.secrets,'token_hex',side_effect=self.random)):
            mock.start()
            self.addCleanup(mock.stop)

    def random(self,n):
        if n==9:return 'ef'*9
        import os
        return os.urandom(n).hex()

    def proof(self,user):
        c=auth.challenge(time.time())
        key=auth.identity_key(self.secret).encode()
        payloads=[user+'.'+str(i) for i in c['pages']]
        return dict(challenge=c['challenge'],responses=[k+'.'+hmac.digest(key,(auth.CHALLENGE_DOMAIN+k).encode(),'sha256').hex() for k in payloads])

    def call(self,action='status',user='421234',**kw):
        if action=='spin':kw.setdefault('round',2)
        return promo.handle(self.app,self.secret,dict(op='newYear',action=action,proof=self.proof(user) if user else '',**kw))

    def test_received_voucher_is_automatically_in_signed_account(self):
        import scm_notices
        def wallet(cid, **extra):
            return scm_notices.handle(self.secret,self.app,dict(op='coupons',proof=self.proof(cid),**extra))
        self.assertEqual(wallet('421234')['items'],[])
        row=self.call('spin',requestId='b'*32)['result']
        self.assertNotIn('code',row)
        self.assertEqual(wallet('421234')['items'][0]['code'],mock_codes.CODE)
        self.assertEqual(wallet('421234')['items'][0]['state'],'active')
        self.assertEqual(wallet('421235')['items'],[])
        with self.assertRaises(auth.Stop):
            wallet('421235',cidOverride='421234')
        with self.assertRaises(auth.Stop):
            scm_notices.handle(self.secret,self.app,dict(op='coupons',proof={}))
        self.p.code_changes['usage_count']=1
        used=wallet('421234')['items'][0]
        self.assertEqual(used['state'],'used')
        self.assertNotIn('code',used)
        self.assertEqual(len(self.p.writes),2)

    def test_voucher_delivery_and_scope(self):
        a=self.call('spin',requestId='a'*32)
        self.assertNotIn('code',a['result'])
        self.assertEqual(a['result']['voucherState'],'active')
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)
        self.assertEqual(a['result'],self.call()['history'][0])
        self.assertEqual(a['result'],self.call('spin',requestId='a'*32)['result'])
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(self.p.rule['usage_limit'],1)
        self.assertEqual(self.p.rule['target_selection'],'all')
        self.assertEqual(self.p.rule['prerequisite_subtotal_range'],{'greater_than_or_equal_to':'150000'})
        self.assertIs(self.p.rule['exclude_type'], True)
        self.assertEqual(self.p.rule['ends_on'],'2027-01-02T17:00:00Z')
        self.assertEqual(self.p.rule['value'],'-30000')
        self.assertEqual(self.call(user='441237')['history'],[])
        self.assertNotIn(mock_codes.CODE,str(self.call(user=None)))
        self.assertRaises(auth.Stop,self.call,'winners')
        self.assertRaises(auth.Stop,self.call,'claim',id=a['result']['id'])
        with patch.object(auth,'is_manager',return_value=True):
            self.assertRaises(auth.Stop,self.call,'spin',requestId='b'*32)
            self.assertEqual(self.call('winners')['winners'][0]['id'],a['result']['id'])
            self.assertNotIn(mock_codes.CODE,str(self.call('winners')))
            self.assertRaisesRegex(auth.Stop,'stack_only',self.call,'claim',id=a['result']['id'])
            self.assertFalse(self.call('winners')['winners'][0]['claimed'])

    def test_write_timeout_does_not_retry_or_reroll(self):
        self.p.fail[2]=OSError('write uncertain')
        a=self.call('spin',requestId='b'*32)
        self.assertEqual(a['result']['voucherState'],'review')
        self.assertNotIn('code',a['result'])
        self.assertEqual(self.call('spin',requestId='b'*32)['result'],a['result'])
        self.assertEqual(len(self.p.writes),2)
        self.assertNotIn('available', self.call())
        with patch.object(auth,'is_manager',return_value=True):
            self.assertEqual(self.call()['available'],199)

    def test_minimum_or_wrong_limit_blocks_code(self):
        self.p.before={'prerequisite_subtotal_range':{'greater_than_or_equal_to':'20000'}}
        a=self.call('spin',requestId='c'*32)
        self.assertEqual(len(self.p.writes),1)
        self.assertNotIn('code',a['result'])
        self.assertEqual(a['result']['voucherState'],'review')

    def test_empty_parent_recovery_reuses_the_same_reservation_once(self):
        self.p.before={'prerequisite_subtotal_range':None}
        self.call('spin',requestId='a'*32)
        self.p.sample=[dict(id=42,title=mock_codes.CODE)]
        self.now+=120
        for val in (None,{'greater_than_or_equal_to':149999},
                    {'greater_than_or_equal_to':150000,'less_than_or_equal_to':200000}):
            self.p.before={'prerequisite_subtotal_range':val}
            promo.reconcile(self.app)
            self.assertEqual(len(self.p.writes),1)
        self.p.before={'prerequisite_subtotal_range':dict(greater_than_or_equal_to='150000.0000',
                                                          less_than_or_equal_to=None)}
        promo.reconcile(self.app)
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)
        self.assertFalse(list_mine(self.app,'421235')['items'])

    def test_throttled_child_recovers_once_without_another_rule(self):
        self.p.fail[2]=429
        self.call('spin',requestId='a'*32)
        self.p.sample=[dict(id=42,title=mock_codes.CODE)]
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.now+=45
        promo.reconcile(self.app)
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),3)
        self.assertEqual(self.p.writes[1],self.p.writes[2])
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['state'],'active')

    def test_audited_empty_rule_is_scoped_and_cannot_repeat_after_timeout(self):
        self.now=ny.START+60
        self.p.fail[2]=OSError('unknown')
        self.call('spin',requestId='a'*32)
        self.p.sample=[dict(id=42,title=mock_codes.CODE)]
        with self.app.db.tx() as tx:
            # Simulate legacy intent from before per-attempt tracking.
            tx.do('DELETE FROM scma_ny2027_attach_status_d2')
        self.now+=7200
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        with patch.object(promo,'_EMPTY_AT_AUDIT',{'42'}):
            self.p.fail[3]=OSError('unknown')
            promo.reconcile(self.app)
            self.now+=300
            promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),3)
        self.assertEqual(self.p.writes[1],self.p.writes[2])
        self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])

    def test_uncertain_child_write_allows_read_only_recovery(self):
        self.p.fail[2]=OSError('timeout')
        self.call('spin',requestId='a'*32)
        self.p.sample=[dict(id=42,title=mock_codes.CODE)]
        self.now+=180
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])
        self.p.vouchers=[self.p.voucher(mock_codes.CODE)]
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['state'],'active')

    def test_higher_tier_is_verified_against_its_own_receipt(self):
        with patch.object(ny.secrets,'choice',return_value=4):
            out=self.call('spin',requestId='a'*32)
        self.assertEqual(out['result']['prize'],'v50')
        self.assertEqual(out['result']['voucherState'],'active')
        self.assertEqual(self.p.rule['prerequisite_subtotal_range'],{'greater_than_or_equal_to':'200000'})
        self.assertEqual(self.p.rule['value'],'-50000')
        self.assertIs(self.p.rule['exclude_type'],True)
        self.assertEqual(self.p.rule['ends_on'],'2027-01-02T17:00:00Z')
        item,=list_mine(self.app,'421234')['items']
        self.assertEqual((item['amount'],item['minimum'],item['code'],item['combinable']),
                         (50000,200000,mock_codes.CODE,False))
        with patch.object(auth,'is_manager',return_value=True):
            self.assertFalse(self.call('winners',group='gifts')['winners'])
            report=self.call('winners',group=0)
            self.assertEqual(report['winners'][0]['prize'],'v50')
            self.assertEqual(report['inventory']['coupons'],dict(total=1,ready=1,check=''))
            self.assertNotIn(mock_codes.CODE,str(report))
        self.now=ny.END
        self.assertEqual(self.call('spin',requestId='a'*32)['result']['voucherState'],'expired')
        self.assertEqual(len(self.p.writes),2)
        self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])

    def test_reconciliation_rejects_wrong_tier_or_combined_promotion(self):
        self.p.after={'exclude_type':False}
        with patch.object(ny.secrets,'choice',return_value=13):
            receipt=self.call('spin',requestId='5'*32)['result']
        self.assertEqual(receipt['voucherState'],'review')
        self.p.sample=[dict(id=42,title=mock_codes.CODE)]
        for bad in ({'exclude_type':False},{'combinable':True},
                    {'combines_with':{'product_discounts':True}},
                    {'value':'-30000','prerequisite_subtotal_range':{'greater_than_or_equal_to':150000}},
                    {'prerequisite_subtotal_range':None},
                    {'prerequisite_subtotal_range':{'greater_than_or_equal_to':199999}},
                    {'ends_at':'2027-01-03T17:00:00Z'}):
            self.p.after=bad
            promo.reconcile(self.app)
            self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])
        self.p.after={'prerequisite_subtotal_range':{'greater_than_or_equal_to':'200000.00'}}
        promo.reconcile(self.app)
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)
        self.assertEqual(len(self.p.writes),2)

    def test_malformed_early_or_day_one_requests_do_not_spend_a_pack(self):
        self.now=ny.START-1
        self.assertRaisesRegex(auth.Stop,'upcoming',self.call,'spin',requestId='c'*32)
        self.now=ny.START
        for version in (1,'2',None,2.0,True):
            self.assertRaisesRegex(auth.Stop,'invalid',self.call,'spin',requestId='c'*32,round=version)
        self.assertEqual(self.call()['history'],[])
        self.assertFalse(self.p.writes)
        self.assertEqual(self.call('spin',requestId='c'*32)['result']['voucherState'],'active')
        self.assertEqual(self.p.rule['starts_on'],'2027-01-02T05:00:00Z')

    def test_recovery_worker_waits_for_launch_then_issues_once(self):
        self.now=ny.START-48
        def tick(seconds):
            self.now+=seconds
            if self.now==ny.START:
                with patch.object(promo,'_reserve'):
                    self.call('spin',requestId='1'*32)
            elif self.p.writes:
                self.now=ny.END
            self.assertLessEqual(self.now,ny.END)
        # Simulate the worker sleeping across launch, a committed win, and
        # a lost browser response, without making any actual Sapo requests.
        with patch.object(promo.time,'sleep',side_effect=tick),patch.object(promo.gifts,'reconcile'):
            promo.recovery_worker(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(self.p.rule['ends_on'],'2027-01-02T17:00:00Z')

    def test_gate_and_physical_prize(self):
        with patch.object(promo,'LIVE',False):
            self.assertRaisesRegex(auth.Stop,'disabled',self.call,'spin',requestId='d'*32)
            self.assertNotIn('available', self.call())
            with patch.object(auth,'is_manager',return_value=True):
                self.assertEqual(self.call()['available'],200)
        with patch.object(ny.secrets,'choice',return_value=3):
            self.assertEqual(self.call('spin',requestId='d'*32)['result']['prize'],'packs')
        self.assertEqual(self.p.writes,[])

    def test_signed_http(self):
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        auth.install(srv,'test',self.secret,{},self.app)
        with TestClient(srv.streamable_http_app()) as c:
            for filename in ('newyear','ny-entry'):
                s=c.get('/scm/auction/'+filename+'.js')
                self.assertEqual(s.status_code,200)
                self.assertEqual(s.headers['access-control-allow-origin'],auth.HOST)
            def post(data,org=auth.HOST):
                return c.post('/scm/auction/v1',json=dict(op='newYear',**data),headers={'origin':org})
            public = post(dict(action='status')).json()
            self.assertFalse(public['verified'])
            self.assertNotIn('available',public)
            status = post(dict(action='status',proof=self.proof('421234'))).json()
            self.assertTrue(status['verified'])
            self.assertNotIn('available',status)
            self.assertEqual(post(dict(action='status'),'https://example.com').status_code,403)
            self.assertEqual(post(dict(action='spin',requestId='5'*32)).status_code,401)
            self.assertEqual(post(dict(action='spin',proof='not-valid',requestId='5'*32)).status_code,401)
            self.assertEqual(post(dict(action='spin',proof=self.proof('421234'),requestId='9'*32)).status_code,400)
            data=dict(action='spin',proof=self.proof('421234'),requestId='9'*32,round=2)
            self.assertEqual(post(dict(data,prize='box')).status_code,400)
            r=post(data).json()
            self.assertTrue(r['verified'])
            self.assertEqual(r['result']['prize'],'v30')
            self.assertEqual(r['remaining'],1)
            self.assertNotIn('available',r)

    def test_readback_missing_coupons_checks_exact_ownership_and_never_reissues(self):
        self.p.after={'usage_limit':2}
        a=self.call('spin',requestId='e'*32)
        self.assertNotIn('code',a['result'])
        self.assertEqual(len(self.p.writes),2)
        self.p.sample=[dict(id=42,title=mock_codes.CODE)]
        promo.reconcile(self.app)
        self.assertNotEqual(self.call()['history'][0]['voucherState'],'active')
        self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])
        self.p.after={}
        self.p.code_changes={'code':'ANOTHER'}
        promo.reconcile(self.app)
        self.assertNotEqual(self.call()['history'][0]['voucherState'],'active')
        self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])
        self.p.code_changes={}
        promo.reconcile(self.app)
        promo.reconcile(self.app)
        self.assertEqual(self.call()['history'][0]['voucherState'],'active')
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)
        self.assertEqual(self.call(user='432101')['history'],[])
        self.assertEqual(len(self.p.writes),2)
        with patch.object(auth,'is_manager',return_value=True):
            self.assertEqual(self.call(user='123')['inventory']['coupons'],dict(total=1,ready=1,check=''))
        for u in [None,'421234','432101']:
            self.assertNotIn('inventory',self.call(user=u))

    def test_sapo_projection_without_child_object_ids(self):
        self.p.attach=True
        self.p.code_changes=dict(id=None,price_rule_id=None,usage_count='0')
        out=self.call('spin',requestId='2'*32)
        self.assertEqual(out['result']['voucherState'],'active')
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)
        self.assertEqual(len(self.p.writes),1)
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['state'],'active')
        self.p.code_changes['usage_count']='1'
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['state'],'used')

    def test_sapo_projection_conflicts_block(self):
        for change in [{'price_rule_id':43},{'code':'DIFFERENT'},{'usage_count':False},{'code':None}]:
            row=dict(code=mock_codes.CODE,price_rule_id=42,usage_count=0)
            row.update(change)
            with self.assertRaises(auth.Stop):
                promo._check_discount(row,'42',mock_codes.CODE)

    def _lost(self):
        self.p.fail[1]=OSError('no confirmation')
        self.call('spin',requestId='f'*32)
        self.p.fail.clear()
        other='SCM27'+'DD'*9
        self.p.sample=[dict(title=other,id=77)]
        with self.app.db.tx() as tx:
            tx.do("""INSERT INTO scma_ny2027_spin_d2(slot,id,cid,request_id,attempt,granted,prize,at)
                   VALUES(15,'other','10101','old',1,1,'v30',?)""",self.now)
            tx.do("INSERT INTO scma_ny2027_voucher_d2 VALUES('other',?,'active',?,?,'77')",other,self.now,ny.END)

    def test_missing_after_two_snapshots_preserves_code_and_quota(self):
        self._lost()
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),1)
        self.now+=145
        self.p.attach=True
        promo.reconcile(self.app)
        self.assertEqual(self.call()['history'][0]['voucherState'],'active')
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)
        self.assertEqual(len(self.call()['history']),1)
        self.assertEqual(len(self.p.writes),2)
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(self.p.rule['usage_limit'],1)
        self.assertEqual(self.p.rule['ends_on'],promo.codes._iso(ny.END))

    def test_missing_fails_closed_on_partial_or_ambiguous_result(self):
        self._lost()
        self.now+=180
        known=self.p.sample
        for rows in [[],[dict(title='unrelated',id=5)],known+[dict(title=mock_codes.CODE,id=92)]]:
            self.p.sample=rows
            promo.reconcile(self.app)
            self.assertEqual(len(self.p.writes),1)
        self.p.sample=known
        self.p.fail[2]=OSError('unknown')
        promo.reconcile(self.app)
        self.now+=180
        promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertNotEqual(self.call()['history'][0]['voucherState'],'active')
        self.assertNotIn('code',list_mine(self.app,'421234')['items'][0])

    def test_recovery_handles_multiple_catalog_pages_without_double_issuing(self):
        self._lost()
        self.now+=160
        self.p.attach=True
        read=self.api.read
        first=[dict(id=n,title='unrelated'+str(n)) for n in range(1000,1250)]
        last=self.p.sample+[first[0]]
        def paged(client,path,**kw):
            if path=='price_rules.json':
                self.assertEqual(kw['limit'],250)
                return dict(price_rules=first if kw['page']==1 else last)
            return read(client,path,**kw)
        with patch.object(self.api,'read',side_effect=paged):
            promo.reconcile(self.app)
            self.assertEqual(len(self.p.writes),1)
            last.pop()
            promo.reconcile(self.app)
            promo.reconcile(self.app)
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['code'],mock_codes.CODE)


    def test_interrupted_after_win_is_credited_once_even_if_shopper_never_returns(self):
        with patch.object(promo,'_reserve',side_effect=RuntimeError('interrupted')):
            with self.assertRaises(RuntimeError):
                self.call('spin',requestId='6'*32)
        self.assertEqual(list_mine(self.app,'421234')['items'][0]['state'],'pending')
        self.assertEqual(self.p.writes,[])
        self.now+=45
        self.call('status')
        with patch.object(auth,'is_manager',return_value=True):
            self.call('winners',group=0)
        self.assertFalse(self.p.writes)
        promo.reconcile(self.app)
        promo.reconcile(self.app)
        self.call('spin',requestId='6'*32)
        self.assertEqual(len(self.p.writes),2)
        self.assertEqual(len(self.call()['history']),1)
        wallet=list_mine(self.app,'421234')['items']
        self.assertEqual(len(wallet),1)
        self.assertEqual(wallet[0]['code'],mock_codes.CODE)
        self.assertFalse(list_mine(self.app,'421235')['items'])

    def test_expired_or_previously_handed_out_does_not_trigger_issuance(self):
        with patch.object(promo,'_reserve'):
            self.call('spin',requestId='7'*32)
        self.now+=60
        with self.app.db.tx() as tx:
            tx.do("UPDATE scma_ny2027_spin_d2 SET claimed_at=?,claimed_by='999' WHERE prize='v30'",self.now)
        promo.reconcile(self.app)
        self.now=ny.END
        promo.reconcile(self.app)
        self.assertFalse(self.p.writes)
