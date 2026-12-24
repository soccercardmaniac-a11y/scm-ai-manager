"""One-time summary of pre-activation lead losses in the 24 Dec 2026 slab sale.

Only public links 10014 through 10052, and only until 17:00 Vietnam time on
the day of approval. Never create bids, change subscriptions or replay the
regular outbox. The normal event TTL and sender stay independent.
"""
from collections import Counter, defaultdict
import hashlib
import json
import re
import time

import scm_outbid as mail
import scm_outbid_digest

START, END = 1798102800, 1798106400
SCOPE = """ FROM scma_share h JOIN scma_sale s ON s.lot=h.lot
            JOIN scma_item i ON i.id=s.lot LEFT JOIN scma_category k ON k.lot=s.lot
            WHERE h.id BETWEEN 14 AND 52 """


def _audit(tx, now):
    rows=tx.rows("SELECT h.id, i.title, k.category, s.stop, s.bids, s.start, s.status, i.phase"+SCOPE)
    scoped=len(rows)==39 and all(
        re.search(r'\| SCM [0-9]+(?:[.][0-9]+)?$', r['title'].strip())
        and r['category'] in (None,'single') and 1798128000<=r['stop']<=1798131600
        for r in rows)
    counts=dict(scope=scoped, total=len(rows), at=now,
        opened=sum(r['phase']=='listed' and r['status']=='open' and r['start']<=now<r['stop'] for r in rows))
    if not scoped:
        return counts, {}
    q="""SELECT a.cid,b.lot,b.n,b.at,s.stop,s.leader,h.id,s.status,i.phase
            FROM scma_share h JOIN scma_sale s ON s.lot=h.lot
            JOIN scma_item i ON i.id=h.lot
            JOIN scma_sale_bid b ON b.lot=h.lot
            JOIN scma_sale_bid a ON a.lot=b.lot AND a.n=b.n-1
            WHERE h.id BETWEEN 14 AND 52 AND a.cid<>b.cid
            ORDER BY b.at,b.n"""
    events=tx.rows(q)
    latest={}
    for item in events:
        latest[item['cid'],item['lot']]=item
    offers=tx.rows("""SELECT o.lot,o.cid,count(*) AS n FROM scma_sale_offer o
                      JOIN scma_share h ON h.lot=o.lot WHERE h.id BETWEEN 14 AND 52
                      GROUP BY o.lot,o.cid""")
    lead_counts=Counter(r['lot'] for r in events)
    scheduled=tx.rows("""SELECT q.lot,q.n,q.state FROM scma_outbid q
                         JOIN scma_share h ON q.lot=h.lot WHERE h.id BETWEEN 14 AND 52""")
    counts.update(people=len({r['cid'] for r in offers}),entries=len(offers),
        offers=sum(r['n'] for r in offers),bids=sum(r['bids'] for r in rows),
        with_bids=sum(r['bids']>0 for r in rows),changes=len(events),
        switched_lots=len(lead_counts),max_changes=max(lead_counts.values(),default=0),
        previous_leaders=len({r['cid'] for r in events}),existing=dict(Counter(r['state'] for r in scheduled)),
        utc_today=sum(r['at']//86400==now//86400 for r in events),
        last_hour=sum(r['at']>now-3600 for r in events))
    return counts, latest


def _active(tx,job,now):
    if not START<=now<END or not (14<=job['id']<=52):
        return
    lot,n,cid=job['lot'],job['n'],job['cid']
    if tx.one("SELECT 1 FROM scma_outbid WHERE lot=? AND n=?",lot,n):
        return
    # If somebody regained the lead and lost again since we built the list,
    # only the new event belongs in the normal real-time queue.
    if tx.one("SELECT 1 FROM scma_sale_bid WHERE lot=? AND n>? AND cid=?",lot,n,cid):
        return
    row=mail._active_transition(tx,job,now)
    if row and row['share_id']==job['id'] and row['stop']==job['stop']:
        return row


def _summary(tx,cid,jobs,now):
    rows=[]
    for j in jobs:
        if j['cid']!=cid:
            raise ValueError('recipient')
        row=_active(tx,j,now)
        if row:
            rows.append((j,row))
    return rows


def _send(engine,db,config,cid,jobs):
    import scm_desk
    with db.tx() as tx:
        if not _summary(tx,cid,jobs,db.now()):
            return 'stale',0
    for attempt in range(3):
        try:
            to=mail._recipient(engine,cid)
            break
        except Exception:
            if attempt==2:
                return 'lookup_error',0
            time.sleep(1+attempt)
    if not to:
        return 'no_address',0
    if engine.db is not db or not scm_desk.ready(engine) or not mail.available():
        return 'paused',0
    # Claim all items in one transaction. Unknown is the durable, non-replayable
    # state if the process exits after the provider accepted this digest.
    with db.tx() as tx:
        now=db.now()
        pairs=_summary(tx,cid,jobs,now)
        if not pairs:
            return 'stale',0
        payload=scm_outbid_digest.render([r for j,r in pairs])
        seq=sorted((j['lot'],j['n']) for j,r in pairs)
        event='scm-slab78-'+hashlib.sha256(json.dumps(seq).encode()).hexdigest()
        for j,row in pairs:
            tx.do("""INSERT INTO scma_outbid(lot,n,cid,at,state,next_at,attempts,payload_tag)
                VALUES(?,?,?,?,'unknown',?,1,?)""",j['lot'],j['n'],cid,j['at'],now,event)
    _,sender,key=config
    for attempt in range(3):
        if attempt:
            time.sleep(2**attempt)
            if engine.db is not db or not scm_desk.ready(engine) or not mail.available():
                break
            with db.tx() as tx:
                now=db.now()
                if not START<=now<END or any(mail._active_transition(tx,j,now)!=r
                      or tx.one('SELECT 1 FROM scma_sale_bid WHERE lot=? AND n>? AND cid=?',
                                j['lot'],j['n'],cid) for j,r in pairs):
                    break
        result=mail._resend(sender,key,to,payload,event)
        if result!='retry':
            break
    result=result if result in ('sent','failed') else 'unknown'
    with db.tx() as tx:
        tx.do("UPDATE scma_outbid SET state=? WHERE payload_tag=? AND state='unknown'",result,event)
    return result,len(pairs)


def _run(engine):
    import scm_desk
    db=engine.db
    cfg=mail._config()
    if not cfg or cfg[0]!='resend' or not db or not START<=db.now()<END or not mail.available():
        return
    if not scm_desk.ready(engine) or not db.bid_mode or not db.live:
        return
    tag=hashlib.sha256((cfg[1]+'\0'+cfg[2]).encode()).hexdigest()
    grouped=defaultdict(list)
    with db.tx() as tx:
        check=tx.one("SELECT accepted FROM scma_sender_check WHERE channel='resend' AND config_tag=?",tag)
        if not check or not START<=check['accepted']<=db.now():
            return dict(state='sender_check')
        counts,latest=_audit(tx,db.now())
        if not counts['scope']:
            return counts
        for (cid,lot),j in latest.items():
            if j['at']<check['accepted'] and _active(tx,j,db.now()):
                grouped[cid].append(j)
    count=Counter()
    items=0
    for cid,jobs in sorted(grouped.items(),key=lambda kv:min(j['stop'] for j in kv[1])):
        if db.now()>=END:
            break
        try:
            status,n=_send(engine,db,cfg,cid,jobs)
            if status=='sent':
                items+=n
            count[status]+=1
        except Exception:
            count['error']+=1
        time.sleep(1)
    counts.update(eligible_accounts=len(grouped),eligible_items=sum(map(len,grouped.values())),
                  summary=dict(count),sent_items=items)
    with db.tx() as tx:
        current,_=_audit(tx,db.now())
        counts['final']=current
    return counts


def run(engine):
    # Private operator logs: aggregate counts only, no addresses, account IDs,
    # bid limits, individual histories, secrets or response bodies.
    try:
        stats=_run(engine)
    except Exception as exc:
        stats={'error':type(exc).__name__}
    if stats:
        print('SCM_SLAB78 '+json.dumps(stats,separators=(',',':')),flush=True)
    return stats
