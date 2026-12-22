"""Local SQLite backups. Never create a new wallet over a missing established ledger."""
from contextlib import closing, contextmanager
from pathlib import Path
import os
import shutil
import sqlite3
import tempfile
import time

from scm_identity import require

DIR = 'scm-ledger-backups'


def mounted(root):
    if os.path.ismount(root):
        return True
    try:
        with open('/proc/self/mountinfo') as mounts:
            return any(line.split()[4] == root for line in mounts)
    except (OSError, IndexError):
        return False


def check_existing(path):
    file = Path(path)
    previous = (file.parent / DIR / 'initialized').exists()
    if previous:
        require(file.is_file() and file.stat().st_size > 0, 'missing_ledger')
    require(not file.is_symlink(), 'storage')
    if file.exists():
        os.chmod(file, 0o600)
        if file.stat().st_size:
            with closing(sqlite3.connect(file.as_uri()+'?mode=ro', uri=True, timeout=8)) as db:
                require(db.execute('PRAGMA quick_check').fetchone()==('ok',), 'storage')
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                require({'scma_member','scma_lot','scma_hold','scma_bid','scma_event','scma_intent',
                         'scma_withdrawal','scma_command'} <= tables, 'missing_tables')
                return True
    return False


def verify_copy(file):
    from scm_ledger import Ledger, Tx
    with closing(sqlite3.connect(file.as_uri()+'?mode=ro', uri=True, timeout=8)) as db:
        require(db.execute('PRAGMA quick_check').fetchone()==('ok',), 'backup_corrupt')
        require(db.execute('PRAGMA foreign_key_check').fetchone() is None, 'backup_reference')
        db.row_factory=sqlite3.Row

        class ReadOnly(Ledger):
            def __init__(self):
                pass
            @contextmanager
            def tx(self):
                yield Tx(db, False)

        require(ReadOnly().validate(), 'backup_unbalanced')


def backup(path, restore=False):
    file = Path(path)
    root = file.parent / DIR
    require(not root.is_symlink(), 'storage')
    root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    os.chmod(file, 0o600)
    require(shutil.disk_usage(root).free > file.stat().st_size*(2 if restore else 1) + 32*1024**2, 'capacity')
    stamp = time.time_ns()
    target = root / ('snapshot-%020d.sqlite3' % stamp)
    with tempfile.TemporaryDirectory(dir=root, prefix='staging-') as stage:
        copy = Path(stage) / 'current.db'
        with closing(sqlite3.connect(file.as_uri()+'?mode=ro', uri=True, timeout=8)) as src:
            with closing(sqlite3.connect(copy)) as dest:
                src.backup(dest, pages=128, sleep=0.05)
        os.chmod(copy, 0o600)
        verify_copy(copy)
        if restore:
            restored = Path(stage) / 'restored.db'
            with closing(sqlite3.connect(copy.as_uri()+'?mode=ro', uri=True)) as src:
                with closing(sqlite3.connect(restored)) as dest:
                    src.backup(dest)
            verify_copy(restored)
        os.replace(copy, target)
    (root / 'initialized').touch(mode=0o600, exist_ok=True)
    folder = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)
    # Keep the newest three plus at most one per prior day for three days.
    days = set()
    for i, older in enumerate(sorted(root.glob('snapshot-*.sqlite3'), reverse=True)):
        if not older.stem[9:].isdecimal():
            continue
        day = int(older.stem[9:]) // 86_400_000_000_000
        if i < 3 or (day not in days and len(days) < 4):
            days.add(day)
        else:
            older.unlink()
    return target


def isolated_test():
    from scm_pgcheck import _exercise
    from scm_ledger import SCHEMA, Tx
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(SCHEMA)
        db.execute('BEGIN IMMEDIATE')
        try:
            _exercise(Tx(db, False))
        finally:
            db.rollback()
        require(db.execute('SELECT count(*) FROM scma_member').fetchone()[0] == 0, 'rollback')
    return True
