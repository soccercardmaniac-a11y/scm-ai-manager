import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from scm_identity import Stop
import unittest
import uuid
import scm_listing_revision as correction
import scm_desk
import scm_auctions
from test_scm_desk import T, OWNER, cmd
import test_scm_desk


class ListingRevision(unittest.TestCase):
    def setUp(self):
        test_scm_desk.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.engine.provider=object()
        self.fields.update(opening=0)
        self.lot=scm_desk.mutate(self.engine, OWNER, cmd('save',**self.fields))['id']
        scm_desk.mutate(self.engine, OWNER, cmd('publishSale',id=self.lot,rev=1))
        self.t=T+12
        self.job=dict(expires=T+100,lot=self.lot,title=self.fields['title'],opening=0,
                      end=self.fields['stop'],before=self.fields['description'],after='Bộ sưu tập\n\nThông tin hộp')

    def test_preserves_active_auction_and_winner(self):
        with self.db.tx() as tx:
            scm_auctions.place(tx,'222',dict(lot=self.lot,price=45000,key=str(uuid.uuid4()),version=0),self.t)
        before=self.db.snapshot()['lots'][0]
        self.assertEqual(correction.apply(self.db,self.job),'published')
        self.assertEqual(correction.apply(self.db,self.job),'current')
        after=self.db.snapshot()['lots'][0]
        self.assertEqual(after,dict(before,description=self.job['after']))
        detail=scm_desk.detail(self.db,dict(id=self.lot))
        self.assertEqual(detail['item']['description'],self.job['after'])
        self.assertEqual(detail['item']['rev'],3)
        self.assertEqual(detail['history'][0]['action'],'Cập nhật mô tả sản phẩm')
        self.t=self.job['end']
        with self.db.tx() as tx:
            result=scm_auctions.public(tx,'222',self.t)[0]
        self.assertEqual((result['winner'],result['due'],result['deadline']),(True,1000,self.t+43200))

    def test_reference_price_is_display_only(self):
        with self.db.tx() as tx:
            scm_desk.set_specs(tx,self.lot,dict(boxes=1,packs=10,cards=6,notes='Ghi chú'))
            scm_auctions.place(tx,'222',dict(lot=self.lot,price=23000,key=str(uuid.uuid4()),version=0),self.t)
            old=tx.one("SELECT * FROM scma_sale WHERE lot=?",self.lot)
        before=self.db.snapshot('222')['lots'][0]
        job=dict(self.job,referencePrice=1450000,shareCode=before['shareCode'])
        for change in (dict(title='Other'),dict(shareCode=10100),dict(end=self.t),dict(opening=1)):
            self.assertNotEqual(correction.add_reference(self.db,dict(job,**change)),'published')
        for invalid in (0,-1,12.3,True,'1450k',10**11):
            with self.assertRaises(Stop):correction.add_reference(self.db,dict(job,referencePrice=invalid))
        self.assertEqual(correction.add_reference(self.db,job),'published')
        self.assertEqual(correction.add_reference(self.db,job),'current')
        self.assertEqual(correction.add_reference(self.db,dict(job,referencePrice=25000)),'conflict')
        self.assertEqual(self.db.snapshot('222')['lots'][0],dict(before,specs=dict(before['specs'],referencePrice=1450000)))
        with self.db.tx() as tx:self.assertEqual(old,tx.one("SELECT * FROM scma_sale WHERE lot=?",self.lot))
        self.t=job['end']
        self.assertEqual(self.db.snapshot('222')['lots'][0]['due'],1000)

    def test_stale_release_or_wrong_item(self):
        for change in (dict(title='Other'),dict(opening=1),dict(lot='OTHER'),dict(before='Other'),
                       dict(end=T+200),dict(expires=self.t),dict(after='')):
            self.assertNotEqual(correction.apply(self.db,dict(self.job,**change)),'published')
        self.assertEqual(self.db.snapshot()['lots'][0]['description'],self.job['before'])
        self.t=T+600
        self.assertEqual(correction.apply(self.db,dict(self.job,expires=self.t+40)),'expired')

    def configure_detail(self):
        root=Path(self.db.path).parent
        asset=root/'extra.jpg'
        # Small synthetic JPEG with a distinct quantization table.
        data=bytearray(scm_desk.safe_jpeg(test_scm_desk.PHOTO))
        data[data.index(b'\xff\xdb')+5]+=1
        self.photo=bytes(data)
        asset.write_bytes(self.photo)
        self.job.update(append_sha256=hashlib.sha256(self.photo).hexdigest(),
                        specs=dict(boxes=1,packs=10,cards=6,notes='Ảnh minh họa'))
        (root/'portal_release.json').write_text(json.dumps(dict(expires=self.job['expires'],listing=self.job)))
        mocks=patch.multiple(correction,ROOT=root,EXTRA=asset)
        mocks.start()
        self.addCleanup(mocks.stop)

    def test_append_display_fields_preserves_bids_and_original_cover(self):
        self.configure_detail()
        with self.db.tx() as tx:
            scm_auctions.place(tx,'222',dict(lot=self.lot,price=45000,key=str(uuid.uuid4()),version=0),self.t)
            bids=tx.rows('SELECT * FROM scma_sale_bid')
            sale=tx.rows('SELECT * FROM scma_sale')
        before=self.db.snapshot()['lots'][0]
        original=scm_desk.public_cover(self.db,before['shareCode'])
        for expected in ('published','current'):
            self.assertEqual(correction.publish(self.engine),expected)
            self.assertEqual(self.engine.info['product_detail'],dict(verified=True,photo_count=2,
                             share_code=before['shareCode'],boxes=1,packs=10,cards=6))
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT * FROM scma_sale_bid'),bids)
            self.assertEqual(tx.rows('SELECT * FROM scma_sale'),sale)
            self.assertEqual(tx.one("SELECT count(*) AS n FROM scma_staff_log WHERE cid='release'")['n'],1)
        after=self.db.snapshot()['lots'][0]
        self.assertEqual(after,dict(before,photos=before['photos']+[scm_desk.photo_url(self.lot,self.job['append_sha256'])],
                                    specs=self.job['specs'],description=self.job['after']))
        self.assertEqual(scm_desk.public_cover(self.db,before['shareCode']),original)
        self.assertEqual(scm_desk.photo_bytes(self.db,self.lot,self.job['append_sha256'],True),self.photo)

    def test_invalid_asset_invalid_specs_or_failed_write_never_revise(self):
        self.configure_detail()
        before=self.db.snapshot()['lots'][0]
        self.assertEqual(correction.apply(self.db,dict(self.job,append_sha256='0'*64)),'invalid')
        with self.assertRaises(Stop):
            correction.apply(self.db,dict(self.job,specs=dict(boxes=1,cards=0)))
        with patch.object(scm_desk,'store_photo',side_effect=OSError),self.assertRaises(OSError):
            correction.publish(self.engine)
        self.assertEqual(self.engine.info['product_detail'],dict(verified=False))
        self.assertEqual(self.db.snapshot()['lots'][0],before)
        self.assertEqual(scm_desk.detail(self.db,dict(id=self.lot))['item']['rev'],2)

    def test_gallery_capacity_and_conflicting_specs(self):
        self.configure_detail()
        with self.db.tx() as tx:
            scm_desk.set_specs(tx,self.lot,dict(cards=2))
        self.assertEqual(correction.publish(self.engine),'conflict')
        with self.db.tx() as tx:
            scm_desk.set_specs(tx,self.lot,{})
            photos=json.loads(tx.one('SELECT photos FROM scma_item WHERE id=?',self.lot)['photos'])
            tx.do('UPDATE scma_item SET photos=? WHERE id=?',json.dumps(photos+['a'*64,'b'*64,'c'*64]),self.lot)
        self.assertEqual(correction.publish(self.engine),'conflict')
        self.assertEqual(self.db.snapshot()['lots'][0]['description'],self.job['before'])


