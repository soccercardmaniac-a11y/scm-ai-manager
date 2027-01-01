"""Read-only collection of bid and offer notices, scoped to an authenticated Sapo ID."""
import time
from datetime import datetime, timedelta, timezone

import scm_desk
import scm_offer_policy
import scm_offers
from scm_evidence import canonical_id


SCHEMA = """
CREATE INDEX IF NOT EXISTS scma_notice_placed ON scma_sale_offer(cid,at DESC,lot);
CREATE INDEX IF NOT EXISTS scma_notice_leader ON scma_sale_bid(cid,lot,n);
CREATE INDEX IF NOT EXISTS scma_notice_cancel ON scma_staff_log(subject,at) WHERE action='cancel';
CREATE INDEX IF NOT EXISTS scma_notice_inbox ON scma_buy_offer(state,updated DESC,id DESC) WHERE state='pending';
"""
LIMIT = 200
VIETNAM = timezone(timedelta(hours=7))
WINS = '/cart#scm-wins'
OFFERS = '/account#scm-offers'
INBOX = '/account#scm-offers-inbox'


def _money(value):
    return f'{value:,}₫'.replace(',', '.')


def _deadline(seconds):
    return datetime.fromtimestamp(seconds, VIETNAM).strftime('%H:%M ngày %d/%m')


def _notice(key, at, kind, title, body, target):
    return dict(key=key, at=at, kind=kind, title=title, body=body, target=target)


def _auction(row, now):
    # Match the seller's public sharing window. A cancellation has no public page.
    code = scm_desk._share_code(row, now, True)
    return '/dau-gia?page='+str(code) if code else '/dau-gia'


# Drive the joins from the customer's own placements / previous leading bids.
# A private raise has no public bid of its own. An immediate losing proxy bid
# has no leadership transition, so explain its outcome on the placement itself.
_SALE = 's.lot, i.title, i.phase, ' + scm_desk.SHARE_FIELDS
_ITEM = ' JOIN scma_item i ON i.id=s.lot LEFT JOIN scma_share h ON h.lot=s.lot '


def _bids(tx, cid, since, now):
    placed = tx.rows('SELECT '+_SALE+""", o.at, o.seq, o.version, b.cid=o.cid AS raised,
                     n.cid=o.cid AS leading, n.price
        FROM scma_sale_offer o JOIN scma_sale s ON s.lot=o.lot """+_ITEM+"""
        LEFT JOIN scma_sale_bid b ON b.lot=o.lot AND b.n=o.version
        LEFT JOIN scma_sale_bid n ON n.lot=o.lot AND n.n=o.version+1
        WHERE o.cid=? AND o.at BETWEEN ? AND ?
        ORDER BY o.at DESC,o.seq DESC,o.lot DESC LIMIT ?""", cid, since, now, LIMIT)
    for row in placed:
        title = 'Đặt giá thành công'
        body = row['title']
        if row['raised']:
            title = 'Đã nâng giá tối đa'
        elif row['leading'] == 0:
            title = 'Đã đặt giá nhưng chưa dẫn đầu'
            body += ' · Giá khi đó ' + _money(row['price'])
        key = f"bid:{row['lot']}:{row['version']:010}:0:placed:{row['seq']:010}"
        yield _notice(key, row['at'], 'bid', title, body, _auction(row, now))

    # The mail queue is optional, short-lived and can skip alerts. Derive the
    # actual loss of leadership from consecutive committed standings instead.
    overtaken = tx.rows('SELECT '+_SALE+""", b.n, n.at, n.price
        FROM scma_sale_bid b JOIN scma_sale_bid n ON n.lot=b.lot AND n.n=b.n+1
        JOIN scma_sale s ON s.lot=b.lot """+_ITEM+"""
        WHERE b.cid=? AND n.cid<>b.cid AND n.at BETWEEN ? AND ?
        ORDER BY n.at DESC,b.n DESC,b.lot DESC LIMIT ?""", cid, since, now, LIMIT)
    for row in overtaken:
        key = f"bid:{row['lot']}:{row['n']:010}:1:outbid"
        yield _notice(key, row['at'], 'bid', 'Bạn đã bị vượt giá',
                      row['title']+' · Giá mới '+_money(row['price']), _auction(row, now))


