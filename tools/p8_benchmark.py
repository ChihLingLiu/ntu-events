"""Compare candidate indexes on independent in-memory copies of one SQLite snapshot."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # 專案根目錄，供 import db、api 等模組
import argparse
from contextlib import closing
from datetime import datetime, timedelta
import os
from pathlib import Path
import platform
import sqlite3
import statistics
import time

import api
import db
from p7_analysis import CAPACITY_BY_CATEGORY


HISTORY = """
SELECT r.registration_id, r.event_id, e.title, r.status, r.registered_at
FROM registration r JOIN event e USING(event_id)
WHERE r.user_id=? ORDER BY r.registered_at DESC, r.registration_id DESC LIMIT 30
"""

SEARCH = """
SELECT e.event_id, e.title, e.start_time
FROM event_category ec JOIN event e USING(event_id)
WHERE ec.category_id=? AND e.status='Published' AND e.start_time >= ? AND e.start_time < ?
ORDER BY e.start_time, e.event_id LIMIT 30
"""


def snapshot(source):
    copy = sqlite3.connect(":memory:")
    try:
        source.backup(copy)
    except BaseException:
        copy.close()
        raise
    return copy


def measure(conn, sql, bindings, runs):
    def batch():
        return [conn.execute(sql, params).fetchall() for params in bindings]

    plan = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, bindings[0])]
    answers = batch()
    samples = []
    for _ in range(runs):
        start = time.perf_counter()
        batch()
        samples.append((time.perf_counter() - start) * 1000)
    return answers, plan, samples


def allocated_bytes(conn):
    pages = conn.execute("PRAGMA page_count").fetchone()[0]
    free = conn.execute("PRAGMA freelist_count").fetchone()[0]
    page_size = conn.execute("PRAGMA page_size").fetchone()[0]
    return (pages - free) * page_size


def experiment(source, name, sql, bindings, ddl, runs):
    print(f"\n{name} | {len(bindings)} 次查詢／每輪")
    print(f"  代表參數 {bindings[0]}")
    print(f"  索引 DDL {ddl}")
    with closing(snapshot(source)) as baseline, closing(snapshot(source)) as indexed:
        indexed.execute(ddl)
        for conn in (baseline, indexed):
            conn.execute("ANALYZE")
        before, plan_before, times_before = measure(baseline, sql, bindings, runs)
        after, plan_after, times_after = measure(indexed, sql, bindings, runs)
        if before != after:
            raise RuntimeError(f"{name} 查詢結果不一致")
        for label, plan, samples in (("原版", plan_before, times_before), ("加索引", plan_after, times_after)):
            print(f"  {label}中位數 {statistics.median(samples):.3f} ms"
                  f"（範圍 {min(samples):.3f}–{max(samples):.3f} ms）")
            print(f"  {label}執行計畫")
            for step in plan:
                print(f"    {step}")
        difference = allocated_bytes(indexed) - allocated_bytes(baseline)
        print(f"  中位數比（加索引／原版）{statistics.median(times_after)/statistics.median(times_before):.3f}")
        print(f"  已用資料庫頁面差 {difference:+,} bytes；結果一致（{sum(map(len, before))} 列）")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=9, help="每個方案的計時輪數")
    parser.add_argument("--as-of", type=datetime.fromisoformat, default=None,
                        help="固定分析基準時間，格式 YYYY-MM-DDTHH:MM:SS（臺北時間）")
    args = parser.parse_args()
    if args.runs < 1 or (args.as_of and args.as_of.tzinfo):
        parser.error("輪數須為正整數；基準時間須為不含時區的臺北時間")
    current = args.as_of or api.now()
    start = current - timedelta(days=365)
    future = current + timedelta(days=31)
    data = Path(os.environ.get("NTU_DATA_DIR", db.ROOT / "data"))
    path = data / "events.sqlite3"
    if not path.is_file():
        parser.error("找不到 events.sqlite3，請先用相同 NTU_DATA_DIR 初始化展示或測試資料")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as live, closing(snapshot(live)) as source:
        users = source.execute("""SELECT user_id FROM registration GROUP BY user_id
            ORDER BY COUNT(*) DESC, user_id LIMIT 100""").fetchall()
        categories = source.execute("SELECT category_id FROM category WHERE is_active=1 ORDER BY category_id").fetchall()
        if not users or not categories:
            parser.error("測試資料須包含報名紀錄及啟用中的活動分類")
        print(f"{platform.platform()} | Python {platform.python_version()} | SQLite {sqlite3.sqlite_version}")
        print(f"暖機 1 輪，計時 {args.runs} 輪；臺北時間 {api.stamp(current)}")
        for table in ("event", "event_category", "registration"):
            print(f"{table}: {source.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:,} 筆")
        experiment(source, "E1 報名歷史", HISTORY, users,
                   "CREATE INDEX p8_history ON registration(user_id,registered_at DESC,registration_id DESC)",
                   args.runs)
        experiment(source, "E2 分類活動搜尋", SEARCH,
                   [(cid, api.stamp(start), api.stamp(future)) for (cid,) in categories],
                   "CREATE INDEX p8_public_event_time ON event(start_time,event_id) WHERE status='Published'",
                   args.runs)
        experiment(source, "E3 分類名額使用率（P7 A2）", CAPACITY_BY_CATEGORY,
                   [{"start": api.stamp(start), "now": api.stamp(current)}],
                   "CREATE INDEX p8_confirmed_event ON registration(event_id) WHERE status='Confirmed'",
                   args.runs)


if __name__ == "__main__":
    main()
