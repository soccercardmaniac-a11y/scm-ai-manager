"""Exercise the auction flow on connection-local PostgreSQL tables, then roll back.

This check does not contact Sapo, call any payment service, or open a public lot.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import re
import uuid

from scm_identity import require
from scm_ledger import HOLD, Ledger, SCHEMA, Tx


class TemporaryLedger(Ledger):
    """Reuse the production SQL on a single private transaction with no commit path."""
    def __init__(self, tx):
        self._check = tx
        from scm_bank import GATEWAY
        self.gateway = GATEWAY
        self.variant = '99801'
        self.live = True
        self.t = 1700000000
        self.now = lambda: self.t

    @contextmanager
    def tx(self):
        yield self._check


def _exercise(tx):
    ledger = TemporaryLedger(tx)
    lot = 'storage-test'
    for cid in ('101', '102'):
        ledger.register(cid, ledger.now())
        ledger.register(cid, ledger.now())
    ledger.schedule(lot, 'Storage check', 'https://scmhobbystore.com/check.webp',
                    ledger.now(), ledger.now() + 240, 1000000, 10000)

    def bid(cid, version, method, name=lot):
        data = dict(op='bid', key=str(uuid.uuid4()), method=method, lot=name,
                    price=1000000 + 10000 * version, version=version)
        result = ledger.command(cid, data)
        require(result == ledger.command(cid, data), 'retry')
        return result

    for cid in ('101', '102'):
        code = bid(cid, 0, 'qr')
        stamp = datetime.fromtimestamp(ledger.now(), timezone.utc).isoformat()
        oid = '98' + cid
        order = dict(id=oid, source_name='web', customer_id=cid, note=code, cancelled_on=None,
                     closed_on=None, currency='VND', total_price=HOLD, financial_status='paid',
                     created_on=stamp, total_discounts=0, shipping_lines=[],
                     line_items=[dict(variant_id=ledger.variant, quantity=1, requires_shipping=False,
                                      sku='SCM-AUCTION-HOLD-20000', price=HOLD)])
        order.update(gateway=ledger.gateway,paid_on=stamp)
        receipt = dict(id='99'+cid, order_id=oid, amount=HOLD, currency='VND', created_on=stamp,
                       kind='sale', status='success', gateway=ledger.gateway,user_id=None,source_name='web',
                       receipt=dict(order_id=oid,bank_code='TEST',payment_type='vietqr',reference='local-'+oid))
        for _ in range(2):
            ledger.reconcile(code, oid, order, [receipt])
    bid('101', 0, 'held')
    bid('102', 1, 'held')
    bid('101', 2, 'held')
    require(ledger.snapshot('101')['wallet']['held'] == HOLD, 'single_hold')
    require(ledger.snapshot()['wallet'] is None, 'private')
    ledger.t += 241
    ledger.tick()
    ledger.tick()
    winner = ledger.snapshot('101')['lots'][0]
    require(winner['winner'] and not winner['paid'] and winner['due'] == 1000000, 'remaining')
    require(ledger.snapshot('102')['wallet']['free'] == HOLD, 'refund')
    ledger.command('102', dict(op='withdraw', amount=HOLD, key=str(uuid.uuid4())))
    wallet = ledger.snapshot('102')['wallet']
    require(wallet['free'] == 0 and wallet['wait'] == HOLD, 'withdraw')
    ledger.command('102', dict(op='revoke', reference=wallet['pending'][0]['id'], key=str(uuid.uuid4())))
    ledger.schedule('reuse', 'Storage check', 'https://scmhobbystore.com/check.webp',
                    ledger.now(), ledger.now() + 120, 1000000, 10000)
    bid('102', 0, 'wallet', 'reuse')
    require(ledger.snapshot('102')['wallet']['held'] == HOLD, 'wallet_hold')
    require(ledger.validate(), 'ledger_check')


def check(path):
    import psycopg
    from psycopg.rows import dict_row
    conn = psycopg.connect(path, row_factory=dict_row, connect_timeout=6)
    try:
        conn.execute("SET LOCAL search_path TO pg_temp")
        conn.execute("SET LOCAL statement_timeout TO '4s'")
        tx = Tx(conn, True)
        names = re.findall(r'CREATE TABLE IF NOT EXISTS (scma_\w+)\(', SCHEMA)
        require(len(names) == 10, 'schema')
        for statement in SCHEMA.split(';'):
            if statement.strip():
                tx.do(statement.replace('CREATE TABLE IF NOT EXISTS', 'CREATE TEMP TABLE'))
        for name in names:
            check = tx.one('SELECT relpersistence AS persistence FROM pg_class '
                           'WHERE relnamespace=pg_my_temp_schema() AND relname=?', name)
            require(check and check['persistence'] == 't', 'isolation')
        _exercise(tx)
    finally:
        try:
            conn.rollback()
        finally:
            conn.close()
    return True
