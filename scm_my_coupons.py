"""Read the signed-in customer's existing New Year receipts, without issuing codes."""
import httpx

from scm_evidence import canonical_id
from scm_identity import require
from scm_newyear import START, END, DAY1_START, DAY1_END
from scm_ny_campaign import TERMS


def _usage(api, client, row):
    # The issuer verified exactly one code on this rule. Never serve a code
    # taken from the provider response, even when the API returns a different one.
    rid = canonical_id(row['rule_id'])
    if not rid:
        return 'unknown'
    try:
        codes = api.read(client, 'price_rules/' + rid + '/discount_codes.json')['discount_codes']
        if type(codes) is list and len(codes) == 1:
            from scm_ny_campaign import _check_discount
            count = _check_discount(codes[0],rid,row['code'])
            if count is not None:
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
        rows = tx.rows("""SELECT COALESCE(v.issued,s.at) AS issued, ? AS expires,
                         s.prize, v.state, v.code, v.rule_id
                         FROM scma_ny2027_spin_d2 s
                         LEFT JOIN scma_ny2027_voucher_d2 v ON v.id=s.id
                           AND v.expires=? AND v.issued>=s.at AND v.issued<?
                         WHERE s.cid=? AND s.prize IN ('v30','v50') AND s.at>=? AND s.at<?
                         ORDER BY s.at DESC, s.attempt DESC LIMIT 2""", END, END, END, cid, START, END)
        # The previous pool has closed. Never fetch its bearer codes, reissue
        # a missing voucher or adopt the new expiry for an old receipt.
        archive = tx.rows("""SELECT COALESCE(v.issued,s.at) AS issued
                             FROM scma_ny2027_spin_v2 s
                             LEFT JOIN scma_ny2027_voucher_v2 v ON v.id=s.id
                             WHERE s.cid=? AND s.prize='v10' AND s.at>=? AND s.at<?
                             ORDER BY s.at DESC, s.attempt DESC LIMIT 2""", cid, DAY1_START, DAY1_END)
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
        amount, minimum = TERMS[row['prize']]
        item = dict(source='ny2027', amount=amount, minimum=minimum, combinable=False,
                    issued=row['issued'], expires=row['expires'], state=state)
        if state in ('active', 'unknown'):
            item['code'] = row['code']
        items.append(item)
    items.extend(dict(source='ny2027', amount=10000, issued=row['issued'],
                      expires=DAY1_END, state='expired') for row in archive)
    items.sort(key=lambda item: item['state'] in ('used', 'expired'))
    return dict(now=now, items=items)
