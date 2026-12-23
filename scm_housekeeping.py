"""Run a bounded media sweep on the existing single disk worker, outside requests."""
from pathlib import Path
import time

MIB = 1 << 20
DAY = 24 * 3600
CHECK = 300


def eligible(engine, db):
    return (db is not None and engine.db is db and not db.pg and db.bid_mode
            and engine.info.get('audit')=='balanced' and engine.info.get('backup')=='verified')


def poll(engine, db, previous):
    import scm_retention
    if not eligible(engine,db):
        return dict(previous, state='paused')
    now=db.now()
    space=scm_retention.usage(db)
    critical=space['freeBytes'] < max(128*MIB,Path(db.path).stat().st_size*3 + 48*MIB)
    level='critical' if critical else 'warning' if space['pressure'] else 'ok'
    current=dict(previous,freeMiB=space['freeBytes']//MIB,totalMiB=space['totalBytes']//MIB,
                 level=level,checkedAt=now)
    # A new high-water mark triggers work at the next inexpensive capacity check.
    elevated=(level!='ok' and previous.get('level')=='ok') or (critical and previous.get('level')!='critical')
    if previous.get("state")=="ready" and not elevated and previous.get('nextRun',0)>now:
        return current
    if not eligible(engine,db):
        return dict(current,state='paused')
    result=scm_retention.run(db)
    left=result['freeBytes']
    critical=left < max(128*MIB,Path(db.path).stat().st_size*3 + 48*MIB)
    interval=1800 if critical else 21600 if result['pressure'] else DAY
    if result['more']:
        interval=CHECK
    current.update(state='ready',lastRun=now,nextRun=now+interval,mediaMiB=round(result['mediaBytes']/MIB,1),
                   removedFiles=result['removedFiles'],hiddenLots=result['hiddenLots'],
                   reclaimedKiB=result['reclaimedBytes']//1024,freeMiB=left//MIB,
                   level='critical' if critical else 'warning' if result['pressure'] else 'ok')
    return current


def worker(engine):
    # No file writes, asset keys, or account identifiers in the public health report.
    db=engine.db
    report={}
    while engine.db is db and db is not None:
        try:
            report=poll(engine,db,report)
        except Exception:
            # Do not stop the auction scheduler or its backup worker on a sweep error.
            report=dict(report,state='review',nextRun=0)
        engine.info['housekeeping']=report
        time.sleep(CHECK)
