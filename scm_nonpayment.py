"""Owner-confirmed overdue wins. No customer, inventory or checkout mutation.

Offer agreements and nonpayment decisions are append-only. Relisting does
not by itself bar a bidder. A separate ban is applied only while supported
by the evidence. A late receipt or unresolved provider discrepancy takes
precedence over the ban.
"""
import secrets

from scm_identity import require

TERMS = 'responsibility-v1'
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_offer_terms(
    lot TEXT NOT NULL, seq INTEGER NOT NULL, terms TEXT NOT NULL,
    PRIMARY KEY(lot,seq),
    FOREIGN KEY(lot,seq) REFERENCES scma_sale_offer(lot,seq)
);
CREATE TABLE IF NOT EXISTS scma_unpaid(
    lot TEXT PRIMARY KEY REFERENCES scma_sale(lot), cid TEXT NOT NULL,
    manager TEXT NOT NULL, at INTEGER NOT NULL, deadline INTEGER NOT NULL,
    price INTEGER NOT NULL, banned INTEGER NOT NULL CHECK(banned IN (0,1)),
    evidence TEXT NOT NULL CHECK(evidence IN ('no_checkout','closed_checkout')),
    CHECK(at>=deadline)
);
CREATE INDEX IF NOT EXISTS scma_unpaid_by_customer ON scma_unpaid(cid,banned);
CREATE UNIQUE INDEX IF NOT EXISTS scma_staff_ban_by_lot ON scma_staff_log(subject)
    WHERE action='banWinner';
