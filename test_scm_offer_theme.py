"""Offline checks of the SCM Offer UI's narrow Sapo publication."""
import json
from types import SimpleNamespace
import time
from unittest import TestCase
from unittest.mock import patch

import scm_offer_theme as t
import scm_store_actions as account
from stock_display import TOPLOADER_STYLE, add_stock
from test_scm_account_action import BASE


class OfferTheme(TestCase):
    def setUp(self):
        base = '<main><h1 class="title-product">Box</h1><form action="/cart/add"></form></main>'
        self.enterContext(patch.object(t,'SOURCE',t.digest(base)))
        self.enterContext(patch.dict(account.BASELINES,{t.ACCOUNT:t.digest(BASE)}))
        self.initial = {
            t.ACCOUNT:account.sale_updated(t.ACCOUNT, BASE),
            t.PRODUCT:add_stock(t.PRODUCT,base,Exception)+TOPLOADER_STYLE,
        }
        self.files = self.initial.copy()
        self.report = {}
        self.writes = []
        self.deadline = int(time.time())+1200
        self.theme = t.THEME
        self.visible = self.enterContext(patch.object(t,'visible',return_value=True))

    def api(self,client,method,path):
        self.assertEqual((client,method,path),(self,'GET','themes.json'))
        return {'themes':[{'id':self.theme,'role':'main'}]}

    def read(self,client,theme,key):
        self.assertEqual((client,theme),(self,t.THEME))
        return self.files[key]

    def put(self,url,json):
        self.assertEqual(url,t.BASE+f'themes/{t.THEME}/assets.json')
        key = json['asset']['key']
        self.assertIn(key,(*t.KEYS,t.SPECIAL))
        self.files[key] = json['asset']['value']
        self.writes.append(key)
        return SimpleNamespace(status_code=200)

    def release(self):
        t.publish(self,self.api,self.read,self.report,self.deadline)

    def test_preserves_retail_cart_and_account_updater(self):
        self.release()
        product = self.files[t.PRODUCT]
        profile = self.files[t.ACCOUNT]
        self.assertEqual(self.writes,list(t.KEYS))
        self.assertEqual(profile,self.initial[t.ACCOUNT]+t.ACCOUNT_BLOCK)
        self.assertEqual(profile,account.sale_updated(t.ACCOUNT,profile.replace('\n','\r\n')))
        self.assertRaises(t.Stop,account.sale_updated,t.ACCOUNT,profile.replace(t.MODULE,'other'))
        self.assertEqual(product.replace(t.PRODUCT_BLOCK,''),self.initial[t.PRODUCT])
        self.assertTrue(t.known(t.PRODUCT,product,t.SOURCE))
        self.assertFalse(t.known(t.PRODUCT,product.replace('/cart/add','/cart/remove'),t.SOURCE))
        self.assertFalse(t.known(t.PRODUCT,product.replace(t.MODULE,'other'),t.SOURCE))
        self.assertEqual(t.patch(t.PRODUCT,product.replace('\n','\r\n')),product.replace('\n','\r\n'))
        self.assertIn('data-variant="{{ sc_offer_v.id }}"',product)
        self.assertEqual(self.report['special'],'unavailable')
        for exclusion in ('scm-single-', 'scm-supplies-', 'scm-sp-', 'scm-si-',
                          "collections['pre-order']", '100249666'):
            self.assertNotIn(exclusion,t.PRODUCT_BLOCK)
        for gate in ('sc_offer_v.available','sc_offer_v.inventory_quantity > 0','sc_offer_v.price > 1',
                     'sc_offer_v.requires_shipping == false','sc_offer_v.gift_card','scm-auction-','scm-topup'):
            self.assertIn(gate,t.PRODUCT_BLOCK)
        self.assertIn('scm-win-',product)
        self.assertNotIn('customer.email',product)
        self.assertNotIn('customer.phone',product)
        self.assertNotIn('customer.email',t.ACCOUNT_BLOCK)
        self.release()
        self.assertEqual(self.writes,list(t.KEYS))
        self.assertEqual(self.report['changed'],0)

    def test_alternate_retail_layout_uses_same_variant_rules_and_keeps_form(self):
        detail=json.loads((t.ROOT/'scm_v2.json').read_text(encoding='utf8'))['detail.bwt']
        self.assertEqual(t.digest(detail),t.SPECIAL_SOURCE)
        before=add_stock(t.SPECIAL,detail,Exception)
        self.files[t.SPECIAL]=before
        self.release()
        self.assertEqual(self.writes,[*t.KEYS,t.SPECIAL])
        self.assertEqual(self.report['special'],'verified')
        self.assertEqual(self.report['changed'],3)
        after=self.files[t.SPECIAL]
        self.assertTrue(t.known(t.SPECIAL,after,t.SPECIAL_SOURCE))
        self.assertFalse(t.known(t.SPECIAL,after,t.SOURCE))
        self.assertEqual(after.replace(t.PRODUCT_BLOCK,''),before)
        self.assertEqual(after.count('class="s-order"'),1)
        self.assertEqual(after.count(t.MARK),1)
        self.release()
        self.assertEqual(self.report['changed'],0)
        self.assertEqual(self.writes,[*t.KEYS,t.SPECIAL])

    def test_unverified_alternate_is_never_overwritten(self):
        self.files[t.SPECIAL]='customized layout'
        self.release()
        self.assertEqual(self.report['state'],'live_verified')
        self.assertEqual(self.report['special'],'product_conflict')
        self.assertEqual(self.writes,list(t.KEYS))
        self.assertEqual(self.files[t.SPECIAL],'customized layout')

    def test_alternate_write_failure_reverts_only_alternate(self):
        detail=json.loads((t.ROOT/'scm_v2.json').read_text(encoding='utf8'))['detail.bwt']
        original=add_stock(t.SPECIAL,detail,Exception)
        self.files[t.SPECIAL]=original
        put=self.put
        def interrupt(url,json):
            response=put(url,json)
            if len(self.writes)==3:
                raise TimeoutError()
            return response
        self.put=interrupt
        self.release()
        self.assertEqual(self.report['state'],'live_verified')
        self.assertEqual(self.report['special'],'TimeoutError')
        self.assertEqual(self.report['changed'],2)
        self.assertEqual(self.files[t.SPECIAL],original)
        self.assertEqual(self.writes,[*t.KEYS,t.SPECIAL,t.SPECIAL])

    def test_both_templates_preflighted_before_any_write(self):
        for key in t.KEYS:
            with self.subTest(key=key):
                self.files = self.initial.copy()
                self.files[key] += 'edited'
                self.assertRaises(t.Stop,self.release)
                self.assertEqual(self.writes,[])
        self.assertRaises(t.Stop,t.patch,'templates/cart.bwt',self.initial[t.ACCOUNT])

    def test_expiry_and_theme_guards(self):
        self.theme = 42
        self.assertRaisesRegex(t.Stop,'theme',self.release)
        self.theme = t.THEME
        for ttl in (None,0,'300',time.time()+15,int(time.time())+5000):
            self.deadline = ttl
            self.release()
            self.assertEqual(self.report['state'],'inactive')
        self.assertEqual(self.writes,[])

    def test_does_not_overwrite_concurrent_editor_on_failed_verification(self):
        def intervene(report):
            self.files[t.PRODUCT]='user edit'
            return False
        self.visible.side_effect = intervene
        self.assertRaisesRegex(t.Stop,'product_public',self.release)
        self.assertEqual(self.writes,[t.ACCOUNT,t.PRODUCT,t.ACCOUNT])
        self.assertEqual(self.files[t.PRODUCT],'user edit')
        self.assertEqual(self.files[t.ACCOUNT],self.initial[t.ACCOUNT])
        self.assertTrue(self.report['review'])

    def test_public_failure_restores_both(self):
        self.visible.return_value = False
        self.assertRaisesRegex(t.Stop,'product_public',self.release)
        self.assertEqual(self.writes,[t.ACCOUNT,t.PRODUCT,t.PRODUCT,t.ACCOUNT])
        self.assertEqual(self.files,self.initial)
        self.assertTrue(self.report['restored'])

    def test_ambiguous_write_restored_if_current(self):
        put = self.put
        def interrupted(url,json):
            res = put(url,json)
            if len(self.writes)==2:
                raise TimeoutError()
            return res
        self.put = interrupted
        self.assertRaises(TimeoutError,self.release)
        self.assertEqual(self.files,self.initial)
        self.assertTrue(self.report['restored'])


class OfferPublic(TestCase):
    def test_guest_probe_requires_public_price_and_no_account(self):
        markup = ('<div class="scm-stock-detail"></div>'
                  '<div id="scm-offers" data-product="100656459" data-member="0" data-customer="">'
                  '<template><span data-variant="1234" data-price="35000"></span></template></div>'+t.TAG)
        with patch.object(t.httpx,'Client') as client, patch.object(t.time,'sleep'):
            get = client.return_value.__enter__.return_value.get
            get.return_value = SimpleNamespace(status_code=200,text=markup)
            self.assertTrue(t.visible({}))
            self.assertNotIn('auth',client.call_args.kwargs)
            self.assertTrue(get.call_args.args[0].startswith('https://scmhobbystore.com/'))
            for broken in ('',markup+markup,markup.replace('data-customer=""','data-customer="104"'),
                           markup.replace('35000',''),markup.replace(t.MODULE,'other')):
                get.return_value = SimpleNamespace(status_code=200,text=broken)
                self.assertFalse(t.visible({}))
