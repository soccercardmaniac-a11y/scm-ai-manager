"""Check timing and upload protection on a temporary local disk."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import scm_housekeeping as h
from scm_desk import store_photo
from scm_identity import Stop


class Schedule(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'ledger'
        self.path.write_bytes(b'test')
        self.clock = 100000
        self.db = SimpleNamespace(path=str(self.path), pg=False, bid_mode=True, now=lambda: self.clock)
        self.engine = SimpleNamespace(db=self.db, info=dict(audit='balanced', backup='verified'))
        self.space = dict(freeBytes=800*h.MIB, totalBytes=1024*h.MIB, pressure=False,
                          mediaBytes=100*h.MIB, more=False, removedFiles=1, hiddenLots=1, reclaimedBytes=2048)
        for method in ('usage','run'):
            mock = patch('scm_retention.'+method, return_value=self.space)
            setattr(self,'mock_'+method,mock.start())
            self.addCleanup(mock.stop)

    def test_daily_and_escalation(self):
        s = h.poll(self.engine,self.db,{})
        self.assertEqual((s['level'],s['nextRun'],s['reclaimedKiB']),('ok',self.clock+86400,2))
        self.clock += h.CHECK
        h.poll(self.engine,self.db,s)
        self.mock_run.assert_called_once()
        self.space.update(freeBytes=220*h.MIB,pressure=True)
        s = h.poll(self.engine,self.db,s)
        self.assertEqual((s['level'],s['nextRun']),('warning',self.clock+21600))
        self.space.update(freeBytes=100*h.MIB)
        s = h.poll(self.engine,self.db,s)
        self.assertEqual((s['level'],s['nextRun']),('critical',self.clock+1800))
        self.clock += 1800
        self.space.update(more=True)
        self.assertEqual(h.poll(self.engine,self.db,s)['nextRun'],self.clock+300)

    def test_blocked_during_backup_or_audit_failure(self):
        for key in ['audit','backup']:
            with patch.dict(self.engine.info,{key:'review'}):
                self.assertEqual(h.poll(self.engine,self.db,{})['state'],'paused')
        self.mock_run.assert_not_called()

    def test_preserve_database_reserve(self):
        root = self.path.parent
        key = store_photo(self.db,b'existing',temporary_root=root)
        with patch('scm_desk.shutil.disk_usage',return_value=SimpleNamespace(free=127*h.MIB)):
            self.assertEqual(store_photo(self.db,b'existing',temporary_root=root),key)
            with self.assertRaises(Stop):
                store_photo(self.db,b'new',temporary_root=root)
        self.assertEqual(len(list(root.glob('*.jpg'))),1)
