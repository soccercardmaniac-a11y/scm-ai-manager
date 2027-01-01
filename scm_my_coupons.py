"""Read the signed-in customer's existing New Year receipts, without issuing codes."""
import httpx

from scm_evidence import canonical_id
from scm_identity import require
from scm_newyear import START, END


def _usage(api, client, row):
    # The issuer verified exactly one code on this rule. Never serve a code
    # taken from the provider response, even when the API returns a different one.
    rid = canonical_id(row['rule_id'])
    if not rid:
        return 'unknown'
    try:
        codes = api.read(client, 'price_rules/' + rid + '/discount_codes.json')['discount_codes']
        if type(codes) is list and len(codes) == 1:
            code = codes[0]
            count = code.get('usage_count')
            if (canonical_id(code.get('id')) and canonical_id(code.get('price_rule_id')) == rid
                    and code.get('code') == row['code'] and type(count) is int and count >= 0):
                return 'used' if count else 'active'
    except Exception:
        pass
    return 'unknown'


def list_mine(engine, cid):
    """cid comes exclusively from the verified Sapo session, including for staff."""
    require(type(cid) is str and canonical_id(cid), 'session', 401)
    db = engine.db
    require(db and db.desk, 'service', 503)
    # Include a winning receipt even during the short gap before reservation.
    with db.tx() as tx:
        rows = tx.rows("""SELECT COALESCE(v.issued,s.at) AS issued, COALESCE(v.expires,?) AS expires,
                         v.state, v.code, v.rule_id
                         FROM scma_ny2027_spin_v2 s
                         LEFT JOIN scma_ny2027_voucher_v2 v ON v.id=s.id
                         WHERE s.cid=? AND s.prize='v10' AND s.at>=? AND s.at<?
                         ORDER BY s.at DESC, s.attempt DESC LIMIT 2""", END, cid, START, END)
    # Never block the ledger on a provider request. No writes or retries of issuance.
    due = [row for row in rows if row['state'] == 'active' and row['expires'] > db.now()]
    for row in due:
        row['state'] = 'unknown'
    if due:
        try:
            with engine.provider.client() as client:
                if isinstance(client, httpx.Client):
                    client.timeout = httpx.Timeout(2.5)
                for row in due:
                    if db.now() < row['expires']:
                        row['state'] = _usage(engine.provider, client, row)
        except Exception:
            pass
    now = db.now()
    items = []
    for row in rows:
        state = row['state']
        if now >= row['expires']:
            state = 'expired'
        elif state not in ('active', 'unknown', 'used'):
            state = 'pending'
        item = dict(source='ny2027', amount=10000, issued=row['issued'],
                    expires=row['expires'], state=state)
        if state in ('active', 'unknown'):
            item['code'] = row['code']
        items.append(item)
    items.sort(key=lambda item: item['state'] in ('used', 'expired'))
    return dict(now=now, items=items)
