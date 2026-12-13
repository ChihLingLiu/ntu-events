"""Measure the event-detail availability query on a disposable in-memory copy."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # 專案根目錄，供 import db、api 等模組
import sqlite3
import statistics
import time
from contextlib import closing

import db

QUERY = "SELECT count(*) FROM registration WHERE event_id=? AND status='Confirmed'"


def measure(conn, ids):
    plan = conn.execute("EXPLAIN QUERY PLAN " + QUERY, (ids[0],)).fetchall()
    totals = []
    times = []
    for run in range(8):
        start = time.perf_counter()
        result = [conn.execute(QUERY, (event_id,)).fetchone()[0] for event_id in ids]
        if run:
            times.append(1000 * (time.perf_counter() - start))
        totals = result
    print(plan[0][3], f"｜{len(ids)} 次查詢中位數 {statistics.median(times):.3f} ms")
    return totals


if __name__ == "__main__":
    db.init_db()
    with closing(db.connect()) as source, closing(sqlite3.connect(":memory:", cached_statements=0)) as experiment:
        source.backup(experiment)
        ids = [r[0] for r in experiment.execute("SELECT DISTINCT event_id FROM registration ORDER BY event_id LIMIT 100")]
        print("報名紀錄", experiment.execute("SELECT count(*) FROM registration").fetchone()[0], "筆")
        experiment.execute("DROP INDEX ix_reg_event_status")
        baseline = measure(experiment, ids)
        experiment.execute("CREATE INDEX ix_reg_event_status ON registration(event_id,status)")
        indexed = measure(experiment, ids)
        if indexed != baseline:
            raise RuntimeError("兩次查詢結果不一致")
        # Compare equivalent aggregation strategies on the same snapshot.
        queries = {
            'correlated': "SELECT e.event_id,(SELECT count(*) FROM registration r WHERE r.event_id=e.event_id AND r.status='Confirmed') FROM event e ORDER BY e.event_id",
            'preaggregate': "WITH counts AS (SELECT event_id,count(*) n FROM registration WHERE status='Confirmed' GROUP BY event_id) SELECT e.event_id,coalesce(c.n,0) FROM event e LEFT JOIN counts c USING(event_id) ORDER BY e.event_id",
        }
        answers=[]
        for name,sql in queries.items():
            samples=[]
            for run in range(8):
                start=time.perf_counter(); result=experiment.execute(sql).fetchall()
                if run:samples.append((time.perf_counter()-start)*1000)
            answers.append(result)
            print(name, f'{statistics.median(samples):.3f} ms', experiment.execute('EXPLAIN QUERY PLAN '+sql).fetchall())
        assert answers[0]==answers[1]
