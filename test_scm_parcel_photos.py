"""Local fixtures only, no SPX connection or live parcel."""
import base64
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_desk
from scm_identity import HOST,Stop
import scm_parcel_photos as photos
import test_scm_shipping as fixtures
from test_scm_grading_photos import FRONT,BACK,META,encoded

class ParcelPhotos(unittest.TestCase):
    setUp=fixtures.Parcels.setUp
    add=fixtures.Parcels.add
    act=fixtures.Parcels.act
    send=fixtures.Parcels.send

    def draft(self):
        return self.act('preview',ids=['o601'])

    def save(self,key,rev='',picture=None,who=fixtures.STAFF):
        return self.act('saveParcelPhoto',who,binding=key,confirm='saveParcelPhoto',
                        revision=rev,photo=picture or encoded(FRONT))

    def test_protected_pairing_immutable_sent_and_expiry(self):
        plan=self.draft()
        key=plan['binding']
        self.assertEqual(self.act('parcelPhoto',binding=key),dict(revision='',photo=''))
        marked=encoded(FRONT[:2]+META+FRONT[2:])
        result=self.save(key,picture=marked)
        rev=result['revision']
        self.assertEqual(rev,self.draft()['parcelPhoto'])
        self.assertEqual(self.act('parcelPhoto',binding=key)['photo'],encoded(FRONT))
        with self.assertRaisesRegex(Stop,'photo_conflict'):self.save(key)
        with self.assertRaisesRegex(Stop,'expired'):self.save(key,rev,who=fixtures.OWNER)
        with self.assertRaisesRegex(Stop,'forbidden'):self.act('parcelPhoto',fixtures.USER,binding=key)
        new=self.save(key,rev,encoded(BACK))
        self.assertNotEqual(new['revision'],rev)
        self.assertFalse((photos._folder(self.db)/(rev+'.jpg')).exists())
        self.assertNotIn(key,str(self.act()))
        self.send(plan)
        with self.assertRaisesRegex(Stop,'expired'):self.save(key,new['revision'])
        rows=self.act()['rows']
        sent=[r for r in rows if r['state']=='sent' and r['tracking']=='SPX010001']
        self.assertGreaterEqual(len(sent),1)
        for row in sent:self.assertEqual(row['parcelBinding'],key)
        self.assertNotIn(encoded(BACK),str(rows))
        self.assertEqual(self.act('parcelPhoto',fixtures.OWNER,binding=key)['photo'],encoded(BACK))
        self.f.t+=photos.TTL
        with self.assertRaisesRegex(Stop,'expired'):self.act('parcelPhoto',binding=key)
        photos.expire(self.db,force=True)
        self.assertFalse(list(photos._folder(self.db).glob('*.jpg')))

    def test_release_and_missing_storage(self):
        key=self.draft()['binding']
        with self.assertRaisesRegex(Stop,'invalid'):self.save('../!')
        with self.assertRaisesRegex(Stop,'photo_bytes'):self.save(key,picture='a'*240000)
        with self.assertRaisesRegex(Stop,'photo'):self.save(key,picture='garbage')
        with patch.object(photos.shutil,'disk_usage',return_value=SimpleNamespace(free=1)):
            with self.assertRaisesRegex(Stop,'disk'):self.save(key)
        self.save(key)
        self.act('release',ids=['o601'],binding=key,confirm='release')
        with self.assertRaisesRegex(Stop,'expired'):self.act('parcelPhoto',binding=key)
        photos.expire(self.db,force=True)
        self.assertFalse(list(photos._folder(self.db).glob('*.jpg')))
        new=self.draft()
        self.assertNotIn('parcelPhoto',new)
        self.f.t+=901
        with self.assertRaisesRegex(Stop,'expired'):self.save(new['binding'])

    def test_http_photos_private_only(self):
        key=self.draft()['binding']
        server=FastMCP('local',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_desk.install(server,fixtures.KEY,self.f.engine,{})
        with TestClient(server.streamable_http_app()) as c:
            url='/scm/auction/shipping'
            data=dict(op='saveParcelPhoto',confirm='saveParcelPhoto',binding=key,revision='',
                      photo=encoded(FRONT[:2]+META*300+FRONT[2:]),proof=fixtures.sign(fixtures.STAFF))
            self.assertEqual(c.post(url,json=data).status_code,403)
            c.headers.update({'origin':HOST})
            self.assertEqual(c.post(url,json=dict(data,op='send')).status_code,413)
            reply=c.post(url,json=data)
            self.assertTrue(reply.json()['saved'])
            self.assertIn('no-store',reply.headers['cache-control'])
            out=c.post(url,json=dict(op='parcelPhoto',binding=key,proof=fixtures.sign(fixtures.STAFF)))
            self.assertEqual(out.json()['photo'],encoded(FRONT))
            self.assertIn('no-store',out.headers['cache-control'])
            self.assertNotEqual(c.get(url).status_code,200)
