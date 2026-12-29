"""Isolated owner-ledger tests. No Sapo calls, orders or real accounts."""
import base64
import json
import unittest
from unittest.mock import patch

from scm_identity import Stop
import scm_dec25
import scm_slab_relist as service
import test_scm_desk as fixture

OWNER=fixture.OWNER
PARTNER='888'


class TestSlabDrafts(unittest.TestCase):
    def setUp(self):
        self.case=fixture.Desk()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.db=self.case.db
        self.engine=self.case.engine
        self.db.live=self.db.bid_mode=True
        self.engine.provider=object()
        self.n=0
        with self.db.tx() as tx:
            for who in (PARTNER,'666','777'):
                tx.do('INSERT INTO scma_partner(cid,name,active) VALUES(?,?,?)',who,'Thẻ A',int(who!='777'))
                if who!='666':tx.do('INSERT INTO scma_partner_single(cid) VALUES(?)',who)

    def sale(self,title=None,category='single',state='expired',payment=None,owner=None):
        self.n+=1
        image=bytearray(base64.b64decode(fixture.PHOTO))
        image[25]=1+self.n  # distinct JPEG quantization tables survive metadata removal
        values=dict(self.case.fields,title=title or scm_dec25.SLAB[self.n-1],category=category,
                    photos=[base64.b64encode(image).decode()],opening=0,start=None,stop=self.db.now()+10)
        lot=self.case.write('save',**values)
        self.case.write('publishNow',id=lot,rev=1)
        now=self.db.now()
        stop=now-(100 if state=='won' else 50000)+self.n
        with self.db.tx() as tx:
            tx.do("""UPDATE scma_sale SET start=?,stop=?,leader='999',price=10000,bids=1,
                  status=?,deadline=? WHERE lot=?""",stop-100,stop,state,stop+43200,lot)
            tx.do('UPDATE scma_item SET start=?,stop=? WHERE id=?',stop-100,stop,lot)
            if owner:tx.do('INSERT INTO scma_partner_lot(lot,cid) VALUES(?,?)',lot,owner)
            if payment:
                tx.do("""INSERT INTO scma_winpay(lot,cid,sku,started,pid,variant,until_ts,state)
                      VALUES(?,'999',?,?,?,?,?,?)""",lot,'S'+lot,stop,str(self.n),str(self.n+20),stop+43200,payment)
        return lot

    def sheet(self,who=PARTNER):
        return service.preview(self.engine,OWNER,dict(partnerId=who))

    def request(self):
        return fixture.cmd('publishSlabs',partnerId=PARTNER,checkedPayment=True,noBan=True,token=self.sheet()['token'])

    def submit(self,data):
        return service.desk.mutate(self.engine,OWNER,data)

    def test_signed_owner_only_and_request_replay_binding(self):
        self.sale()
        def call(who,data):
            return service.desk.handle(fixture.KEY,self.engine,self.engine.info,dict(data,proof=fixture.proof(who)))
        lookup=dict(op='previewSlabs',partnerId=PARTNER)
        with self.assertRaisesRegex(Stop,'forbidden'):call(PARTNER,lookup)
        sheet=call(OWNER,lookup)
        data=fixture.cmd('publishSlabs',partnerId=PARTNER,checkedPayment=True,noBan=True,token=sheet['token'])
        with self.assertRaisesRegex(Stop,'forbidden'):call(PARTNER,data)
        result=call(OWNER,data)
        self.assertEqual(result,call(OWNER,data))
        with self.assertRaisesRegex(Stop,'duplicate'):call(OWNER,dict(data,partnerId='777'))

    def test_only_eligible_scm_slabs_selected(self):
        first=self.sale(category='auto')
        second=self.sale('Kevin De Bruyne | PSA 8.5')
        self.sale('1 Box SCM SLABAY 2025/26',category='auto')
        self.sale('SCM 10 chiếc',category='supplies')
        self.sale('Thẻ lẻ chưa chấm điểm')
        self.sale(state='paid')
        blocked=[self.sale(state='won'),self.sale(payment='review'),self.sale(payment='pending'),
                 self.sale(payment='ready'),self.sale(owner='666')]
        sheet=self.sheet()
        self.assertEqual([r['id'] for r in sheet['rows']],[first,second])
        self.assertEqual({r['id'] for r in sheet['skipped']},set(blocked))
        self.assertNotRegex(json.dumps(sheet),'leader|customer|price|deadline|stop|ceiling')
        self.assertTrue(all(r['reason'] for r in sheet['skipped']))
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_unpaid'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_stock_draft'))

    def test_each_scm_title_matches(self):
        for title in scm_dec25.SLAB:
            self.assertTrue(service._slab(dict(title=title,category=None,specs=None)))

    def test_hidden_drafts_do_not_republish_or_change_old_owner_or_ban(self):
        sources=[self.sale(),self.sale()]
        with self.db.tx() as tx:
            # A winner who accepted the nonpayment terms would otherwise be
            # eligible for the independent, explicitly requested ban action.
            tx.do("INSERT INTO scma_sale_offer VALUES(?,1,'999',10000,?,'offer',1)",sources[0],self.db.now()-51000)
            tx.do("INSERT INTO scma_offer_terms VALUES(?,1,?)",sources[0],service.unpaid.TERMS)
            self.assertTrue(service.unpaid._eligible(tx,sources[0],'999'))
        data=self.request()
        result=self.submit(data)
        self.assertTrue(result['saved'])
        self.assertEqual(result['id'],result['ids'][0])
        self.assertEqual(len(set(result['ids'])),2)
        self.assertEqual(result,self.submit(data))
        self.assertFalse(self.sheet()['rows'])
        self.assertEqual(len(self.sheet()['skipped']),2)
        with self.db.tx() as tx:
            private=service.drafts.list_drafts(tx,PARTNER)
            self.assertEqual([d['id'] for d in private],result['ids'])
            self.assertTrue(all(d['price'] is None and d['allowOffers'] and d['photo'] for d in private))
            self.assertNotRegex(json.dumps(private),'leader|customer|deadline|ceiling|opkey')
            self.assertFalse(service.drafts.list_drafts(tx,'666'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_partner_product'))
            self.assertFalse(tx.one("""SELECT 1 FROM scma_stock_draft d JOIN scma_item i ON i.id=d.source
                                     WHERE i.photos<>d.photos OR i.title<>d.name OR i.description<>d.description"""))
            self.assertEqual(tx.rows('SELECT source,cid,draft,code FROM scma_stock_draft ORDER BY source'),
                sorted([dict(source=s,cid=PARTNER,draft=d,code=s) for s,d in zip(sources,result['ids'])],
                       key=lambda r:r['source']))
            self.assertEqual(tx.one('SELECT count(*) AS n FROM scma_item')['n'],2)
            self.assertFalse(tx.one("SELECT 1 FROM scma_sale WHERE status<>'expired'"))
            self.assertFalse(tx.one('SELECT 1 FROM scma_partner_lot'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_relist'))
            self.assertFalse(tx.one("SELECT 1 FROM scma_unpaid WHERE banned<>0"))
            self.assertEqual(tx.one("SELECT count(*) AS n FROM scma_unpaid WHERE banned=0")['n'],2)
            self.assertEqual(tx.one("SELECT count(*) AS n FROM scma_staff_log WHERE action='publishSlabs'")['n'],2)
            self.assertFalse(service.unpaid.blocked(tx,'999'))
            item=dict(id=sources[0],sale=True,status='expired',leader='999',
                      deadline=tx.one('SELECT deadline FROM scma_sale WHERE lot=?',sources[0])['deadline'])
            service.unpaid.details(tx,item)
            self.assertFalse(item['canRelist'])
            cmd=dict(id=sources[0],customer='999',confirm='relist',checkedPayment=True,rev=2,banApplies=True,
                     price=10000,deadline=item['deadline'])
            with self.assertRaises(Stop):service.unpaid._target(tx,cmd,self.db.now(),'relist')
        with self.assertRaisesRegex(Stop,'changed'):
            self.case.write('relist',**{k:v for k,v in cmd.items() if k!='confirm'})

    def test_invalid_authority_stale_preview_and_late_payment(self):
        lot=self.sale()
        for who in ('666','777',OWNER,'0001',PARTNER+'0'):
            with self.assertRaises(Stop):self.sheet(who)
        data=self.request()
        for override in (dict(checkedPayment=1),dict(noBan=False),dict(confirm='relist'),dict(token='wrong'),
                         dict(first=self.db.now()+3600),dict(price=1000)):
            with self.assertRaises(Stop):self.submit(dict(data,**override))
        with self.db.tx() as tx:tx.do("UPDATE scma_item SET description='Mặt sau' WHERE id=?",lot)
        with self.assertRaisesRegex(Stop,'changed'):self.submit(data)
        data=self.request()
        original=service.unpaid.preflight
        def late(*args):
            checked=original(*args)
            with self.db.tx() as tx:tx.do("UPDATE scma_sale SET status='paid' WHERE lot=?",lot)
            return checked
        with patch.object(service.unpaid,'preflight',side_effect=late):
            with self.assertRaisesRegex(Stop,'changed'):self.submit(data)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_unpaid'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_stock_draft'))

    def test_older_and_latest_checkout_reconciled_in_order(self):
        old=self.sale('Wayne Rooney | SCM 10',payment='hidden')
        latest=self.sale('Wayne Rooney | SCM 10',payment='hidden')
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_unpaid SELECT lot,leader,?,?,deadline,price,0,'closed_checkout'
                  FROM scma_sale WHERE lot=?""",OWNER,self.db.now(),old)
            tx.do('INSERT INTO scma_relist VALUES(?,?,?,?)',old,latest,OWNER,self.db.now())
        self.assertEqual(self.sheet()['rows'],[dict(id=latest,title='Wayne Rooney | SCM 10',stockCode=old)])
        data=self.request()
        with patch('scm_winpay.verify_closed',side_effect=Stop('review')):
            with self.assertRaisesRegex(Stop,'review'):self.submit(data)
        with self.db.tx() as tx:self.assertFalse(tx.one('SELECT 1 FROM scma_stock_draft'))
        with patch('scm_winpay.verify_closed') as verify:
            self.submit(data)
        self.assertEqual([c.args[1] for c in verify.call_args_list],[old,latest])
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT source,code FROM scma_stock_draft'),dict(source=latest,code=old))

    def test_duplicate_or_missing_inventory_and_atomic_rollback(self):
        self.sale('Leo Messi | SCM 9')
        self.sale('Leo Messi | SCM 9',state='paid')
        missing=self.sale()
        with self.db.tx() as tx:tx.do("UPDATE scma_item SET photos='[]' WHERE id=?",missing)
        self.assertFalse(self.sheet()['rows'])
        self.assertEqual(len(self.sheet()['skipped']),2)
        self.sale()
        self.sale()
        data=self.request()
        original=service.drafts.import_slab
        def fail_second(*args):
            if args[0].one('SELECT 1 FROM scma_stock_draft'):raise Stop('stock_conflict')
            return original(*args)
        with patch.object(service.drafts,'import_slab',side_effect=fail_second):
            with self.assertRaisesRegex(Stop,'stock_conflict'):self.submit(data)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_unpaid'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_stock_draft'))
            self.assertFalse(tx.one("SELECT 1 FROM scma_staff_log WHERE action='publishSlabs'"))

    def test_existing_stock_and_ancestor_warehouse_are_protected(self):
        lot=self.sale()
        parent=self.sale(owner='666')
        child=self.sale()
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_unpaid SELECT lot,leader,?,?,deadline,price,0,'no_checkout'
                  FROM scma_sale WHERE lot=?""",OWNER,self.db.now(),parent)
            tx.do('INSERT INTO scma_relist VALUES(?,?,?,?)',parent,child,OWNER,self.db.now())
            tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,name,price,created,stage)
                  VALUES(?,'op','digest','s-abc','Thẻ khác',1000,?,'creating')""",PARTNER,self.db.now())
            service.stock.reserve_product(tx,PARTNER,'s-abc',lot,'Thẻ khác',[])
        sheet=self.sheet()
        self.assertFalse(sheet['rows'])
        skipped={r['id']:r['reason'] for r in sheet['skipped']}
        self.assertEqual(skipped[lot],service._SKIP['stock_conflict'])
        self.assertEqual(skipped[child],service._SKIP['foreign'])

    def test_checkout_identity_changes_while_provider_is_being_checked(self):
        lot=self.sale(payment='hidden')
        data=self.request()
        def changed_checkout(engine,source):
            self.assertEqual(source,lot)
            with self.db.tx() as tx:tx.do("UPDATE scma_winpay SET pid='new' WHERE lot=?",lot)
        with patch('scm_winpay.verify_closed',side_effect=changed_checkout):
            with self.assertRaisesRegex(Stop,'changed'):self.submit(data)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_unpaid'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_stock_draft'))

    def test_imported_stock_code_and_photos_stay_reserved(self):
        lot=self.sale()
        self.submit(self.request())
        with self.db.tx() as tx:
            item=tx.one('SELECT code,name,photos FROM scma_stock_draft WHERE source=?',lot)
            with self.assertRaisesRegex(Stop,'stock_conflict'):
                service.stock._check(tx,PARTNER,item['code'],'Thẻ khác',[])
            with self.assertRaisesRegex(Stop,'stock_conflict'):
                service.stock._check(tx,PARTNER,'ALT','Thẻ khác',json.loads(item['photos']))
            # A customer paying late must stop any price update or publication,
            # even after a draft already exists in the seller's private view.
            draft=service.drafts.list_drafts(tx,PARTNER)[0]
            tx.do("UPDATE scma_sale SET status='paid' WHERE lot=?",lot)
        change=dict(id=draft['id'],version=draft['version'],price=100000,allowOffers=True)
        request=dict(op='saveDraftPrices',confirm='saveDraftPrices',proof=None,rows=[change])
        with self.assertRaisesRegex(Stop,'review'):service.drafts.handle(self.engine,PARTNER,request)
        with self.db.tx() as tx:
            self.assertIsNone(service.drafts.list_drafts(tx,PARTNER)[0]['price'])
            self.assertFalse(tx.one('SELECT 1 FROM scma_partner_product'))
