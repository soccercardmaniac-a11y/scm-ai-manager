"""Offline tests for the December 30 SCM box run, with a disposable local ledger."""
import base64
import json
import unittest
from unittest.mock import patch

import scm_box_repeat as repeat
import scm_categories
import scm_dec25
import scm_desk as desk
from scm_identity import Stop
import test_scm_desk as fixture


NAMES = (scm_dec25.NEW, *scm_dec25.BOX[3:])
FIRST = 1798606800  # 2026-12-30 12:00 Asia/Ho_Chi_Minh
OWNER = fixture.OWNER


class BoxRepeat(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.Desk()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.t = FIRST - 21 * 3600
        self.db = case.db
        self.db.live = self.db.bid_mode = True
        self.engine = case.engine
        self.engine.provider = object()
        self.assertEqual(repeat.FIRST, FIRST)
        self.assertEqual(len(set(repeat.SOURCES)), 6)
        with self.db.tx() as tx:
            for i, (lot, title) in enumerate(zip(repeat.SOURCES, NAMES)):
                raw = bytearray(base64.b64decode(fixture.PHOTO))
                raw[25] = i+2
                key = desk.store_photo(self.db, desk.safe_jpeg(base64.b64encode(raw).decode()))
                stop = scm_dec25.FIRST + (i+3 if i else 0)*60
                tx.do("""INSERT INTO scma_item(id,title,description,photos,start,stop,opening,step,phase,rev,updated)
                       VALUES(?,?,?,?,?,?,0,1000,'listed',2,?)""",
                      lot, title, 'Mô tả '+title, json.dumps([key]), stop-3600, stop, stop-3600)
                tx.do("""INSERT INTO scma_sale(lot,start,stop,opening,status,leader,price,bids,deadline)
                       VALUES(?,?,?,1000,?,'333',9000,2,?)""",
                      lot, stop-3600, stop, 'expired' if i % 2 else 'paid', stop+43200)
                scm_categories.store(tx, lot, 'box')
                desk.set_specs(tx, lot, dict(boxes=1, packs=6, cards=4, notes='Thông tin '+str(i)))
        self.original = self.rows()

    def rows(self):
        with self.db.tx() as tx:
            return tx.rows("""SELECT i.*,s.status,s.leader,s.price,s.bids,s.deadline,s.opening AS first_bid,
                            s.start AS live_start,s.stop AS live_stop,c.category,p.specs
                            FROM scma_item i LEFT JOIN scma_sale s ON s.lot=i.id
                            LEFT JOIN scma_category c ON c.lot=i.id LEFT JOIN scma_specs p ON p.lot=i.id
                            ORDER BY i.stop,i.id""")

    def preview(self):
        return repeat.preview(self.engine, OWNER)

    def submit(self, data):
        return desk.mutate(self.engine, OWNER, data)

    def test_exact_set_new_sales_old_records_intact_and_replay(self):
        plan = self.preview()
        self.assertEqual([(row['title'],row['stop']) for row in plan['rows']],
                         [(title,FIRST+i*60) for i,title in enumerate(NAMES)])
        self.assertNotIn('Whistle', str(plan))
        self.assertEqual(self.rows(), self.original)
        data = fixture.cmd('publishBoxSet', token=plan['token'])
        self.case.t += 8
        result = self.submit(data)
        self.assertEqual(self.submit(data), result)
        self.assertTrue(result['saved'])
        with self.assertRaises(Stop):
            self.submit(fixture.cmd('publishBoxSet',token=plan['token']))
        with self.assertRaises(Stop):
            self.submit(dict(data, token='0'*64))
        old, fresh = self.rows()[:6], self.rows()[6:]
        self.assertEqual(old, self.original)
        self.assertEqual(len(fresh), 6)
        self.assertEqual(len({row['id'] for row in fresh} - set(repeat.SOURCES)), 6)
        for i, row in enumerate(fresh):
            self.assertEqual(row['title'], NAMES[i])
            self.assertEqual((row['phase'],row['category'],row['status']), ('listed','box','open'))
            self.assertEqual((row['opening'],row['first_bid'],row['bids'],row['leader']), (0,1000,0,None))
            self.assertEqual(row['start'], self.case.t)
            self.assertEqual(row['live_start'], row['start'])
            self.assertEqual(row['stop'], FIRST+60*i)
            self.assertEqual(row['live_stop'],row['stop'])
            self.assertEqual(row['photos'],old[i]['photos'])
            self.assertEqual(json.loads(row['specs']),json.loads(old[i]['specs']))
            self.assertTrue(row['description'])
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT 1 FROM scma_partner_lot'))
            self.assertFalse(tx.one('SELECT 1 FROM scma_relist'))

    def test_confirmation_token_and_source_changes(self):
        request = fixture.cmd('publishBoxSet',token=self.preview()['token'])
        for data in (dict(request,confirm='previewBoxSet'),dict(request,token='0'*64)):
            with self.assertRaises(Stop):
                self.submit(data)
        self.assertEqual(self.rows(), self.original)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_item SET description='Đổi mô tả',rev=rev+1 WHERE id=?",repeat.SOURCES[2])
        with self.assertRaises(Stop):
            self.submit(request)
        self.assertEqual(len(self.rows()),6)

    def test_time_window(self):
        data = fixture.cmd('publishBoxSet',token=self.preview()['token'])
        for now in (FIRST-2*86400,FIRST,FIRST+1):
            self.case.t = now
            with self.assertRaises(Stop):
                self.preview()
            with self.assertRaises(Stop):
                self.submit(data)
        self.assertEqual(self.rows(),self.original)

    def test_damaged_photo_blocks_all_six(self):
        data = fixture.cmd('publishBoxSet',token=self.preview()['token'])
        key = json.loads(self.original[-1]['photos'])[0]
        (desk.folder(self.db)/(key+'.jpg')).write_bytes(b'wrong image')
        with self.assertRaises(Stop):
            self.submit(data)
        self.assertEqual(self.rows(), self.original)

    def test_partner_source_blocked(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,name,active) VALUES('888','Partner',1)")
            tx.do("INSERT INTO scma_partner_lot(lot,cid) VALUES(?,'888')",repeat.SOURCES[4])
        with self.assertRaises(Stop):
            self.preview()

    def test_wrong_title_or_existing_open_box_aborts(self):
        with self.db.tx() as tx:
            tx.do("UPDATE scma_item SET title=? WHERE id=?",scm_dec25.BOX[0],repeat.SOURCES[0])
        with self.assertRaises(Stop):
            self.preview()
        with self.db.tx() as tx:
            tx.do("UPDATE scma_item SET title=? WHERE id=?",NAMES[0],repeat.SOURCES[0])
        data = fixture.cmd('publishBoxSet',token=self.preview()['token'])
        draft = self.case.write('save',title=NAMES[3],category='box',description='Phiên đã mở',
                                opening=0,stop=FIRST+3600,photos=[fixture.PHOTO])
        self.case.write('publishNow',id=draft,rev=1)
        with self.assertRaises(Stop):
            self.submit(data)
        self.assertEqual(len(self.rows()),7)

    def test_nonowner_cannot_publish(self):
        data = fixture.cmd('publishBoxSet',token=self.preview()['token'])
        with self.assertRaisesRegex(Stop,'forbidden'):
            desk.handle(fixture.KEY,self.engine,self.engine.info,dict(data,proof=fixture.proof('222')))
        self.assertEqual(self.rows(),self.original)

    def test_mid_publish_failure_rolls_back_and_key_can_be_retried(self):
        data = fixture.cmd('publishBoxSet',token=self.preview()['token'])
        real = desk.scm_auctions.publish
        calls = []
        def fail_on_fourth(tx, item, t):
            calls.append(item['id'])
            if len(calls)==4:
                raise Stop('fixture_failure')
            return real(tx,item,t)
        with patch.object(desk.scm_auctions,'publish',side_effect=fail_on_fourth):
            with self.assertRaisesRegex(Stop,'fixture_failure'):
                self.submit(data)
        self.assertEqual(len(calls),4)
        self.assertEqual(self.rows(),self.original)
        with self.db.tx() as tx:
            self.assertFalse(tx.one("SELECT 1 FROM scma_staff_log WHERE action='publishBoxSet'"))
        self.assertTrue(self.submit(data)['saved'])
        self.assertEqual(len(self.rows()),12)