def _results(tx, cid, since, now):
    # Participation includes bidders who never led. Retain one outcome per lot
    # even when several private raises share a timestamp.
    rows = tx.rows('SELECT '+_SALE+""", s.leader=? AS won, s.price, c.at AS cancelled
        FROM (SELECT DISTINCT lot FROM scma_sale_offer WHERE cid=?) mine
        JOIN scma_sale s ON s.lot=mine.lot """+_ITEM+"""
        LEFT JOIN scma_staff_log c ON s.status='cancelled' AND c.subject=s.lot AND c.action='cancel'
        WHERE (s.status='cancelled' AND c.at BETWEEN ? AND ?)
            OR (s.status IN ('won','paid','expired') AND s.stop<=?
                AND (s.stop>=? OR (s.status='expired' AND s.leader=? AND s.deadline>=?)))
        ORDER BY CASE WHEN s.status='cancelled' THEN c.at
                      WHEN s.status='expired' AND s.leader=? THEN s.deadline
                      ELSE s.stop END DESC,s.lot DESC LIMIT ?""",
        cid, cid, since, now, now, since, cid, since, cid, LIMIT)
    for row in rows:
        prefix = 'bid:'+row['lot']+':'
        if row['sale_status'] == 'cancelled':
            yield _notice(prefix+'cancel', row['cancelled'], 'bid', 'Phiên đấu giá đã hủy',
                          row['title'], '/dau-gia')
            continue
        end, deadline = row['sale_stop'], row['sale_deadline']
        body = row['title']+' · Giá chốt '+_money(row['price'])
        if not row['won']:
            yield _notice(prefix+'lost', end, 'bid', 'Bạn không thắng phiên này',
                          body, _auction(row, now))
            continue
        if end >= since:
            if row['sale_status'] == 'won' and deadline > now:
                body += ' · Hạn thanh toán '+_deadline(deadline)
            yield _notice(prefix+'won', end, 'bid', 'Bạn đã thắng đấu giá', body, WINS)
        if row['sale_status'] == 'expired' and since <= deadline <= now:
            yield _notice(prefix+'expired', deadline, 'bid', 'Đã hết hạn thanh toán phiên thắng',
                          row['title'], WINS)


def _deposits(tx, cid, since, now):
    # Old deposit-backed sessions may still have refunds. A QR receipt and its
    # corresponding hold form one customer event, identified by the held delta.
    labels = {'Giữ cọc':'Đã giữ cọc', 'Hoàn cọc':'Đã hoàn cọc vào ví SCM',
              'Trừ cọc vào giá thắng':'Đã trừ cọc vào giá thắng'}
    rows = tx.rows("""SELECT e.name,e.at,e.lot,e.dh,l.title FROM scma_event e
        JOIN scma_lot l ON l.id=e.lot WHERE e.cid=? AND e.at BETWEEN ? AND ? AND e.dh<>0
        ORDER BY e.at DESC,e.lot DESC LIMIT ?""", cid, since, now, LIMIT)
    for row in rows:
        if row['name'] in labels:
            action = 'held' if row['dh'] > 0 else 'settled'
            yield _notice('deposit:'+row['lot']+':'+action, row['at'], 'bid', labels[row['name']],
                          row['title']+' · '+_money(abs(row['dh'])), '/dau-gia')


def _offer_body(row):
    item = row['title']+(' · '+row['option'] if row['option'] else '')
    return item+' · '+_money(row['price'])


