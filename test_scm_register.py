from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import scm_register as reg
from scm_identity import Stop

BASE=('{% form "customer_register" %}<input name="email">'+reg.PHONE+'<input name="password">'+reg.BUTTON+' class="submit">Đăng ký</button>{% endform %}'
      '<div class="block social-login--facebooks margin-top-15">{{ social_login.google_button }}</div>')

class Provision(TestCase):
    def setUp(self):
        self.enterContext(patch.object(reg,'BASELINE',reg.digest(BASE)))
        self.enabled=self.enterContext(patch.object(reg.scm_sms,'ready',return_value=False))
        self.info=dict(ledger='attached',backup='verified')
        self.text=BASE
        self.writes=0
        self.main=reg.THEME

    def put(self,path,json):
        self.assertEqual(json['asset']['key'],reg.KEY)
        self.text=json['asset']['value']
        self.writes+=1
        return SimpleNamespace(status_code=200)

    def deploy(self):
        reg.provision(self,lambda *a:{'themes':[dict(id=self.main,role='main')]},lambda *a:self.text,self.info)

    def test_idempotent_and_no_changes_without_credentials(self):
        self.deploy()
        self.assertEqual((self.writes,self.text,self.info['store_signup']),(0,BASE,'waiting_for_keys'))
        self.enabled.return_value=True
        self.deploy()
        self.assertEqual(self.info['store_signup'],'active')
        self.assertIn(reg.SUBMIT,self.text)
        self.assertIn(reg.NUMBER,self.text)
        self.assertNotIn('social_login.',self.text)
        self.assertEqual(self.text.count('name="password"'),1)
        self.assertEqual(self.text.count('id="scm-signup"'),1)
        self.deploy()
        self.assertEqual(self.writes,1)
        self.enabled.return_value=False
        self.deploy()
        self.assertEqual(self.info['store_signup'],'missing_keys')
        self.assertEqual(self.writes,1)

    def test_pinned_active_theme_and_storage(self):
        self.enabled.return_value=True
        self.main=0
        self.assertRaisesRegex(Stop,'theme',self.deploy)
        self.main=reg.THEME
        self.info['ledger']='unavailable'
        self.assertRaisesRegex(Stop,'storage',self.deploy)
        self.text+='shop edit'
        self.assertRaisesRegex(Stop,'conflict',self.deploy)
        self.assertEqual(self.writes,0)
