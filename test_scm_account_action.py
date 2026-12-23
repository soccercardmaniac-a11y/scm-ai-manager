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
