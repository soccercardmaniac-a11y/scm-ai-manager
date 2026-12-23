"""Public auction categories, independent of existing sale or ledger rows."""
import re
import unicodedata
from scm_identity import require


SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_category(
    lot TEXT PRIMARY KEY REFERENCES scma_item(id),
    category TEXT NOT NULL CHECK(category IN ('box','pack','single','supplies','other'))
);
"""
KINDS = ('box','pack','single','supplies','other')
# Applies only to imported/older listings and the editor's automatic setting.
# Match complete words in the title, never claims in a description or a seller's ID.
PATTERNS = (
    ('supplies', r'phu kien|supplies|top ?loaders?|sleeves?|binders?|one touch|magnetic holder|card saver|tui dung the|hop dung the'),
    ('single', r'the le|single(?: cards?)?|slabs?|graded|psa|bgs|sgc'),
    ('box', r'box(?:es)?|hop|hobby box|blaster|mega box'),
    ('pack', r'packs?|goi|booster'),
    ('single', r'the|cards?'),
)


def infer(title):
    plain = unicodedata.normalize('NFKD',title.lower().replace('đ','d'))
    text = ' '.join(re.findall('[a-z0-9]+',''.join(s for s in plain if not unicodedata.combining(s))))
    return next((k for k,p in PATTERNS if re.search(r'\b(?:'+p+r')\b',text)), 'other')


def store(tx, lot, value):
    if value=='auto':
        tx.do('DELETE FROM scma_category WHERE lot=?',lot)
        return
    require(isinstance(value,str) and value in KINDS, 'invalid', 400)
    tx.do("""INSERT INTO scma_category(lot,category) VALUES(?,?)
             ON CONFLICT(lot) DO UPDATE SET category=excluded.category""",lot,value)


def copy_from(tx, old_id, new_id):
    tx.do('INSERT INTO scma_category(lot,category) SELECT ?,category FROM scma_category WHERE lot=?',
          new_id,old_id)
