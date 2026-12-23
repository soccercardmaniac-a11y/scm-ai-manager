"""Auction-media tests with temporary files and a real local Ledger."""
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import scm_desk
from scm_ledger import Ledger
import scm_retention as ret
from test_scm_desk import GATE, PHOTO, T, V


class Retention(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now=T+100*ret.DAY
        self.db=Ledger(temp.name+'/auction',GATE,V,False,lambda:self.now)
        self.db.bid_mode=self.db.live=True
        self.root=scm_desk.folder(self.db)
        self.count=0

    def photo(self,days=50):
        self.count+=1
        jpg=scm_desk.safe_jpeg(PHOTO)
        # Unique, valid JPEG comment for every test image
        raw=jpg[:2]+b'\xff\xfe\x00\x06'+self.count.to_bytes(4,'big')+jpg[2:]
        key=scm_desk.store_photo(self.db,raw)
        t=self.now-days*ret.DAY
        os.utime(self.file(key),(t,t))
        return key

    def file(self,key):
        return self.root/(key+'.jpg')

    def item(self,lot,keys,status='empty',days=40,delivery='stack',pickup=31):
        stop=self.now-days*ret.DAY
        phase=status if status in ('archived','draft','preview') else 'listed'
        won=status in ('expired','paid','won')
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_item VALUES(?,?,?,?,?,?,?,?,?,1,?)',
                  lot,lot,'description',json.dumps(keys),stop-100,stop,0,1000,phase,stop-100)
            if phase!='listed':
                return
            tx.do("""INSERT INTO scma_sale(lot,start,stop,opening,status,leader,price,bids,deadline)
                   VALUES(?,?,?,1000,?,?,1000,?,?)""",lot,stop-100,stop,status,
                   '222' if won else None,int(won),stop+43200 if won else None)
            if won:
                tx.do("INSERT INTO scma_sale_bid VALUES(?,1,'222',1000,?)",lot,stop-10)
                tx.do("INSERT INTO scma_sale_offer VALUES(?,1,'222',8000,?,?,1)",lot,stop-10,'op'+lot)
            if status=='paid':
                tx.do("""INSERT INTO scma_winpay(lot,cid,sku,started,pid,variant,until_ts,state,oid,
                       receipt,ref,paid_at,fulfillment,collected_at) VALUES(?,'222',?,?,?,?,?,'paid',?,?,?,?,?,?)""",
                       lot,'sku'+lot,stop+1,'pid'+lot,'v'+lot,stop+400,'oid'+lot,'r'+lot,'ref'+lot,
                       stop+2,delivery,self.now-pickup*ret.DAY if pickup else None)

    def sweep(self,pressure=False):
        disk=SimpleNamespace(total=1024*ret.MIB,free=(200 if pressure else 500)*ret.MIB)
        with patch.object(ret.shutil,'disk_usage',return_value=disk):
            return ret.run(self.db)

    def test_orphans_aged_only_regular_valid_unique(self):
        lost=self.photo(7)
        size=self.file(lost).stat().st_size
        young=self.photo(6)
        linked=self.photo()
        hard=self.photo()
        self.file(linked).unlink()
        self.file(linked).symlink_to(self.file(hard))
        os.link(self.file(hard),self.root/'other')
        bad=self.photo()
        self.file(bad).write_bytes(self.file(hard).read_bytes())
        os.utime(self.file(bad),(T,T))
        result=self.sweep()
        self.assertEqual(result['removedFiles'],1)
        self.assertEqual(result['reclaimedBytes'],size)
        self.assertFalse(self.file(lost).exists())
        self.assertTrue(all(self.file(k).exists() for k in (young,linked,hard,bad)))
        self.assertEqual(self.sweep(True)['removedFiles'],0)

    def test_shared_images_and_protected_states(self):
        shared=self.photo()
        doomed=self.photo()
        self.item('closed',[shared,doomed])
        self.item('current',[shared],'open',-1)
        cases=['draft','archived','preview','open','won','expired']
        for state in cases:
            self.item(state,[self.photo()],state)
        self.item('kept',[self.photo()],'paid',pickup=None)
        self.item('ship',[self.photo()],'paid',delivery='ship',pickup=None)
        self.item('recentlyCollected',[self.photo()],'paid',pickup=20)
        self.item('contradiction',[self.photo()],'paid')
        self.item('void',[self.photo()],'paid')
        self.item('review',[self.photo()],'paid')
        self.item('newPhoto',[self.photo(6)])
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_partner_stack(token,seller,oid,customer,origin,lot,number,created,
                     lines,fingerprint,state) VALUES('key','scm','oidcontradiction','222','winner',
                     'contradiction','order',?,'[]','hash','kept')""",T)
            tx.do("INSERT INTO scma_void_order VALUES('bad','void',?)",T)
            tx.do("UPDATE scma_winpay SET state='review',collected_at=NULL WHERE lot='review'")
        result=self.sweep(True)
        self.assertEqual(result['hiddenLots'],1)
        self.assertEqual(result['removedFiles'],1)
        self.assertTrue(self.file(shared).exists())
        self.assertFalse(self.file(doomed).exists())
        with self.db.tx() as tx:
            self.assertEqual(tx.rows("SELECT id FROM scma_item WHERE photos='[]'"),[dict(id='closed')])
            self.assertEqual(json.loads(tx.one("SELECT photos FROM scma_media_archive")['photos']),[shared,doomed])

    def test_legacy_and_partner_references(self):
        self.item('partner',[self.photo()])
        stock=self.photo()
        legacy=self.photo()
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('999',1)")
            tx.do("INSERT INTO scma_partner_lot VALUES('partner','999')")
            tx.do("""INSERT INTO scma_partner_stock(cid,lot,code,code_key,title_key,photos)
                     VALUES('999','partner','X','x','title',?)""",json.dumps([stock]))
            tx.do("""INSERT INTO scma_lot(id,title,image,start,stop,opening,step,status,price)
                     VALUES('old','old',?,?,?,1000000,10000,'won',1000000)""",
                     '/auction/'+legacy+'.jpg',T,T+1)
        result=self.sweep(True)
        self.assertEqual(result['protectedFiles'],3)
        self.assertEqual(result['hiddenLots'],0)
        self.assertEqual(result['removedFiles'],0)

    def test_pressure_only_accelerates_no_bids(self):
        self.item('standard',[self.photo()],'empty',30)
        self.item('urgent',[self.photo()],'cancelled',7)
        self.item('soon',[self.photo()],'empty',6)
        self.item('picked',[self.photo()],'paid',29,pickup=28)
        self.assertEqual(self.sweep()['hiddenLots'],1)
        result=self.sweep(True)
        self.assertTrue(result['pressure'])
        self.assertEqual(result['hiddenLots'],1)
        with self.db.tx() as tx:
            self.assertEqual({r['lot'] for r in tx.rows("SELECT lot FROM scma_media_archive")},
                             {'standard','urgent'})

    def test_collected_paid_and_relisted_history_survives(self):
        key=self.photo()
        self.item('paid',[key],'paid')
        self.item('prior',[key],'expired',days=55)
        self.item('waiting',[self.photo()],'expired',days=55)
        self.item('draft',[self.photo()],'draft')
        self.item('stillRelistable',[self.photo()],'expired',days=55)
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_unpaid SELECT lot,'222','111',deadline+1,deadline,price,1,'no_checkout'
                     FROM scma_sale WHERE status='expired'""")
            tx.do("""INSERT INTO scma_relist SELECT lot,CASE WHEN lot='prior' THEN 'paid' ELSE 'draft' END,
                     '111',at+1 FROM scma_unpaid WHERE lot<>'stillRelistable'""")
            tables=['scma_sale','scma_sale_bid','scma_sale_offer','scma_winpay','scma_relist','scma_unpaid']
            before={table:tx.rows('SELECT * FROM '+table) for table in tables}
        result=self.sweep()
        self.assertEqual(result['hiddenLots'],2)
        self.assertEqual(result['removedFiles'],1)
        self.assertFalse(self.file(key).exists())
        with self.db.tx() as tx:
            self.assertEqual(before,{table:tx.rows('SELECT * FROM '+table) for table in tables})
            self.assertEqual({r['id'] for r in tx.rows("SELECT id FROM scma_item WHERE photos='[]'")},
                             {'prior','paid'})
        history={lot['id']:lot for lot in self.db.snapshot('222')['lots']}
        self.assertTrue(history['paid']['paid'])
        self.assertEqual(history['paid']['description'],'description')
        self.assertEqual(history['paid']['photos'],[])
        self.assertIsNone(history['paid']['image'])
        self.assertTrue(self.db.validate())
        self.assertEqual(self.sweep(True)['hiddenLots'],0)

    def test_relist_with_new_dispute_protects_both(self):
        self.item('original',[self.photo()],'expired',days=55)
        self.item('next',[self.photo()],'empty')
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_unpaid SELECT lot,'222','111',deadline+1,deadline,price,1,'no_checkout'
                     FROM scma_sale WHERE status='expired'""")
            tx.do("INSERT INTO scma_relist SELECT lot,'next','111',at+1 FROM scma_unpaid")
            tx.do("""INSERT INTO scma_winpay(lot,cid,sku,started,until_ts,state)
                     VALUES('original','222','sku',?,?,'review')""",T,T+10)
        result=self.sweep(True)
        self.assertEqual((result['hiddenLots'],result['removedFiles']),(0,0))

    def test_new_reference_after_archive_commit_protects_file(self):
        photo=self.photo()
        self.item('old',[photo])
        scan=ret._references
        def during_sweep(tx):
            if tx.one("SELECT 1 FROM scma_media_archive WHERE lot='old'"):
                tx.do("""INSERT INTO scma_item VALUES('new','title','text',?,?,?,0,1000,'draft',1,?)""",
                      json.dumps([photo]),self.now,self.now+100,self.now)
            return scan(tx)
        with patch.object(ret,'_references',side_effect=during_sweep):
            result=self.sweep()
        self.assertEqual((result['hiddenLots'],result['removedFiles']),(1,0))
        self.assertTrue(self.file(photo).exists())

    def test_file_replaced_during_validation(self):
        photo=self.photo()
        self.item('old',[photo])
        verify=ret._valid
        def during_check(fd,k,info):
            value=verify(fd,k,info)
            replace=self.root/'fresh'
            replace.write_bytes(self.file(k).read_bytes())
            os.replace(replace,self.file(k))
            return value
        with patch.object(ret,'_valid',side_effect=during_check):
            result=self.sweep(True)
        self.assertEqual((result['hiddenLots'],result['removedFiles']),(0,0))
        self.assertTrue(self.file(photo).exists())

    def test_concurrent_draft_and_dispute_take_priority(self):
        orphan=self.photo()
        received=self.photo()
        self.item('winner',[received],'paid')
        verify=ret._valid
        def during_check(fd,k,info):
            value=verify(fd,k,info)
            if k==orphan:
                self.item('new',[k],'draft')
            else:
                with self.db.tx() as tx:
                    tx.do("UPDATE scma_winpay SET state='review',collected_at=NULL WHERE lot='winner'")
            return value
        with patch.object(ret,'_valid',side_effect=during_check):
            result=self.sweep()
        self.assertEqual(result['hiddenLots'],0)
        self.assertEqual(result['removedFiles'],0)
        self.assertTrue(all(self.file(k).exists() for k in (orphan,received)))

    def test_abort_on_bad_index(self):
        lost=self.photo()
        self.item('bad',[self.photo()])
        with self.db.tx() as tx:
            tx.do("UPDATE scma_item SET photos='broken'")
        with self.assertRaises(ValueError):
            self.sweep()
        self.assertTrue(self.file(lost).exists())

    def test_failed_unlink_retry_does_not_repeat_archive(self):
        self.item('closed',[self.photo()])
        with patch.object(ret.os,'unlink',side_effect=OSError('io')):
            with self.assertRaises(OSError):
                self.sweep()
        result=self.sweep()
        self.assertEqual((result['hiddenLots'],result['removedFiles']),(0,1))

    def test_bounded_batches(self):
        for n in range(4):
            self.item(str(n),[self.photo()])
        with patch.object(ret,'BATCH',2),patch.object(ret,'MAX_FILES',1):
            first=self.sweep()
            self.assertTrue(first['more'])
            self.assertEqual((first['hiddenLots'],first['removedFiles']),(2,1))
            for _ in range(3):
                last=self.sweep()
            self.assertFalse(last['more'])
            self.assertEqual(list(self.root.iterdir()),[])


if __name__=='__main__':
    unittest.main()
