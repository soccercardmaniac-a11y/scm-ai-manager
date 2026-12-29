"""Intake preferences. Existing negotiations keep their original deadlines."""
from contextlib import closing
import sqlite3
from pathlib import Path

from scm_evidence import canonical_id
from scm_identity import require

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_buy_preference(
  rev INTEGER PRIMARY KEY, scope TEXT NOT NULL CHECK(scope IN ('shop','seller','product')),
  reference TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
  actor TEXT NOT NULL, changed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS scma_buy_pref_latest ON scma_buy_preference(scope,reference,rev DESC);
"""


def _pref(tx,scope,ref):
    r=tx.one("""SELECT rev,enabled FROM scma_buy_preference
                WHERE scope=? AND reference=? ORDER BY rev DESC LIMIT 1""",scope,ref)
    return (bool(r['enabled']),r['rev']) if r else (True,0)


def revision(tx):
    return tx.one('SELECT coalesce(max(rev),0) AS n FROM scma_buy_preference')['n']


def enabled(tx,pid):
    return _pref(tx,'product',pid)[0]


def version(tx,pid):
    return _pref(tx,'product',pid)[1]


def seller_enabled(tx,cid):
    return _pref(tx,'seller',cid)[0]


def seller_version(tx,cid):
    return _pref(tx,'seller',cid)[1]


def shop_enabled(tx):
    return _pref(tx,'shop','all')[0]


def _set(tx,scope,ref,value,actor,now):
    require(type(value) is bool and canonical_id(actor) and type(now) is int)
    if _pref(tx,scope,ref)[0]!=value:
        tx.do("""INSERT INTO scma_buy_preference(scope,reference,enabled,actor,changed)
                 VALUES(?,?,?,?,?)""",scope,ref,int(value),actor,now)


def set_product(tx,pid,enabled,actor,now):
    require(canonical_id(pid))
    _set(tx,'product',str(pid),enabled,actor,now)


def set_seller(tx,cid,enabled,actor,now):
    require(canonical_id(cid))
    _set(tx,'seller',str(cid),enabled,actor,now)


def set_shop(tx,enabled,actor,now):
    _set(tx,'shop','all',enabled,actor,now)


# The public page already has product and variant visibility from Liquid.
# Return only the combined intake flag, never a partner identifier or reason.
_ALLOWED = """
WITH owner AS (
 SELECT p.cid,p.stage,a.active FROM scma_partner_product p
 LEFT JOIN scma_partner a ON a.cid=p.cid WHERE p.pid=?
)
SELECT coalesce((SELECT enabled FROM scma_buy_preference WHERE scope='shop'
                 AND reference='all' ORDER BY rev DESC LIMIT 1),1)
   AND coalesce((SELECT enabled FROM scma_buy_preference WHERE scope='product'
                 AND reference=? ORDER BY rev DESC LIMIT 1),1)
   AND coalesce((SELECT enabled FROM scma_buy_preference WHERE scope='seller'
                 AND reference=(SELECT cid FROM owner) ORDER BY rev DESC LIMIT 1),1)
   AND NOT EXISTS (SELECT 1 FROM scma_retail_hidden WHERE pid=?)
   AND NOT EXISTS (SELECT 1 FROM owner WHERE stage<>'published' OR active IS NOT 1) AS ok
"""


def accepting(tx,pid):
    return bool(tx.one(_ALLOWED,pid,pid,pid)['ok'])


def availability(db,pid):
    # Avoid the ledger's BEGIN IMMEDIATE write lock on public product views.
    path=Path(db.path).resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(path,uri=True,timeout=1)) as conn:
        return bool(conn.execute(_ALLOWED,(pid,pid,pid)).fetchone()[0])
