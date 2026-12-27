"""Private owner operations for SCM's MCP dispatcher.

The dispatcher authenticates the owner, stores the exact command for one
short-lived approval and never accepts actor or expected from the caller.
Only return allowlisted fields. Avoid copying the portal's full directory,
customer contacts or carrier/bank references into a model response.
"""
import hmac
import json
import secrets

import scm_access
import scm_desk
import scm_intake
import scm_nonpayment
import scm_partner
import scm_partner_finance as finance
import scm_partner_stack
from scm_evidence import canonical_id
from scm_identity import require, throttle


_ROLE_KEY = secrets.token_bytes(32)
_PARTNER = ('single', 'supplies')
_ROLES = _PARTNER + ('shipping', 'grading')
_PAGE = 10


def _args(actor, params, *fields):
    require(type(actor) is str and canonical_id(actor), 'forbidden', 403)
    require(type(params) is dict and params.keys() <= set(fields), 'invalid')


def _id(params, actor):
    who = canonical_id(params.get('id'))
    require(who, 'invalid')
    require(who != actor, 'self')
    return who


def _user(engine, actor, params):
    email = scm_access._login(params.get('email'))
    require(email, 'email_invalid')
    throttle('mcp:team:' + actor, 24)
    # Exact, unique, active Sapo login. Resolve again on approval, always
    # before the transaction, never relying on the auction contact address.
    user = scm_access.resolve(engine.provider, email)
    require(user['id'] != actor, 'self')
    if 'id' in params:
        require(_id(params, actor) == user['id'], 'email_changed')
    return user


def _page(params):
    page = params.get('page', 1)
    require(type(page) is int and 1 <= page <= 100000)
    return page


def _roles(tx, engine, who, warehouse):
    roles = [warehouse['kind']] if warehouse and warehouse['active'] else []
    roles.extend(r['role'] for r in scm_access._staff(tx, engine) if r['id'] == who)
    return sorted(roles)


def team(engine, actor, params):
    """No arguments returns counts only. Request a page to see IDs."""
    _args(actor, params, 'id', 'email', 'page')
    if 'id' in params or 'email' in params:
        require('page' not in params)
        who = _user(engine, actor, params)['id'] if 'email' in params else _id(params, actor)
        with engine.db.tx() as tx:
            warehouse = scm_partner._warehouse(tx, who)
            out = dict(id=who, roles=_roles(tx, engine, who, warehouse))
            if warehouse:
                out['warehouse'] = warehouse['kind']
                out['partner_active'] = bool(warehouse['active'])
            return out

    page = _page(params)
    with engine.db.tx() as tx:
        # Includes inherited shipping and grading grants and respects revocations.
        members = {}
        for staff in scm_access._staff(tx, engine):
            if staff['id'] != actor:
                members.setdefault(staff['id'], []).append(staff['role'])
        inactive = 0
        for row in tx.rows("""SELECT p.cid,p.active,
                     CASE WHEN s.cid IS NULL THEN 'supplies' ELSE 'single' END AS kind
                     FROM scma_partner p LEFT JOIN scma_partner_single s ON s.cid=p.cid"""):
            if row['cid'] == actor:
                continue
            if row['active']:
                members.setdefault(row['cid'], []).append(row['kind'])
            else:
                inactive += 1
        out = dict(members=len(members), inactive_partners=inactive,
                   counts={role: sum(role in roles for roles in members.values()) for role in _ROLES})
        if 'page' in params:
            start = (page - 1) * _PAGE
            ids = sorted(members, key=lambda cid: (len(cid), cid))
            out.update(roles={cid: sorted(members[cid]) for cid in ids[start:start+_PAGE]},
                       more=start + _PAGE < len(ids))
        return out


def partner_balance(engine, actor, params):
    """Settlement eligibility is computed by the same rules as the owner dashboard."""
    _args(actor, params, 'id', 'state', 'page')
    who = _id(params, actor)
    state = params.get('state')
    if 'state' in params:
        require(state in ('due', 'waiting', 'paid', 'review', 'unset', 'pending', 'cancelled'))
    else:
        require('page' not in params)
    page = _page(params)
    with engine.db.tx() as tx:
        warehouse = scm_partner._warehouse(tx, who)
        require(warehouse, 'not_found')
        balance = finance.summary(tx, who)
        out = dict(id=who, active=bool(warehouse['active']), kind=warehouse['kind'],
                   rate_bps=balance['rate'], version=balance['version'], vnd=balance['totals'],
                   rating=scm_partner_stack.rating(tx, who))
        if state:
            rows = tx.rows('SELECT id,gross,commission,net FROM (' + finance._STATEMENT +
                           ') entries WHERE state=? ORDER BY created DESC,id DESC LIMIT ? OFFSET ?',
                           who, state, _PAGE+1, (page-1)*_PAGE)
            out.update(state=state, rows=rows[:_PAGE], more=len(rows)>_PAGE)
        return out