def _offers(tx, cid, since, now):
    # Reconstruct the conversation at each revision's actual price. The order
    # feed covers Sapo order placement, payment and cancellation independently.
    labels = {
        'create': 'Đã gửi đề nghị trả giá',
        'withdraw': 'Bạn đã rút đề nghị',
        'attach': 'Mã ưu đãi đã sẵn sàng',
        'issue_manual': 'Shop đang chuẩn bị mã ưu đãi',
        'issue_review': 'Shop đang kiểm tra mã ưu đãi',
        'review': 'Shop đang kiểm tra giao dịch',
    }
    events = tx.rows("""SELECT o.id,o.title,o.option,o.expires,e.rev,e.action,e.at,e.price,
                          e.actor=o.cid AS mine
        FROM scma_buy_offer o JOIN scma_buy_event e ON e.offer=o.id
        WHERE o.cid=? AND o.updated>=? AND e.at BETWEEN ? AND ?
          AND e.action NOT IN ('ordered','paid','cancelled','issue_ready')
          AND NOT (e.action='issue_review' AND COALESCE(o.issue,'')='ready')
        ORDER BY e.at DESC,e.rev DESC,o.id DESC LIMIT ?""", cid, since, since, now, LIMIT)
    for row in events:
        action, mine = row['action'], row['mine']
        title = labels.get(action)
        body = _offer_body(row)
        if action == 'counter':
            title = 'Bạn đã đề xuất giá mới' if mine else 'Shop đề xuất giá mới'
        elif action == 'accept':
            title = 'Bạn đã chấp nhận giá của shop' if mine else 'Shop đã chấp nhận đề nghị'
            body += ' · Hạn thanh toán '+_deadline(row['expires'])
        elif action == 'decline':
            title = 'Bạn đã từ chối giá của shop' if mine else 'Shop đã từ chối đề nghị'
        if title:
            yield _notice(f"offer:{row['id']}:{row['rev']:010}", row['at'], 'offer', title, body, OFFERS)

    # Expiration is lazy in the offer API and does not append a buy_event.
    # Use its original deadline both before and after that API runs.
    expired = tx.rows("""SELECT id,title,option,price,expires,agreed FROM scma_buy_offer
        WHERE cid=? AND state IN ('pending','counter','accepted','expired')
          AND expires BETWEEN ? AND ? ORDER BY expires DESC,id DESC LIMIT ?""", cid, since, now, LIMIT)
    for row in expired:
        title = 'Mức giá đã chốt hết hiệu lực' if row['agreed'] else 'Đề nghị trả giá đã hết hạn'
        yield _notice('offer:'+row['id']+':expired', row['expires'], 'offer', title, _offer_body(row), OFFERS)


def _incoming(tx, cid, since, now, owner):
    # Never cache reviewer messages. Current grants, product ownership, stage
    # and variant mapping must still match the real inbox at every read.
    if owner is True:
        scope, args = 'o.cid<>?', (cid,)
    elif scm_offer_policy.may_review(tx, cid):
        scope, args = scm_offers._REVIEW_SCOPE, (cid, cid)
    else:
        return
    rows = tx.rows("""SELECT o.id,o.rev,o.title,o.option,o.price,o.updated FROM scma_buy_offer o
        WHERE o.state='pending' AND o.side='buyer' AND o.expires>? AND o.updated BETWEEN ? AND ?
          AND """+scope+""" ORDER BY o.updated DESC,o.id DESC LIMIT ?""", now, since, now, *args, LIMIT)
    for row in rows:
        title = 'Có đề nghị trả giá mới' if row['rev'] == 1 else 'Khách đề xuất giá mới'
        yield _notice(f"inbox:{row['id']}:{row['rev']:010}", row['updated'], 'offer', title,
                      _offer_body(row), INBOX)


def collect(tx, customer_id, since, now=None, *, owner=False):
    """Read within the caller's transaction. Only server-verified roles may set owner."""
    cid = canonical_id(customer_id)
    if not cid:
        return []
    if now is None:
        now = int(time.time())
    events = []
    for source in (_bids, _results, _deposits, _offers):
        events.extend(source(tx, cid, since, now))
    events.extend(_incoming(tx, cid, since, now, owner))
    return sorted(events, key=lambda row: (row['at'], row['key']), reverse=True)[:LIMIT]
