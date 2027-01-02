"""Isolated stock and certificate ledger. No Sapo, Drive or production images."""
import base64
import json
import os
from unittest import TestCase
from unittest.mock import patch

import scm_desk as desk
import scm_grade_stock as sync
import scm_grading as grades
import scm_grading_photos as media
from scm_identity import Stop
import test_scm_grading as grade_fixture
import test_scm_slab_relist as fixture

OWNER,PARTNER=fixture.OWNER,fixture.PARTNER
FRONT=base64.b64decode(fixture.fixture.PHOTO)
TITLE='Nicolò Fagioli – 2022/23 Topps Chrome UCL Refractor RC #53 | SCM 10'


def card(n,person='NICOLO FAGIOLI #53',points='10',insert='REFRACTOR'):
    return [n,'SCGR'+str(n),'Gem MT',points,'10','10','10','',insert,person,'2022/23 Topps Chrome UCL']


class GradeStock(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,grade_fixture.bootstrap()))
        self.fixture=fixture.TestSlabDrafts()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.engine=self.fixture.engine
        self.db=self.engine.db
        self.reg=grades.Registry(self.db,fixture.fixture.KEY,{})
        self.reg.load()
        rows=[card(100),card(101,'LEVI COLWILL #145'),card(102,points='9.5'),card(103),
              card(104,insert='SPACKLE'),card(105,'NICOLO FAGIOLI #55')]
        cards,errors=grades.prepare(rows)
        self.assertFalse(errors)
        self.reg._commit(cards,{})
        self.photos=self.reg.photos=self.engine.grading_photos=media.Photos(self.reg)
        self.n=0

    def add(self,title=TITLE,description='SCGR100',count=2,extra=0):
        lot=self.fixture.sale(title)
        self.n+=1
        keys=[]
        for n in range(count):
            raw=bytearray(FRONT)
            raw[25]=self.n*4+n+1
            if extra:raw[-2:-2]=bytes(extra)
            keys.append(desk.store_photo(self.db,bytes(raw)))
        with self.db.tx() as tx:
            tx.do('UPDATE scma_item SET photos=?,description=? WHERE id=?',json.dumps(keys),description,lot)
        return lot

    def import_all(self):
        return self.fixture.submit(self.fixture.request())['ids']

    def preview(self,cid=OWNER,warehouse=PARTNER):
        return sync.preview(self.engine,cid,dict(op='previewGradeStock',id=warehouse))

    def payload(self,*certs):
        plan=self.preview()
        return dict(op='syncGradeStock',id=PARTNER,confirm='syncGradeStock',token=plan['token'],
                    items=[dict(draft=r['draft'],code=c) for r,c in zip(plan['rows'],certs)])

    def publish(self,data):
        return sync.sync(self.engine,OWNER,data)

    def test_commit_both_faces_with_same_public_identity_and_no_private_information(self):
        self.add(description='Cert #SCGR 100, grade 10\nkhách hàng 777\noperator@example.com')
        self.import_all()
        row=self.preview()['rows'][0]
        self.assertEqual((row['state'],row['code']),('ready','SCGR100'))
        self.assertEqual(len(row['photos']),2)
        self.assertEqual(set(row['card']),{'code','grade','player','series','insert'})
        self.assertNotRegex(json.dumps(row),'777|operator|leader|opkey|rev|deadline')
        data=self.payload('SCGR100')
        self.assertEqual(self.publish(data),dict(saved=True,count=1,codes=['SCGR100']))
        self.assertEqual(self.preview()['rows'][0]['state'],'existing')
        with self.assertRaisesRegex(Stop,'changed'):self.publish(data)
        cert=self.reg.lookup(dict(code='SCGR100'))
        self.assertEqual(cert['card']['player'],'NICOLO FAGIOLI #53')
        self.photos=media.Photos(self.reg)
        for n,side in enumerate(media.SIDES):
            raw=self.photos.read('SCGR100',cert['photos'],side)
            self.assertEqual(raw[25],5+n)
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT price,rev FROM scma_stock_draft'),dict(price=None,rev=1))
            self.assertFalse(tx.one('SELECT 1 FROM scma_partner_product'))
            self.assertEqual(tx.one('SELECT status FROM scma_sale')['status'],'expired')
        original=self.reg.cards['SCGR100']
        self.reg._commit(self.reg.cards|{'SCGR100':dict(original,grade='9')},{})
        self.assertFalse(self.photos.public('SCGR100'))

    def test_manual_assignment_with_multiple_registry_candidates_requires_exact_match(self):
        self.add(description='Không ghi mã chứng nhận.')
        self.import_all()
        row=self.preview()['rows'][0]
        self.assertEqual((row['state'],row['code'],row['card']),('manual','',None))
        for wrong in ['SCGR101','SCGR102','SCGR104','SCGR105','SGCR100','SCGR999']:
            with self.assertRaises(Stop):self.publish(self.payload(wrong))
        self.publish(self.payload('#scgr103'))
        self.assertEqual(self.preview()['rows'][0]['state'],'existing')
        self.assertTrue(self.photos.public('SCGR103'))
        self.assertFalse(self.photos.public('SCGR100'))

    def test_bad_grade_player_code_or_missing_pair_never_published(self):
        self.add(description='SCGR101')
        self.add('Levi Colwill – 2022/23 Topps Chrome UCL #145 | SCM 10','SCGR101',count=1)
        self.import_all()
        self.assertEqual([r['state'] for r in self.preview()['rows']],['conflict','missing'])
        with self.assertRaises(Stop):self.publish(self.payload('SCGR100'))
        self.assertFalse(list(self.photos.root.iterdir()))

    def test_scope_immutability_and_atomic_rejection(self):
        self.add()
        self.add('Levi Colwill – 2022/23 Topps Chrome UCL #145 | SCM 10','SCGR101')
        self.import_all()
        for actor,warehouse in ((PARTNER,PARTNER),('999',PARTNER),(OWNER,'666'),(OWNER,'777')):
            with self.assertRaises(Stop):self.preview(actor,warehouse)
        for codes in [('SCGR103',),('SCGR100','SCGR100'),('SCGR100','SCGR103')]:
            with self.assertRaises(Stop):self.publish(self.payload(*codes))
        data=self.payload('SCGR100','SCGR101')
        with self.assertRaises(Stop):sync.sync(self.engine,PARTNER,data)
        for override in [dict(confirm=False),dict(token='b'*64),dict(id='666'),dict(items=[]),dict(front=FRONT)]:
            with self.assertRaises(Stop):self.publish(dict(data,**override))
        with self.db.tx() as tx:tx.do('UPDATE scma_stock_draft SET rev=rev+1')
        with self.assertRaisesRegex(Stop,'changed'):self.publish(data)
        data=self.payload('SCGR100','SCGR101')
        self.reg._commit(self.reg.cards.copy(),{})
        with self.assertRaisesRegex(Stop,'changed'):self.publish(data)
        self.assertFalse(list(self.photos.root.iterdir()))
        self.assertEqual(self.publish(self.payload('SCGR100','SCGR101'))['count'],2)

    def test_pending_or_existing_photos_are_never_replaced(self):
        self.add()
        self.import_all()
        payload=self.payload('SCGR100')
        rev=self.photos.manage(OWNER,dict(op='photo_card',code='SCGR100'))['revision']
        self.photos.manage(OWNER,dict(op='photo_submit',code='SCGR100',revision=rev,
            front=base64.b64encode(FRONT).decode(),back=base64.b64encode(FRONT[:-2]+b'\x00\xff\xd9').decode()))
        self.assertEqual(self.preview()['rows'][0]['state'],'pending')
        with self.assertRaises(Stop):self.publish(payload)
        with self.assertRaises(Stop):self.publish(self.payload('SCGR100'))
        self.assertFalse(self.photos.public('SCGR100'))
        self.assertEqual(len(list(self.photos.root.iterdir())),2)
        rev=self.photos.manage(OWNER,dict(op='photo_review',code='SCGR100'))['revision']
        self.photos.manage(OWNER,dict(op='photo_approve',code='SCGR100',revision=rev))
        prior=self.photos.public('SCGR100')
        with self.assertRaises(Stop):self.publish(self.payload('SCGR100'))
        self.assertEqual(self.photos.public('SCGR100'),prior)

    def test_front_only_reserves_code_and_prevents_photo_reuse(self):
        self.add()
        self.import_all()
        with self.db.tx() as tx:
            key=json.loads(tx.one('SELECT photos FROM scma_stock_draft')['photos'])[0]
            row=dict(version='c'*32,front=key,front_only=True,time=1,by=OWNER,
                     identity=media._identity(self.reg.cards['SCGR103']))
            tx.do('INSERT INTO scmg_photo_pairs(code,revision,approved) VALUES(?,?,?)',
                  'SCGR103','d'*32,json.dumps(row))
        self.photos._path(row,'front').write_bytes((desk.folder(self.db)/(key+'.jpg')).read_bytes())
        self.assertEqual(self.preview()['rows'][0]['state'],'conflict')
        with self.assertRaises(Stop):self.publish(self.payload('SCGR100'))
        with self.db.tx() as tx:
            row['identity']=media._identity(self.reg.cards['SCGR100'])
            tx.do('UPDATE scmg_photo_pairs SET code=?,approved=? WHERE code=?',
                  'SCGR100',json.dumps(row),'SCGR103')
        self.assertEqual(self.preview()['rows'][0]['state'],'existing')
        with self.assertRaises(Stop):self.publish(self.payload('SCGR100'))
        self.assertEqual(self.photos.public_info('SCGR100'),(row['version'],True))

    def test_corruption_rolls_back_files_and_register(self):
        self.add()
        self.import_all()
        data=self.payload('SCGR100')
        with self.db.tx() as tx:
            keys=json.loads(tx.one('SELECT photos FROM scma_stock_draft')['photos'])
        (desk.folder(self.db)/(keys[1]+'.jpg')).write_bytes(FRONT)
        with self.assertRaisesRegex(Stop,'photo'):self.publish(data)
        self.assertFalse(self.photos.public('SCGR100'))
        self.assertFalse(list(self.photos.root.iterdir()))

    def test_original_auction_photo_larger_than_camera_limit(self):
        self.add(extra=media.LIMIT)
        self.import_all()
        self.publish(self.payload('SCGR100'))
        raw=self.photos.read('SCGR100',self.photos.public('SCGR100'),'front')
        self.assertGreater(len(raw),media.LIMIT)
        with self.assertRaisesRegex(Stop,'photo_bytes'):media._side(base64.b64encode(raw).decode())
