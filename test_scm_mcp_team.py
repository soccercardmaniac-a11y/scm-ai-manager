"""Owner dispatcher unit tests. The provider is an offline Sapo stub."""
import json
from unittest import TestCase
from unittest.mock import patch

import scm_mcp_team as ops
import scm_partner_orders
import test_scm_access as access
import test_scm_partner_orders as inbox
from scm_identity import Stop
from test_scm_partner import OWNER


class Team(TestCase):
    setUp = access.EmailAccess.setUp
    tearDown = access.EmailAccess.tearDown

    def grant(self, role, email=access.EMAIL):
        cmd = dict(action='grant', role=role, email=email)
        preview = ops.team_role(self.engine, OWNER, cmd)
        return ops.team_role(self.engine, OWNER, cmd, apply=True, expected=preview)

    def test_email_lookup_and_approval_are_private_and_scoped(self):
        self.assertEqual(ops.team(self.engine, OWNER, {'email':access.EMAIL.upper()}),
                         {'id':self.cid, 'roles':[]})
        cmd = dict(action='grant', role='shipping', email=access.EMAIL)
        proposal = ops.team_role(self.engine, OWNER, cmd)
        with self.db.tx() as tx:
            for table in ('scma_access_preview', 'scma_staff_access', 'scma_partner_audit'):
                self.assertEqual(tx.rows('SELECT * FROM ' + table), [])
        self.assertNotIn('@', str(proposal))
        self.assertNotIn('Mai', str(proposal))
        for bad in [dict(role='grading'), dict(email='other@example.test')]:
            self.assertRaisesRegex(Stop,'changed',ops.team_role,self.engine,OWNER,
                                   dict(cmd, **bad),apply=True,expected=proposal)
        self.api.detail['first_name'] = 'Changed'
        self.assertRaisesRegex(Stop,'changed',ops.team_role,self.engine,OWNER,cmd,
                               apply=True,expected=proposal)
        self.api.detail = {}
        self.assertRaisesRegex(Stop,'changed',ops.team_role,self.engine,OWNER,cmd,apply=True)
        saved = ops.team_role(self.engine, OWNER, cmd, apply=True, expected=proposal)
        self.assertEqual(saved, dict(saved=True, action='grant',id=self.cid,role='shipping'))
        self.assertRaisesRegex(Stop,'role_exists',ops.team_role,self.engine,OWNER,cmd,apply=True,expected=proposal)
        self.grant('grading')
        self.grant('single')
        rows = ops.team(self.engine, OWNER, {'page':1})
        self.assertEqual(rows['members'], 1)
        self.assertEqual(rows['roles'][self.cid], ['grading', 'shipping', 'single'])
        self.assertNotRegex(json.dumps(rows), r'@|Mai')
        self.assertNotIn('roles',ops.team(self.engine,OWNER,{}))
        for role in ('single', 'shipping', 'grading'):
            cmd = dict(action='revoke', role=role, id=self.cid)
            preview = ops.team_role(self.engine, OWNER, cmd)
            self.assertIn(role, preview['before'])
            ops.team_role(self.engine, OWNER, cmd, apply=True, expected=preview)
            self.assertNotIn(role, ops.team(self.engine, OWNER, {'id':self.cid})['roles'])
        self.assertEqual(ops.team(self.engine,OWNER,{})['inactive_partners'], 1)
        self.assertRaisesRegex(Stop,'kind_locked',self.grant,'supplies')
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT COUNT(*) n FROM scma_partner_audit WHERE owner=?',OWNER)['n'],6)

    def test_grant_only_active_exact_match_not_self_or_admin(self):
        cmd = dict(action='grant', role='single', email=access.EMAIL)
        for bad in [dict(role='owner'), dict(role='admin'), dict(role='partner'),
                    dict(wide=True), dict(email='owner@example.test'), dict(id=access.OTHER),
                    dict(email=None), dict(action='revoke',id=OWNER), dict(action='remove')]:
            self.assertRaises(Stop,ops.team_role,self.engine,OWNER,dict(cmd, **bad))
        self.api.detail['enabled'] = False
        self.assertRaisesRegex(Stop,'email_inactive',self.grant,'shipping')
        self.api.detail = {}
        with patch('scm_nonpayment.blocked',return_value=True):
            self.assertRaisesRegex(Stop,'blocked',self.grant,'shipping')
        self.grant('supplies')
        self.assertRaisesRegex(Stop,'partner_exists',self.grant,'supplies','other@example.test')
        self.assertEqual(ops.team(self.engine, OWNER, {})['members'], 1)

    def test_commission_requires_version_preview_and_unchanged_target(self):
        self.grant('single')
        p = dict(id=self.cid,rate_bps=575,version=0)
        for bad in [dict(rate_bps=True),dict(rate_bps=10001),dict(version=1),
                    dict(rate_bps=0.5),dict(applyUnset=True),dict(payout=1)]:
            self.assertRaises(Stop,ops.partner_commission,self.engine,OWNER,dict(p,**bad))
        preview = ops.partner_commission(self.engine,OWNER,p)
        self.assertFalse(preview['retroactive'])
        self.assertRaisesRegex(Stop,'changed',ops.partner_commission,self.engine,OWNER,
                               dict(p,rate_bps=1),apply=True,expected=preview)
        self.assertEqual(ops.partner_balance(self.engine,OWNER,dict(id=self.cid))['version'],0)
        ops.partner_commission(self.engine,OWNER,p,apply=True,expected=preview)
        self.assertRaisesRegex(Stop,'changed',ops.partner_commission,self.engine,OWNER,
                               p,apply=True,expected=preview)
        result = ops.partner_balance(self.engine,OWNER,dict(id=self.cid,state='due'))
        self.assertEqual((result['rate_bps'],result['version'],result['rows']), (575,1,[]))
        with self.db.tx() as tx:
            self.assertFalse(tx.rows('SELECT * FROM scma_partner_payout'))

    def test_invalid_filters_never_expand_access(self):
        for op,p in [('team',dict(page=True)),('partner_balance',dict(id='0')),
                     ('partner_balance',dict(id='333',state='any')),
                     ('partner_tasks',dict(page=0)),('partner_tasks',dict(view='any'))]:
            self.assertRaises(Stop,ops.READS[op],self.engine,OWNER,p)
        for op in [*ops.READS.values(), *ops.WRITES.values()]:
            self.assertRaises(Stop,op,self.engine,OWNER,dict(actor=self.cid))
            self.assertRaisesRegex(Stop,'forbidden',op,self.engine,None,{})


