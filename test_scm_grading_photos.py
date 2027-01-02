"""Mock slab fixtures in an isolated temporary auction ledger. No Sapo or Google requests."""
import base64
import concurrent.futures
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import scm_grading
import scm_grading_photos as media
from scm_identity import Stop
import test_scm_desk as desk
from test_scm_grading import bootstrap


OWNER = desk.OWNER
STAFF = '213'
CODE = 'SCGR17'
FRONT = base64.b64decode(desk.PHOTO)
# Synthetic second fixture with another quantization step.
BACK = FRONT.replace(b'\xff\xdb\x00C\x00\x03', b'\xff\xdb\x00C\x00\x05',1)
COMMENT = b'not-for-public-metadata'
META = b'\xff\xe1'+(len(COMMENT)+2).to_bytes(2,'big')+COMMENT


def encoded(raw):
    return base64.b64encode(raw).decode('ascii')


class GradingPhotos(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,bootstrap()))
        desk.Desk.setUp(self)
        self.reg = scm_grading.Registry(self.db,desk.KEY,{})
        self.reg.load()
        self.p = media.Photos(self.reg)
        self.assertTrue(self.p.ready)

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def action(self,op,actor=OWNER,**data):
        return self.p.manage(actor,dict(op='photo_'+op,**data))

    def deny(self,reason,op,actor=OWNER,**data):
        with self.assertRaises(Stop) as exc:
            self.action(op,actor,**data)
        self.assertEqual(exc.exception.reason,reason)

    def grant(self):
        self.action('request',STAFF)
        self.action('grant',cid=STAFF)

    def upload(self,actor=OWNER,**overrides):
        params=dict(code=CODE,revision=self.action('card',actor,code=CODE)['revision'],
                    front=encoded(FRONT[:2]+META+FRONT[2:]),back=encoded(BACK))
        params.update(overrides)
        return self.action('submit',actor,**params)

    def process(self,op):
        return self.action(op,code=CODE,revision=self.action('review',code=CODE)['revision'])

    def put_import(self, **attributes):
        row=dict(version='a'*32,by=OWNER,time=1234,identity=media._identity(self.reg.cards[CODE]),
                 front=media._digest(FRONT),**attributes)
        with self.db.tx() as tx:
            tx.do('INSERT OR REPLACE INTO scmg_photo_pairs(code,revision,approved) VALUES(?,?,?)',
                  CODE,'b'*32,json.dumps(row))
        self.p._path(row,'front').write_bytes(FRONT)
        return row

    def test_explicit_front_only_can_be_viewed_reviewed_and_replaced(self):
        row=self.put_import(front_only=True)
        self.p=media.Photos(self.reg)
        version=row['version']
        self.assertEqual(self.p.public_info(CODE),(version,True))
        self.reg.photos=self.p
        self.assertEqual(self.reg.lookup({'code':CODE}),dict(status='found',
                         card=self.reg.cards[CODE],photos=version,frontOnly=True))
        self.assertEqual(self.p.public_versions([CODE]),{CODE:version})
        self.assertEqual(self.p.read(CODE,version,'front'),FRONT)
        with self.assertRaises(Stop) as exc:
            self.p.read(CODE,version,'back')
        self.assertEqual(exc.exception.status,404)
        review=self.action('review',code=CODE)
        self.assertEqual(review['front'],encoded(FRONT))
        self.assertNotIn('back',review)
        self.assertTrue(review['published'])
        self.upload()
        self.assertIn('back',self.action('review',code=CODE))
        self.assertEqual(self.p.public_info(CODE),(version,True))
        self.reg.photos=self.p
        self.assertEqual(self.reg.lookup({'code':CODE}),dict(status='found',
                         card=self.reg.cards[CODE],photos=version,frontOnly=True))
        self.process('approve')
        self.assertFalse(self.p._path(row,'front').exists())
        new=self.p.public(CODE)
        self.assertNotEqual(new,version)
        self.assertEqual(self.p.public_info(CODE),(new,False))
        self.assertEqual(self.p.read(CODE,new,'back'),BACK)

    def test_incomplete_pairs_do_not_become_single_fronts(self):
        self.grant()
        self.assertRaises(Stop,self.upload,STAFF,front_only=True,back=None)
        for attrs in ({}, {'front_only':1}, {'front_only':True,'back':media._digest(BACK)},
                      {'back':media._digest(BACK)}):
            with self.subTest(attrs=attrs):
                self.put_import(**attrs)
                self.assertEqual(self.p.public_info(CODE),('',False))
                self.assertEqual(self.p.public_versions([CODE]),{})
        row=self.put_import(front_only=True)
        self.p._path(row,'front').unlink()
        self.assertFalse(self.p.public(CODE))

    def test_staff_request_has_no_privileges_until_granted(self):
        self.assertFalse(self.p.role(STAFF))
        self.deny('photo_request','grant',cid=STAFF)
        self.deny('invalid','grant',cid='012')
        self.deny('invalid','grant',cid=OWNER)
        self.assertEqual(self.action('request',STAFF,cid='888'),dict(cid=STAFF,ok=True))
        self.assertEqual(self.action('status')['applicants'],[STAFF])
        self.deny('forbidden','card',STAFF,code=CODE)
        self.deny('forbidden','grant',STAFF,cid=STAFF)
        self.action('decline',cid=STAFF)
        self.deny('photo_request','grant',cid=STAFF)
        self.grant()
        self.action('request',STAFF)
        self.assertTrue(self.p.role(STAFF))
        self.assertEqual(self.action('status')['staff'],[STAFF])
        self.assertEqual(self.action('status')['applicants'],[])
        info=self.action('card',STAFF,code='17')
        self.assertEqual(info['card']['code'],CODE)
        for op in media.ADMIN:
            self.deny('forbidden',op[6:],STAFF,code=CODE,cid=STAFF,manager=True)
        self.action('revoke',cid=STAFF)
        self.assertFalse(self.p.role(STAFF))
        self.deny('forbidden','submit',STAFF,code=CODE,revision=info['revision'])
        self.deny('photo_request','grant',cid=STAFF)
        self.deny('not_found','card',code='SCGR155')
        self.deny('invalid','card',code='../x')

    def test_moderation_metadata_restart_and_public_scope(self):
        self.grant()
        self.upload(STAFF)
        self.assertFalse(self.p.public(CODE))
        self.assertEqual(len(list(self.p.root.iterdir())),2)
        guessed=next(self.p.root.iterdir()).name.split('-')[0]
        self.assertRaises(Stop,self.p.read,CODE,guessed,'front')
        result=self.action('review',code=CODE)
        self.assertNotIn(COMMENT,base64.b64decode(result['front']))
        self.assertEqual(result['front'],encoded(FRONT))
        self.assertEqual(result['back'],encoded(BACK))
        self.assertTrue(result['pending'])
        self.assertEqual(self.action('status')['queue'][0]['by'],STAFF)
        self.deny('pending','submit',STAFF,code=CODE,revision=result['revision'])
        self.action('approve',code=CODE,revision=result['revision'])
        self.deny('conflict','remove',code=CODE,revision=result['revision'])
        self.assertFalse(self.action('status')['queue'])
        self.assertEqual(self.action('status')['count'],1)
        self.p = media.Photos(self.reg)
        self.assertTrue(self.p.role(STAFF))
        token=self.p.public(CODE)
        self.assertRegex(token,'^[a-f0-9]{32}$')
        self.assertEqual(self.p.read(CODE,token,'front'),FRONT)
        self.assertEqual(self.p.read(CODE,token,'back'),BACK)
        for args in [(CODE,'../../test','front'),(CODE,token,'../back'),('SCGR18',token,'back')]:
            self.assertRaises(Stop,self.p.read,*args)

    def test_immutable_version_rejection_replacement_and_remove(self):
        self.upload()
        self.process('approve')
        first=self.p.public(CODE)
        self.upload(front=encoded(BACK),back=encoded(FRONT))
        self.assertEqual(self.p.public(CODE),first)
        self.assertEqual(len(list(self.p.root.iterdir())),4)
        self.process('reject')
        self.assertEqual(len(list(self.p.root.iterdir())),2)
        self.assertEqual(self.p.public(CODE),first)
        self.upload(front=encoded(BACK),back=encoded(FRONT))
        self.process('approve')
        second=self.p.public(CODE)
        self.assertNotEqual(first,second)
        self.assertEqual(len(list(self.p.root.iterdir())),2)
        self.assertRaises(Stop,self.p.read,CODE,first,'front')
        self.assertEqual(self.p.read(CODE,second,'front'),BACK)
        self.process('remove')
        self.assertEqual(self.p.public(CODE),'')
        self.assertFalse(list(self.p.root.iterdir()))

    def test_do_not_publish_old_slab_after_grade_changes(self):
        self.upload()
        self.process('approve')
        old=self.p.public(CODE)
        self.upload()
        rev=self.action('review',code=CODE)['revision']
        self.reg.cards[CODE]=dict(self.reg.cards[CODE],grade='9')
        self.assertFalse(self.p.public(CODE))
        self.assertRaises(Stop,self.p.read,CODE,old,'front')
        self.assertTrue(self.action('review',code=CODE)['stale'])
        self.assertEqual(self.action('status')['obsolete'][0]['code'],CODE)
        self.deny('conflict','approve',code=CODE,revision=rev)
        self.assertRaises(Stop,self.process,'approve')
        del self.reg.cards[CODE]
        self.process('reject')
        self.process('remove')
        self.assertFalse(list(self.p.root.iterdir()))

    def test_protect_disk_and_reject_malformed_images(self):
        rev=self.action('card',code=CODE)['revision']
        for value in ['!','',encoded(FRONT),encoded(b'X'*180001)]:
            self.assertRaises(Stop,self.upload,back=value)
        with patch.object(media.shutil,'disk_usage',return_value=SimpleNamespace(free=6400)):
            self.assertRaises(Stop,self.upload)
        with patch.object(media.os,'fsync',side_effect=OSError()):
            self.assertRaises(Stop,self.upload)
        self.assertFalse(list(self.p.root.iterdir()))
        self.assertEqual(rev,self.action('card',code=CODE)['revision'])
        self.upload()
        next(self.p.root.iterdir()).write_bytes(b'bad file')
        self.deny('disk','approve',code=CODE,revision=self.action('status')['queue'][0]['revision'])
        self.assertFalse(self.p.public(CODE))

    def test_concurrent_submission_and_startup_cleanup(self):
        revision=self.action('card',code=CODE)['revision']
        def submit(_):
            try:
                return self.upload(revision=revision)['ok']
            except Stop as exc:
                return exc.reason
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(submit,range(2)),[True,'conflict'])
        orphan=self.p.root/('a'*32+'-front.jpg')
        keep=self.p.root/'notes'
        orphan.write_bytes(FRONT)
        keep.write_bytes(b'other')
        after=media.Photos(self.reg)
        self.assertTrue(after.ready)
        self.assertTrue(keep.exists())
        self.assertFalse(orphan.exists())
        self.assertEqual(len(list(after.root.glob('*.jpg'))),2)
        self.assertEqual(len(self.action('status')['queue']),1)

    def test_storage_failure_leaves_grade_lookup_available(self):
        other=Path(self.db.path).parent/'unrelated'
        other.mkdir()
        self.p.root.rmdir()
        self.p.root.symlink_to(other,target_is_directory=True)
        down=media.Photos(self.reg)
        self.assertFalse(down.ready)
        self.assertFalse(down.role(STAFF))
        self.assertEqual(down.public(CODE),'')
        self.assertFalse(list(other.iterdir()))
        self.assertEqual(self.reg.lookup(dict(code=CODE))['status'],'found')
