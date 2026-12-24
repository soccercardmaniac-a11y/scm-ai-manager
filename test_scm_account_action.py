"""Account navigation migration against an isolated Sapo theme stub."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json

import scm_store_actions as shop

BASE='<section><ul><li>Đơn hàng</li>\n                    </ul></section>\n'
OLD=BASE.replace('</ul>',shop.LOGOUT+'</ul>')+shop.ACCOUNT_STYLE
CART='<div>Giỏ hàng</div>'


class AccountAction(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(shop.BASELINES,{shop.ACCOUNT:shop.digest(BASE),shop.CART:shop.digest(CART)}))
        self.files={shop.ACCOUNT:OLD,shop.CART:CART+shop.REMOVE}
        self.writes=[]

    def test_previous_winner_cart_replaced_only_if_intact(self):
        old='<section id="scm-wins">24 giờ</section>\n'
        pinned=(len(old),shop.hashlib.sha256(old.encode()).hexdigest())
        with patch.object(shop,'OLD_CART_BLOCKS',(pinned,)):
            previous=old+CART+shop.REMOVE
            new=shop.sale_updated(shop.CART,previous.replace('\n','\r\n'))
            self.assertEqual(new,shop.cart_block()+CART+shop.REMOVE)
            self.assertEqual(new.count('id="scm-wins"'),1)
            self.assertRaises(shop.Stop,shop.sale_updated,shop.CART,previous.replace('24 giờ','23 giờ'))
            self.assertRaises(shop.Stop,shop.sale_updated,shop.CART,previous.replace(CART,CART+'!'))

    def test_previous_account_checkout_and_logout_survive_phone_update(self):
        previous=BASE.replace('</ul>',shop.WINS+shop.LOGOUT+'</ul>')+shop.ACCOUNT_STYLE+shop.WINS_STYLE
        new=shop.sale_updated(shop.ACCOUNT,previous)
        self.assertEqual(new.replace(shop.PHONE,''),previous+shop.PARTNER_CONTROL)
        self.assertEqual(new.count('href="/dau-gia?xac-minh=1"'),1)
        self.assertEqual(shop.sale_updated(shop.ACCOUNT,new),new)

    def test_contact_link_upgrades_phone_only_label(self):
        previous=BASE.replace('</ul>',shop.OLD_PHONE+shop.WINS+shop.LOGOUT+'</ul>')+shop.ACCOUNT_STYLE+shop.WINS_STYLE
        new=shop.sale_updated(shop.ACCOUNT,previous)
        self.assertEqual(new,previous.replace(shop.OLD_PHONE,shop.PHONE)+shop.PARTNER_CONTROL)
        self.assertEqual(new.count('Email và số điện thoại đấu giá'),1)
        self.assertEqual(shop.sale_updated(shop.ACCOUNT,new),new)

    def test_add_personal_stack_to_existing_contact_row_once(self):
        old=BASE.replace('</ul>',shop.OLD_CONTACT+shop.WINS+shop.LOGOUT+'</ul>')+shop.ACCOUNT_STYLE+shop.WINS_STYLE
        updated=shop.sale_updated(shop.ACCOUNT,old)
        self.assertEqual(updated.replace(shop.STACK,''),old+shop.PARTNER_CONTROL)
        self.assertEqual(updated.count('dau-gia?kho=1'),1)
        self.assertEqual(shop.sale_updated(shop.ACCOUNT,updated),updated)

    def test_owner_navigation_preserves_live_menu_and_refuses_unknown_edits(self):
        current=BASE.replace('</ul>',shop.PHONE+shop.WINS+shop.LOGOUT+'</ul>')+shop.ACCOUNT_STYLE+shop.WINS_STYLE
        updated=shop.sale_updated(shop.ACCOUNT,current.replace('\n','\r\n'))
        self.assertEqual(updated,current+shop.PARTNER_CONTROL)
        self.assertEqual(updated.count('Quản lý đối tác'),1)
        self.assertNotIn('SCM_AUCTION_OWNER_REF',updated)
        self.assertEqual(shop.original(shop.ACCOUNT,updated),BASE)
        self.assertEqual(shop.sale_updated(shop.ACCOUNT,updated),updated)
        self.assertRaises(shop.Stop,shop.sale_updated,shop.ACCOUNT,updated.replace("op:'role'","op:'view'"))

    def test_ship_stack_link_replaces_only_the_pinned_previous_row(self):
        current=shop.sale_updated(shop.ACCOUNT,BASE)
        previous=current.replace(shop.STACK,shop.PREVIOUS_STACK)
        self.assertEqual(shop.sale_updated(shop.ACCOUNT,previous),current)
        self.assertEqual(shop.sale_updated(shop.ACCOUNT,current.replace(shop.STACK,shop.LEGACY_STACK)),current)
        self.assertEqual(current.count('Ship hàng Keep Stack'),1)
        self.assertEqual(current.count('dau-gia?kho=1'),1)
        self.assertRaises(shop.Stop,shop.sale_updated,shop.ACCOUNT,previous.replace('Đánh giá','Unknown'))

    def publish(self,deadline=1200,*,edit=False,save=True):
        def api(c,method,path):
            if edit:self.files[shop.ACCOUNT]+='<!-- concurrent change -->'
            return {'themes':[{'role':'main','id':shop.THEME}]}
        def put(url,json):
            row=json['asset']
            self.writes.append(row['key'])
            if save:self.files[row['key']]=row['value']
            return SimpleNamespace(status_code=200)
        info={}
        job=json.dumps({'account_until':deadline})
        with patch.object(shop.Path,'read_text',return_value=job),patch.object(shop.time,'time',return_value=1000):
            shop.run(SimpleNamespace(put=put),api,lambda c,t,k:self.files[k],info)
        return info

    def test_legacy_account_upgrade_and_replay(self):
        self.files[shop.ACCOUNT]=OLD.replace('\n','\r\n')
        self.assertEqual(self.publish(),dict(store_account='verified',store_cart='verified'))
        new=self.files[shop.ACCOUNT]
        self.assertEqual(new.count('href="/dau-gia?nap-vi=1"'),1)
        self.assertLess(new.index('Nạp tiền vào ví SCM'),new.index('Đăng xuất'))
        self.assertEqual(new.replace(shop.TOPUP,'').replace(shop.TOPUP_STYLE,''),OLD)
        self.assertEqual(shop.original(shop.ACCOUNT,new),BASE)
        self.assertEqual(shop.original(shop.ACCOUNT,OLD),BASE)
        self.assertEqual(shop.updated(shop.ACCOUNT,BASE),new)
        self.assertEqual(self.publish(deadline=0)['store_account'],'verified')
        self.assertEqual(self.writes,[shop.ACCOUNT])

    def test_account_deadline_never_allows_cart_write(self):
        self.files[shop.CART]=CART
        self.assertEqual(self.publish(),dict(store_account='verified',store_cart='window'))
        self.assertEqual(self.files[shop.CART],CART)
        self.assertEqual(self.writes,[shop.ACCOUNT])

    def test_window_conflict_and_readback(self):
        for deadline in (0,999,1000,4600):
            self.assertEqual(self.publish(deadline)['store_account'],'window')
        self.files[shop.ACCOUNT]=OLD.replace('Đăng xuất','Thoát')
        self.assertEqual(self.publish()['store_account'],'conflict')
        self.files[shop.ACCOUNT]=OLD
        self.assertEqual(self.publish(edit=True)['store_account'],'edit')
        self.assertFalse(self.writes)
        self.files[shop.ACCOUNT]=OLD
        self.assertEqual(self.publish(save=False)['store_account'],'readback')
        self.assertEqual(self.writes,[shop.ACCOUNT])
