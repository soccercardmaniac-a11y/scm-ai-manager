"""Owner can resume signed partner publication at precisely the saved price."""
from unittest import TestCase
import test_scm_stock_drafts as f

class OwnerDrafts(TestCase):
    setUp=f.PartnerDrafts.setUp
    prices=f.PartnerDrafts.prices
    priced=f.PartnerDrafts.priced
    call=f.PartnerDrafts.call

    def test_cannot_act_as_owner_or_change_prices(self):
        arg=dict(self.priced(False),price=70000,allowOffers=False,partnerId=f.PARTNER)
        for actor,diff in [(f.PARTNER,{}),(f.OTHER,{}),(f.OWNER,dict(price=80000)),
                           (f.OWNER,dict(allowOffers=True)),(f.OWNER,dict(partnerId=f.OTHER)),
                           (f.OWNER,dict(version=0))]:
            with self.assertRaises(f.auth.Stop):self.call('showDraftFor',actor,**dict(arg,**diff))
        self.assertFalse(self.api.writes)

    def test_resumable_at_original_price_in_original_warehouse(self):
        arg=dict(self.priced(False),price=70000,allowOffers=False,partnerId=f.PARTNER)
        self.api.timeout='products.json'
        with self.assertRaisesRegex(f.auth.Stop,'service'):self.call('showDraftFor',f.OWNER,**arg)
        listing=lambda:self.call('catalogFor',f.OWNER,id=f.PARTNER)
        self.assertTrue(listing()['drafts'][0]['locked'])
        self.assertEqual(listing()['publishedDrafts'],[])
        result=self.call('showDraftFor',f.OWNER,**arg)
        self.assertTrue(result['published'])
        self.assertEqual(result,self.call('showDraftFor',f.OWNER,**arg))
        self.assertEqual(len(self.api.products),1)
        self.assertFalse(self.call('view')['products'][0]['allowOffers'])
        self.assertEqual(listing()['publishedDrafts'][0]['price'],70000)
        self.assertEqual(listing()['publishedDrafts'][0]['stockCode'],self.rows[0]['stockCode'])
        self.assertEqual(listing()['drafts'],self.rows[1:])