def partner_tasks(engine, actor, params):
    """Use the live portal rules including direct and transfer deadlines."""
    _args(actor, params, 'view', 'page')
    page = _page(params)
    view = params.get('view', 'all')
    # The domain queue paginates by 30. Only return ten items per request.
    source, index = divmod(page-1, 3)
    start = index * _PAGE
    with engine.db.tx() as tx:
        tasks = scm_intake.queue(tx, engine.db.now(), source+1, view)
    out = dict(counts=tasks['counts'], overdue=tasks['overdue'],
               stack_ship=tasks['ships'], pickups=tasks['pickups'])
    if params:
        rows = tasks['rows']
        out.update(rows=[{k: row[k] for k in ('cid', 'oid', 'task', 'dueAt', 'overdue')}
                         for row in rows[start:start+_PAGE]],
                   more=len(rows)>start+_PAGE or tasks['more'])
    return out


def team_role(engine, actor, params, apply=False, expected=None):
    """Grant by verified email, revoke by account ID. Never change the owner's scope."""
    _args(actor, params, 'action', 'role', 'email', 'id')
    action, role = params.get('action'), params.get('role')
    require(action in ('grant', 'revoke') and role in _ROLES and type(apply) is bool)
    grant = action == 'grant'
    require(grant or 'email' not in params)
    user = _user(engine, actor, params) if grant else None
    who = user['id'] if grant else _id(params, actor)
    with engine.db.tx() as tx:
        now = engine.db.now()
        old = scm_partner._warehouse(tx, who)
        before = _roles(tx, engine, who, old)
        if role == 'grading':
            require(scm_access._camera(engine), 'grading_offline')
        if grant:
            require(not scm_nonpayment.blocked(tx, who), 'blocked')
            require(role not in before, 'role_exists')
            if role in _PARTNER:
                require(not old or old['kind'] == role, 'kind_locked')
                if role == 'supplies':
                    require(not tx.one("""SELECT 1 FROM scma_partner p WHERE active=1 AND NOT EXISTS (
                        SELECT 1 FROM scma_partner_single s WHERE s.cid=p.cid)"""), 'partner_exists')
        else:
            require(role in before, 'changed')
        # Preserve the web flow's identity binding without storing a web
        # preview token. Invalidate this proposal if grants changed in between.
        last = tx.one('SELECT MAX(rowid) AS n FROM scma_partner_audit WHERE cid=?', who)['n']
        binding = json.dumps([actor, who, user, old, last], sort_keys=True).encode()
        preview = dict(id=who, action=action, role=role, before=before,
                       binding=hmac.digest(_ROLE_KEY, binding, 'sha256').hex()[:32])
        if not apply:
            return preview
        require(expected == preview, 'changed')
        if role in _PARTNER:
            name = old['name'] if old else ('Thẻ lẻ #' if role == 'single' else 'Phụ kiện #') + who
            scm_partner._permission(tx, actor, action,
                dict(id=who, kind=role, name=name, confirm=action), now,
                email_target=who if grant else None)
        else:
            scm_access._save_staff(tx, engine, actor, who, role, now, user)
            tx.do('DELETE FROM scma_access_preview WHERE cid=?', who)
        return dict(saved=True, id=who, role=role, action=action)


def partner_commission(engine, actor, params, apply=False, expected=None):
    """Set a prospective fee. Existing receipts and unset balances stay untouched."""
    _args(actor, params, 'id', 'rate_bps', 'version')
    who = _id(params, actor)
    rate, version = params.get('rate_bps'), params.get('version')
    require(type(rate) is int and 0 <= rate <= 10000 and type(version) is int and version >= 0)
    require(type(apply) is bool)
    require(scm_desk.ready(engine) and engine.provider is not None, 'offline')
    with engine.db.tx() as tx:
        partner = scm_partner._delegate(tx, actor, who)
        old = finance._rate(tx, who)
        require(version == old['version'] and rate != old['rate'], 'changed')
        if not version:
            require(not tx.one("""SELECT 1 FROM scma_revenue WHERE cid=? AND payment='paid'
                      AND version IS NULL AND binding IS NOT NULL LIMIT 1""", who), 'unset_confirm')
        preview = dict(id=who, kind=partner['kind'], previous_bps=old['rate'],
                       rate_bps=rate, version=version, retroactive=False)
        if not apply:
            return preview
        require(expected == preview, 'changed')
        finance._configure(tx, actor, who, dict(rate=rate, version=version), engine.db.now())
        return dict(saved=True, id=who, rate_bps=rate, version=version+1)


READS = dict(team=team, partner_balance=partner_balance, partner_tasks=partner_tasks)
WRITES = dict(team_role=team_role, partner_commission=partner_commission)
HELP = {
    'team': 'Counts. Optional page=1+ for IDs/roles or id|email for one account.',
    'partner_balance': 'id. Optional state=due|waiting|paid|review|unset|pending|cancelled, page=1+.',
    'partner_tasks': 'Counts. Optional view=all|direct|verify|transfer|receive|send|review|received, page=1+.',
    'team_role': 'action=grant with email or revoke with id. role=single|supplies|shipping|grading.',
    'partner_commission': 'id, version from partner_balance, rate_bps (500 = 5%). Future only.'
}