CREATE TABLE IF NOT EXISTS scma_relist(
    source TEXT PRIMARY KEY REFERENCES scma_unpaid(lot),
    child TEXT NOT NULL UNIQUE REFERENCES scma_item(id),
    manager TEXT NOT NULL, at INTEGER NOT NULL,
    CHECK(child<>source)
)
"""


def accept(tx,cid,request):
    """Called only for a newly accepted maximum, inside its transaction."""
    if request.get('terms') != TERMS:
        return
    require(tx.do("""INSERT INTO scma_offer_terms(lot,seq,terms)
                    SELECT lot,seq,? FROM scma_sale_offer
                    WHERE lot=? AND cid=? AND opid=?""",
                  TERMS,request['lot'],cid,request['key'].lower()).rowcount==1,'changed')


def _eligible(tx,lot,cid):
    # The exact highest offer must carry the agreement. A previous winner who
    # never saw the payment policy can be relisted, never banned retroactively.
    row=tx.one("""SELECT t.terms FROM scma_sale_offer o
                LEFT JOIN scma_offer_terms t ON t.lot=o.lot AND t.seq=o.seq
                WHERE o.lot=? AND o.cid=? ORDER BY o.ceiling DESC,o.seq LIMIT 1""",lot,cid)
    return bool(row and row['terms']==TERMS)


def _evidence(tx,lot,leader,deadline):
    q=tx.one("SELECT * FROM scma_winpay WHERE lot=?",lot)
    if not q:
        return 'no_checkout'
    if (q['cid']==leader and q['state']=='hidden' and q['pid'] and q['variant']
            and not q['cleanup'] and q['until_ts']<=deadline
            and all(q[k] is None for k in ('oid','paid_at','ref','receipt','fulfillment','collected_at'))):
        return 'closed_checkout'
    return None


def _valid(tx,case):
    sale=tx.one('SELECT * FROM scma_sale WHERE lot=?',case['lot'])
    return bool(sale and sale['status']=='expired' and sale['leader']==case['cid']
                and sale['price']==case['price'] and sale['deadline']==case['deadline']
                and _evidence(tx,case['lot'],case['cid'],case['deadline'])==case['evidence'])


def blocked(tx,cid):
    # Existing cases record a ban in the initial decision. If the manager
    # relists first, desk.mutate appends the later ban to the staff log in
    # the same transaction. Keep the original nonpayment record immutable.
    return bool(cid and any(_valid(tx,case) for case in tx.rows(
        """SELECT u.* FROM scma_unpaid u WHERE u.cid=? AND (u.banned=1 OR EXISTS (
           SELECT 1 FROM scma_staff_log l WHERE l.action='banWinner' AND l.subject=u.lot
           AND l.at>=u.at))""",cid)))


def source(tx,lot):
    return tx.one("""SELECT u.* FROM scma_relist r JOIN scma_unpaid u
                   ON u.lot=r.source WHERE r.child=?""",lot)


def _sources(tx,lot):
    seen=set()
    while True:
        case=source(tx,lot)
        if not case:
            return
        require(case['lot'] not in seen,'review')
        seen.add(case['lot'])
        yield case
        lot=case['lot']


def conflict(tx,lot):
    return not all(_valid(tx,case) for case in _sources(tx,lot))


def check_source(tx,lot):
    """Recheck all ancestors before live offers or starting a new checkout."""
    require(not conflict(tx,lot),'review')


def details(tx,item):
    """Private manager metadata. Never add winner identifiers to public cards."""
    lot=item['id']
    parent=source(tx,lot)
    if parent:
        item.update(relistedFrom=parent['lot'],relistConflict=conflict(tx,lot))
    if not item.get('sale') or item['status'] not in ('expired','paid'):
        return
    case=tx.one("SELECT * FROM scma_unpaid WHERE lot=?",lot)
    child=tx.one("SELECT child FROM scma_relist WHERE source=?",lot)
    proof=_evidence(tx,lot,item['leader'],item['deadline'])
    expired=item['status']=='expired'
    safe=bool(expired and proof and not item.get('relistConflict') and (not case or _valid(tx,case)))
    eligible=_eligible(tx,lot,item['leader'])
    banned=blocked(tx,item['leader'])
    import scm_stock_drafts
    moved=scm_stock_drafts.has_source(tx,lot)
    item.update(canConfirmUnpaid=safe and not case, canRelist=bool(safe and not child and not moved),
                canBanWinner=safe and eligible and not banned,
                banApplies=eligible, auctionBanned=banned,
                waitReconciliation=expired and not proof, unpaidEvidence=proof if expired else None,
                unpaidConfirmedAt=case['at'] if case else None, relistedAs=child['child'] if child else None)


def _target(tx,data,t,op):
    lot=data['id']
    row=tx.one("""SELECT s.*,i.rev FROM scma_sale s JOIN scma_item i
                ON i.id=s.lot WHERE s.lot=? AND i.phase='listed'""",lot)
    require(data.get('confirm')==op,'confirm')
    require(row and row['status']=='expired' and row['leader'] and row['leader']==data.get('customer')
            and row['deadline']<=t and all(type(data.get(k)) is int and data[k]==row[k]
            for k in ('rev','price','deadline')),'changed')
    if op=='recheckWinner':
        return row
    if op in ('confirmUnpaid','banWinner'):
        require(data.get('checkedPayment') is True,'confirm')
    check_source(tx,lot)
    row['evidence']=_evidence(tx,lot,row['leader'],row['deadline'])
    require(row['evidence'],'review')
    eligible=_eligible(tx,lot,row['leader'])
    require(data.get('banApplies') is eligible,'changed')
    case=tx.one("SELECT * FROM scma_unpaid WHERE lot=?",lot)
    require(not case or (case['at']<=t and _valid(tx,case)),'changed')
    row['new_case']=not case
    row['banned']=False
    if op=='confirmUnpaid':
        # Old clients explicitly confirm a permanent ban if eligible.
        require(not case,'changed')
        row['banned']=eligible
    elif op=='banWinner':
        require(eligible and not blocked(tx,row['leader']),'changed')
        row['banned']=True
    else:
        import scm_stock_drafts
        require(op=='relist' and not scm_stock_drafts.has_source(tx,lot) and
                not tx.one("SELECT child FROM scma_relist WHERE source=?",lot),'changed')
        # Only legacy clients relisting an already confirmed case can omit
        # the checkbox. A direct relist always needs its own payment check.
        require(data.get('checkedPayment') is True or (case and 'checkedPayment' not in data),'confirm')
    return row


def preflight(engine,data,op,previous):
    """No remote calls inside the serialized ledger transaction."""
    from scm_winpay import check, verify_closed
    db=engine.db
    with db.tx() as tx:
        # Check replay and eligibility under one lock. A concurrent retry may
        # otherwise see the committed child after a separate replay check.
        if previous(tx):
            return None
        t=db.now()
        db.advance(tx,t)
        if op in ('publishNow','publishSale','preview'):
            require(data.get('confirm')==op,'confirm')
            parent=source(tx,data['id'])
            if not parent:
                return None
            check_source(tx,data['id'])
            ids=[case['lot'] for case in _sources(tx,data['id']) if case['evidence']=='closed_checkout']
        else:
            row=_target(tx,data,t,op)
            ids=[data['id']] if row.get('evidence')=='closed_checkout' else []
    if op=='recheckWinner':
        check(engine,data['id'])
    for lot in ids:
        verify_closed(engine,lot)
    return data['id']


def apply(tx,data,t,op,checked,cid):
    require(checked==data['id'],'changed')
    if op=='recheckWinner':
        return data['id']
    row=_target(tx,data,t,op)
    lot=row['lot']
    if row['new_case']:
        tx.do("""INSERT INTO scma_unpaid(lot,cid,manager,at,deadline,price,banned,evidence)
                 VALUES(?,?,?,?,?,?,?,?)""",lot,row['leader'],cid,t,row['deadline'],
              row['price'],int(row['banned']),row['evidence'])
    if op!='relist':
        return lot
    import scm_categories
    draft='SCM-'+secrets.token_hex(6).upper()
    # Reuse immutable content-addressed photos. No start, deadline, bids,
    # payment references or bidder details are copied into the new auction.
    tx.do("""INSERT INTO scma_item(id,title,description,photos,start,stop,opening,step,phase,rev,updated)
             SELECT ?,title,description,photos,NULL,NULL,opening,step,'draft',1,?
             FROM scma_item WHERE id=?""",draft,t,lot)
    scm_categories.copy_from(tx,lot,draft)
    tx.do('INSERT INTO scma_specs(lot,specs) SELECT ?,specs FROM scma_specs WHERE lot=?',draft,lot)
    tx.do('INSERT INTO scma_partner_lot(lot,cid) SELECT ?,cid FROM scma_partner_lot WHERE lot=?',draft,lot)
    tx.do("INSERT INTO scma_relist(source,child,manager,at) VALUES(?,?,?,?)",lot,draft,cid,t)
    import scm_partner_stock
    scm_partner_stock.relist(tx,lot,draft)
    return draft