class BoxRevision(unittest.TestCase):
    def setUp(self):
        test_scm_desk.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.engine.provider=object()
        root=Path(self.db.path).parent
        self.enterContext(patch.object(correction,'ROOT',root))
        (root/'portal_release.json').write_text('{}')
        self.path=root/'auction_box_revision.json'
        # Use real share triggers and auction publication. One adjacent sale stays untouched.
        for n in range(1,14):
            specs=dict(boxes=1,referencePrice=300000+n,notes='Thông tin cũ')
            values=dict(self.fields,title='1 Box mẫu '+str(n),specs=specs,opening=0,
                        stop=T+600+n*120,category='box')
            lot=scm_desk.mutate(self.engine,OWNER,cmd('save',**values))['id']
            scm_desk.mutate(self.engine,OWNER,cmd('publishSale',id=lot,rev=1))
        self.t=T+12
        self.jobs=[]
        for row in self.db.snapshot()['lots']:
            code=row['shareCode']
            if code<10007:continue
            with self.db.tx() as tx:
                scm_auctions.place(tx,'222',dict(lot=row['id'],price=55000,key=str(uuid.uuid4()),version=0),self.t)
            new=dict(row['specs'],notes='Ảnh minh họa',packs=3,cards=4)
            if code in (10007,10008):
                del new['packs'],new['cards']
                new['graded']=3
            self.jobs.append(dict(shareCode=code,title=row['title'],opening=0,end=row['end'],
                                  before=row['description'],beforeSpecs=row['specs'],
                                  after='Thông tin mới\n\nChi tiết '+str(code),specs=new))
        self.bundle=dict(expires=T+350,listings=self.jobs)

    def release(self):
        self.path.write_text(json.dumps(self.bundle,ensure_ascii=False),encoding='utf-8')
        return correction.publish(self.engine)

    def capture(self):
        tables=['scma_sale','scma_sale_bid','scma_sale_offer','scma_share','scma_item',
                'scma_specs','scma_staff_log']
        with self.db.tx() as tx:
            return {table:tx.rows('SELECT * FROM '+table+' ORDER BY rowid') for table in tables}

    def test_storefront_preserves_prices_images_schedule_bids_and_roles(self):
        prior=self.capture()
        original={i['shareCode']:i for i in self.db.snapshot('222')['lots']}
        self.assertEqual(self.release(),dict(state='published',count=7,verified=True,
                         shareCodes=list(range(10007,10014)),changed=7))
        updated=self.capture()
        for name in ('scma_sale','scma_sale_bid','scma_sale_offer','scma_share'):
            self.assertEqual(updated[name],prior[name])
        self.assertEqual(len(updated['scma_staff_log']),len(prior['scma_staff_log'])+7)
        for job in self.jobs:
            item=original[job['shareCode']]
            item.update(description=job['after'],specs=job['specs'])
            detail=scm_desk.detail(self.db,dict(id=item['id']))
            self.assertEqual(detail['item']['rev'],3)
            self.assertEqual(detail['history'][0]['action'],'Cập nhật mô tả và quy cách box')
        self.assertEqual({i['shareCode']:i for i in self.db.snapshot('222')['lots']},original)
        self.assertEqual(self.release()['state'],'current')
        self.assertEqual(self.capture(),updated)
        # Even if a subsequent correction restores the old description, an old release cannot replay.
        with self.db.tx() as tx:
            job=self.jobs[-1]
            tx.do('UPDATE scma_item SET description=? WHERE id=?',job['before'],original[job['shareCode']]['id'])
        self.assertEqual(self.release()['state'],'conflict')

    def test_atomic_rejection_on_last_mismatch_or_invalid_values(self):
        prior=self.capture()
        last=self.jobs[-1]
        for wrong in [dict(lot='unrelated'),dict(title='1 Other'),dict(end=last['end']-1),
                      dict(before='stale'),dict(beforeSpecs=dict(last['beforeSpecs'],notes='stale')),
                      dict(specs=dict(last['specs'],cards=0)),dict(specs=dict(last['specs'],packs=-1)),
                      dict(specs=dict(last['specs'],referencePrice=10)),dict(specs=dict(last['specs'],notes='a'*801)),
                      dict(specs=dict(last['specs'],extra='untrusted')),dict(opening=1),
                      dict(after=''),dict(after='x'*2401),dict(after='a\x00b'),
                      dict(shareCode=self.jobs[0]['shareCode']),dict(shareCode=10006)]:
            with self.subTest(wrong=list(wrong)):
                self.jobs[-1]=dict(last,**wrong)
                result=self.release()
                self.assertFalse(result['verified'])
                self.assertEqual(result['count'],0)
                self.assertNotIn('SCM-',str(result))
                self.assertEqual(self.capture(),prior)

    def test_expiry_offline_or_partner_listing_blocks_all(self):
        prior=self.capture()
        for t in (self.t-1,self.t,self.t+3600):
            self.bundle['expires']=t
            self.assertEqual(self.release()['state'],'expired')
        self.bundle['expires']=self.t+120
        self.info['backup']='not_checked'
        self.assertEqual(self.release(),'storage')
        self.info['backup']='verified'
        self.db.bid_mode=False
        self.assertEqual(self.release(),'inactive')
        self.db.bid_mode=True
        self.assertEqual(self.capture(),prior)
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner VALUES('12','Kho mẫu',1,?)",self.t)
            tx.do("INSERT INTO scma_partner_lot(lot,cid) SELECT lot,'12' FROM scma_share WHERE id=?",
                  self.jobs[-1]['shareCode']-10000)
        self.assertEqual(self.release()['state'],'inactive')
        self.assertEqual(self.capture(),prior)

    def test_readback_and_end_race_roll_back(self):
        prior=self.capture()
        with patch.object(scm_desk,'decorate',return_value=None):
            self.assertEqual(self.release()['state'],'details')
        self.assertEqual(self.capture(),prior)
        with patch.object(self.db,'now',side_effect=[self.t,self.bundle['expires']]):
            self.assertEqual(self.release()['state'],'expired')
        self.assertEqual(self.capture(),prior)
        self.t=min(j['end'] for j in self.jobs)
        self.bundle['expires']=self.t+60
        self.assertEqual(self.release()['state'],'inactive')
        self.assertEqual(self.capture(),prior)