class Assignments(TestCase):
    cid = '44'
    setUp = inbox.PartnerInbox.setUp

    def test_due_tasks_and_finance_use_owner_portal_rules_no_personal_info(self):
        scm_partner_orders.dispatch(self.engine)
        self.t += 24 * 3600
        reads = len(self.provider.scans)
        summary = ops.partner_tasks(self.engine,OWNER,{})
        self.assertEqual((summary['overdue'],summary['counts']), (1,{'direct':1}))
        self.assertNotIn('rows',summary)
        rows = ops.partner_tasks(self.engine,OWNER,dict(view='direct'))['rows']
        self.assertEqual(rows, [dict(cid='44',oid='1401',task='direct',overdue=True,dueAt=self.t-10)])
        self.assertEqual(ops.partner_tasks(self.engine, OWNER, dict(page=2))['rows'],[])
        balance = ops.partner_balance(self.engine,OWNER,dict(id=self.cid,state='unset'))
        self.assertEqual(balance['vnd']['unsetGross'],70000)
        self.assertEqual(balance['rows'], [dict(id='1401',gross=70000,commission=None,net=None)])
        self.assertNotRegex(str((rows,balance)), r'(@|PRIVATE|SECRET|0900000000|Buyer A|tracking|reference)')
        self.assertEqual(len(self.provider.scans),reads)
        with patch('scm_desk.ready',return_value=True):
            self.assertRaisesRegex(Stop,'unset_confirm',ops.partner_commission,self.engine,OWNER,
                                   dict(id=self.cid,version=0,rate_bps=100))

    def test_mixed_order_counts_each_warehouse_and_48_hour_deadline(self):
        self.add_seller = inbox.PartnerInbox.add_seller.__get__(self)
        self.add_seller()
        scm_partner_orders.dispatch(self.engine)
        self.t += 24*3600
        result = ops.partner_tasks(self.engine,OWNER,dict(page=1))
        self.assertEqual((result['counts'],result['overdue']), ({'transfer':2},0))
        self.t += 24*3600
        self.assertEqual(ops.partner_tasks(self.engine,OWNER,{})['overdue'],2)
