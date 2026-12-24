import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import scm_register as reg
from scm_identity import Stop

BASE=('{% form "customer_register" %}<input name="email">'+reg.PHONE+'<input name="password">'+reg.BUTTON+' class="submit">Đăng ký</button>{% endform %}'
      '<div class="block social-login--facebooks margin-top-15">{{ social_login.google_button }}</div>')

class Provision(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,{},clear=True))
        volume=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(reg,'VOLUME',volume))
        self.mounted=self.enterContext(patch.object(reg.scm_disk,'mounted',return_value=True))
        self.backup=volume/reg.BACKUP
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
        self.assertFalse(self.backup.exists())
        self.enabled.return_value=True
        self.deploy()
        self.assertEqual(self.backup.read_bytes(),BASE.encode())
        self.assertEqual(self.backup.stat().st_mode&0o777,0o600)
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

    def rollback(self):
        self.enabled.return_value=False
        os.environ['SCM_EOTP_ENABLED']='0'
        self.deploy()

    def test_explicit_rollback_then_reenable_never_replaces_original(self):
        self.text=BASE+'\r\n'
        self.enabled.return_value=True
        self.deploy()
        saved=self.backup.stat()
        self.assertEqual(self.backup.read_bytes(),(BASE+'\r\n').encode())
        self.rollback()
        self.assertEqual((self.writes,self.text,self.info['store_signup']),(2,BASE+'\r\n','restored'))
        self.rollback()
        self.assertEqual(self.writes,2)
        os.environ['SCM_EOTP_ENABLED']='1'
        self.enabled.return_value=True
        self.deploy()
        self.assertEqual(self.writes,3)
        self.assertTrue(os.path.samestat(saved,self.backup.stat()))
        self.assertEqual(saved.st_mtime_ns,self.backup.stat().st_mtime_ns)

    def test_no_rollback_if_bid_verification_required_or_credentials_missing(self):
        self.enabled.return_value=True
        self.deploy()
        self.enabled.return_value=False
        os.environ['SCM_EOTP_ENABLED']='1'
        self.deploy()
        os.environ['SCM_BID_PHONE_VERIFY']='1'
        self.rollback()
        self.assertEqual((self.writes,self.text,self.info['store_signup']),(1,reg.render(BASE),'missing_keys'))

    def test_backup_failure_blocks_first_publish_and_preserves_existing_file(self):
        self.enabled.return_value=True
        self.mounted.return_value=False
        self.assertRaisesRegex(Stop,'storage',self.deploy)
        self.assertFalse(self.backup.exists())
        self.mounted.return_value=True
        with patch.object(reg.os,'link',side_effect=OSError('no space')):
            self.assertRaisesRegex(Stop,'signup_backup',self.deploy)
        self.assertFalse(self.backup.exists())
        self.backup.write_text('invalid')
        self.backup.chmod(0o600)
        self.assertRaisesRegex(Stop,'signup_backup',self.deploy)
        self.assertEqual(self.backup.read_text(),'invalid')
        self.assertEqual((self.writes,self.text),(0,BASE))

    def test_rollback_requires_valid_private_regular_backup(self):
        self.text=reg.render(BASE)
        self.assertRaisesRegex(Stop,'signup_backup',self.rollback)
        self.backup.write_text('invalid')
        self.backup.chmod(0o600)
        self.assertRaisesRegex(Stop,'signup_backup',self.rollback)
        self.backup.write_text(BASE)
        self.backup.chmod(0o644)
        self.assertRaisesRegex(Stop,'signup_backup',self.rollback)
        self.backup.chmod(0o600)
        other=self.backup.rename(reg.VOLUME/'other')
        self.backup.symlink_to(other)
        self.assertRaisesRegex(Stop,'signup_backup',self.rollback)
        self.assertEqual((self.writes,self.text),(0,reg.render(BASE)))

    def test_rollback_refuses_changed_theme_template_or_concurrent_edit(self):
        self.enabled.return_value=True
        self.deploy()
        live=self.text
        self.main=0
        self.assertRaisesRegex(Stop,'theme',self.rollback)
        self.main=reg.THEME
        self.text='shop edit'+live
        self.assertRaisesRegex(Stop,'conflict',self.rollback)
        self.text=live
        def edited(*args):
            self.text='shop edit'+live
            return {'themes':[dict(id=self.main,role='main')]}
        self.assertRaisesRegex(Stop,'edit',reg.provision,self,edited,lambda *a:self.text,self.info)
        self.assertEqual((self.writes,self.text),(1,'shop edit'+live))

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
