"""Only an unused, revoked Supplies role may be corrected via email."""
from unittest import TestCase

import scm_identity as auth
import test_scm_access as access
from test_scm_partner import OWNER


class WarehouseCorrection(TestCase):
    setUp=access.EmailAccess.setUp
    tearDown=access.EmailAccess.tearDown
    call=access.EmailAccess.call
    grant=access.EmailAccess.grant
    lookup=access.EmailAccess.lookup
    revoke=access.EmailAccess.revoke
    pending=access.EmailAccess.pending
    upgrade=dict(kind='single',name='Thẻ A',convertUnusedSupplies=True)

    def supplies(self):
        self.grant('partner',kind='supplies',name='Kho A')

    def test_correction_is_explicit_email_only_audited_and_preserves_other_roles(self):
        self.assertNotIn('canConvertUnusedSupplies',self.lookup())
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.grant,'partner',**self.upgrade)
        self.supplies()
        self.grant('shipping')
        self.assertNotIn('canConvertUnusedSupplies',self.lookup())
        self.assertRaisesRegex(auth.Stop,'partner_exists',self.grant,'partner',**self.upgrade)
        self.revoke('partner')
        self.assertIs(self.lookup()['canConvertUnusedSupplies'],True)
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.call,OWNER,'grant',
                               **dict(access.portal.Portal.pair(self),**self.upgrade))
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.grant,'partner',
                               **dict(self.upgrade,convertUnusedSupplies=1))
        self.grant('partner',**self.upgrade)
        before=self.lookup()
        self.assertCountEqual(before['roles'],['partner','shipping'])
        self.assertEqual((before['kind'],before['partnerName']),('single','Thẻ A'))
        with self.db.tx() as tx:
            audit=tx.rows('SELECT action FROM scma_partner_audit WHERE cid=? ORDER BY rowid',self.cid)
            self.assertEqual([r['action'] for r in audit],
                             ['grant','grant_shipping','revoke','supplies_to_single','grant'])
        self.revoke('partner')
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.grant,'partner',kind='supplies',name='Kho A')

    def test_any_product_including_reserved_blocks_changed_role_at_commit(self):
        self.supplies()
        self.revoke('partner')
        pending=self.pending('partner',**self.upgrade)
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,name,price,created,stage)
                     VALUES(?,'key','digest','tok','Item',5000,?,'reserved')""",self.cid,self.t)
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.call,OWNER,'grantEmail',**pending)
        self.assertEqual(self.lookup()['suppliesHistory'],'product')
        self.assertEqual(self.call(self.cid,'view'),dict(role='member'))
        self.supplies()
        self.assertEqual(self.call(self.cid,'view')['kind'],'supplies')

    def test_auction_history_cannot_move(self):
        self.supplies()
        self.call(self.cid,'createLot',**access.portal.Portal.lot(self))
        self.revoke('partner')
        self.assertEqual(self.lookup()['suppliesHistory'],'auction')
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.grant,'partner',**self.upgrade)

    def test_outstanding_fee_configuration_stays_with_supplies(self):
        self.supplies()
        self.call(OWNER,'setCommission',id=self.cid,rate=300,version=0,confirm='setCommission')
        self.revoke('partner')
        self.assertEqual(self.lookup()['suppliesHistory'],'commission')
        self.assertRaisesRegex(auth.Stop,'kind_locked',self.grant,'partner',**self.upgrade)
