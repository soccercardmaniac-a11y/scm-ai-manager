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

    def test_stale_release_or_wrong_item(self):
        for change in (dict(title='Other'),dict(opening=1),dict(lot='OTHER'),dict(before='Other'),
                       dict(end=T+200),dict(expires=self.t),dict(after='')):
            self.assertNotEqual(correction.apply(self.db,dict(self.job,**change)),'published')
        self.assertEqual(self.db.snapshot()['lots'][0]['description'],self.job['before'])
        self.t=T+600
        self.assertEqual(correction.apply(self.db,dict(self.job,expires=self.t+40)),'expired')
