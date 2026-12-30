"""Owner-gated, unpriced imports with a temporary ledger and simulated Sapo."""
import base64
import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import scm_desk as desk
import scm_identity as auth
import scm_mcp
import scm_partner
import scm_single_import as singles
import test_scm_stock_drafts as fixtures
from test_scm_partner import KEY, OWNER, sign
from test_scm_desk import PHOTO

SELLER=fixtures.PARTNER
EMAIL='seller@example.test'


def photo(n):
    raw=bytearray(base64.b64decode(PHOTO))
    raw[25]=n+20
    return base64.b64encode(raw).decode()


def command():
    return dict(op=singles.OP, email=EMAIL, warehouse='Thẻ A',
                items=[dict(code=f'C-{i}',name=f'Card {i}',description=f'2 sides {i}',
                            photos=[photo(i*2),photo(i*2+1)],thumb=photo(i*2)) for i in range(8)])


class ImportTests(TestCase):
    def setUp(self):
        f=self.f=fixtures.PartnerDrafts()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.engine,self.db,self.api=f.engine,f.db,f.api
        self.g=self.engine.mcp_gateway=scm_mcp.Gateway(self.engine,KEY)
        self.resolve=self.enterContext(patch.object(singles.scm_access,'resolve',return_value=dict(id=SELLER)))
        self.cmd=command()

    def owner(self,mode,who=OWNER,**data):
        return desk.handle(KEY,self.engine,self.engine.info,dict(op='mcp',proof=sign(who),mode=mode,**data))

    def pending(self):
        return [d for d in self.f.call('view')['drafts'] if 'thumb' in d]

    def apply(self):
        plan=self.owner('local',calls=[self.cmd])
        return self.owner('approve',ref=plan['ref'],confirm='apply',approval=plan['approval'])['result']

    def test_remote_review_and_private_drafts(self):
        job=self.g.request([self.cmd])
        ref=job['review'].split('#')[-1]
        self.resolve.assert_not_called()
        with self.assertRaises(auth.Stop):self.owner('inspect',SELLER,ref=ref)
        self.assertNotIn('pairs',self.owner('inspect',ref=ref)['calls'][0])
        self.assertEqual(self.pending(),[])
        r=self.owner('preview',ref=ref)
        self.assertEqual(r['calls'][0]['pairs'],[x['photos'] for x in self.cmd['items']])
        self.assertTrue(r['preview'][singles.OP]['hidden'])
        self.assertEqual(self.pending(),[])
        self.assertEqual(self.g.result(job['receipt']),{'status':'waiting_owner'})
        self.owner('approve',ref=ref,approval=r['approval'],confirm='apply')
        out=self.g.result(job['receipt'])[singles.OP]
        self.assertEqual((out['created'],out['photos'],out['hidden'],out['priced']),(8,16,8,0))
        self.assertTrue(out['verified'])
        self.assertNotIn(EMAIL,str(out))
        self.assertNotIn(photo(1),str(out))
        self.assertEqual([d['stockCode'] for d in self.pending()],out['codes'])
        self.assertTrue(all(not r['photo'] and not r['locked'] and r['price'] is None for r in self.pending()))
        self.assertFalse(self.api.writes)
        self.assertFalse(self.f.call('view',fixtures.OTHER)['drafts'])
        self.assertEqual(len(self.f.call('catalogFor',OWNER,id=SELLER)['drafts']),10)
        with self.db.tx() as tx:
            self.assertEqual(len(tx.rows('SELECT * FROM scma_item')),2)
            self.assertEqual(len(tx.rows('SELECT * FROM scma_unpaid')),2)
            self.assertEqual(tx.rows('PRAGMA foreign_key_check'),[])
            entry=tx.one('SELECT source,photos FROM scma_single_draft')
        with self.assertRaises(auth.Stop):desk.photo_bytes(self.db,entry['source'],json.loads(entry['photos'])[0],True)
        with self.assertRaisesRegex(auth.Stop,'stock_conflict'):self.owner('local',calls=[self.cmd])

    def test_reject_target_change_and_forbid_wrong_warehouse(self):
        with self.assertRaisesRegex(auth.Stop,'wrong_warehouse'):
            self.owner('local',calls=[dict(self.cmd,warehouse='No')])
        plan=self.owner('local',calls=[self.cmd])
        self.resolve.return_value=dict(id=fixtures.OTHER)
        out=self.owner('approve',ref=plan['ref'],confirm='apply',approval=plan['approval'])
        self.assertEqual(out['result']['status'],'review')
        with self.db.tx() as tx:self.assertFalse(tx.rows('SELECT * FROM scma_single_draft'))

    def test_price_then_explicit_show_only(self):
        self.assertTrue(self.apply()[singles.OP]['verified'])
        d=self.pending()[0]
        record=dict(id=d['id'],version=d['version'])
        with self.assertRaises(auth.Stop):self.f.call('showDraft',**record)
        row=dict(record,price=112000,allowOffers=False)
        with self.assertRaises(auth.Stop):self.f.call('saveDraftPrices',fixtures.OTHER,rows=[row])
        with self.assertRaises(auth.Stop):self.f.call('saveDraftPrices',rows=[dict(row,price=0)])
        self.f.call('saveDraftPrices',rows=[row,self.f.prices()[0]])
        self.assertEqual(self.pending()[0]['price'],112000)
        self.assertFalse(self.api.writes)
        record.update(version=d['version']+1)
        with self.assertRaises(auth.Stop):self.f.call('showDraft',fixtures.OTHER,**record)
        self.assertTrue(self.f.call('showDraft',**record)['published'])
        self.assertEqual(len(self.pending()),7)
        import hashlib
        import scm_partner_catalog as catalogue
        urls=[p[2]['image']['src'] for p in self.api.writes if 'image' in p[2]]
        self.assertEqual(len(urls),2)
        for url,encoded in zip(urls,self.cmd['items'][0]['photos']):
            self.assertTrue(url.startswith(desk.SERVICE+'/import-photo/'))
            ticket,name=url.rsplit('/',2)[-2:]
            key=hashlib.sha256(base64.b64decode(encoded)).hexdigest()
            self.assertEqual(name,key+'.jpg')
            self.assertIsNone(catalogue.transfer_photo(ticket,key))
        self.assertEqual(self.api.products[0]['variants'][0]['inventory_quantity'],1)
        self.assertEqual(self.api.products[0]['variants'][0]['price'],112000)
        self.assertEqual(self.f.call('view')['products'][0]['thumb'],d['thumb'])

    def test_invalid_packages_and_rollback(self):
        for change in ({'price':0},{'name':'<bad>'},{'photos':[photo(0)]},
                       {'photos':[photo(2),photo(3)]},{'code':'C-0'},{'thumb':'broken'}):
            cmd=deepcopy(self.cmd)
            cmd['items'][-1].update(change)
            with self.assertRaises(auth.Stop):self.g.request([cmd])
        with self.assertRaises(auth.Stop):self.g.request([dict(self.cmd,items=self.cmd['items']*2)])
        with self.assertRaises(auth.Stop):self.g.request([dict(self.cmd,items=['x'*singles.MAX_CALL])])
        with patch.object(singles.drafts,'_private_images',side_effect=auth.Stop('photo_required')):
            self.assertEqual(self.apply()['status'],'review')
        self.assertEqual(self.pending(),[])
        self.assertFalse(self.api.writes)
