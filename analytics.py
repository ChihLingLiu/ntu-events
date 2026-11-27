"""Campus activity behaviour log, stored in a separate persistent key/value database."""
import hashlib
import dbm
import dbm.dumb
import json
import os
import random
import threading
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Explicit selection keeps analytics independent of SQLite, even on Python
# versions where dbm.open defaults to the SQLite-backed dbm implementation.
try:
    from dbm import gnu as kv
except ImportError:
    from dbm import dumb as kv

try:
    import fcntl
except ImportError:
    fcntl = None

TAIPEI = timezone(timedelta(hours=8))
_mutex = threading.RLock()


@contextmanager
def _database():
    directory = Path(os.environ.get("NTU_DATA_DIR", Path(__file__).parent / "data"))
    directory.mkdir(parents=True, exist_ok=True)
    # GDBM permits one writer. Each request opens and closes the file within
    # the same critical section. flock also coordinates backup/CLI on Unix.
    with _mutex, (directory / "behavior.lock").open("a+b") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        path = str(directory / "behavior")
        # A previously created dumb store must keep using its .dir/.dat pair
        # when an interpreter with the optional GNU extension is used later.
        kind = dbm.whichdb(path)
        if kind not in (None, "dbm.gnu", "dbm.dumb"):
            raise RuntimeError("無法辨識行為資料庫格式，請從備份還原")
        if kind == "dbm.gnu" and kv is dbm.dumb:
            raise RuntimeError("此 Python 缺少既有資料所使用的 GDBM，請以可攜備份還原")
        engine = dbm.dumb if kind == "dbm.dumb" else kv
        with engine.open(path, "c") as db:
            yield db


def _visitor_key(visitor):
    return hashlib.sha256(visitor.encode("utf-8")).hexdigest()


def _put(db, kind, value, visitor, at):
    key = f"log/{at.isoformat(timespec='seconds')}/{uuid.uuid4().hex}"
    db[key.encode()] = json.dumps([kind, value, _visitor_key(visitor)], ensure_ascii=False).encode()


def record_view(event_id, visitor):
    if visitor:
        with _database() as db:
            _put(db, "view", int(event_id), visitor, datetime.now(TAIPEI))


def record_search(query, visitor):
    term = " ".join(str(query).split())[:120]
    if term and visitor:
        with _database() as db:
            _put(db, "search", term, visitor, datetime.now(TAIPEI))


def init_analytics(event_ids):
    """Populate the first-run teaching dataset once, preserving subsequent use."""
    with _database() as db:
        if b"seed/version" in db:
            return
        rng = random.Random(11507)
        now = datetime.now(TAIPEI)
        ids = list(event_ids)
        if ids:
            for i in range(840):
                at = now - timedelta(minutes=rng.randrange(1, 14 * 1440))
                visitor = f"demo/{rng.randrange(90)}"
                if i % 4:
                    _put(db, "view", rng.choice(ids), visitor, at)
                else:
                    _put(db, "search", rng.choice(("講座", "音樂", "工作坊", "職涯", "運動")), visitor, at)
        db[b"seed/version"] = b"1"


def _recent(days):
    # Days are calendar days in Taipei, including today.
    today = datetime.now(TAIPEI).date()
    first = today - timedelta(days=days - 1)
    prefix = f"log/{first}".encode()
    with _database() as db:
        rows = [(k[4:14].decode(), *json.loads(db[k])) for k in db.keys()
                if k.startswith(b"log/") and k >= prefix]
    return first, rows


def unique_views(days=7):
    visitors = {}
    for _, kind, event_id, person in _recent(days)[1]:
        if kind == "view":
            visitors.setdefault(event_id, set()).add(person)
    return {event: len(people) for event, people in visitors.items()}


view_counts = unique_views


def analytics_summary(days=7):
    first, rows = _recent(days)
    visitors = set()
    views = Counter()
    searches = Counter()
    terms = Counter()
    for date, kind, value, person in rows:
        visitors.add(person)
        if kind == "view":
            views[date] += 1
        elif kind == "search":
            searches[date] += 1
            terms[value] += 1
    daily = []
    for i in range(days):
        date = str(first + timedelta(days=i))
        daily.append({"date": date, "views": views[date], "searches": searches[date]})
    return {"days": days, "unique_visitors": len(visitors), "views": sum(views.values()),
            "searches": sum(searches.values()), "daily": daily,
            "top_searches": [{"query": term, "count": n} for term, n in terms.most_common(10)]}


def search_terms(days=30):
    return [{"term": row["query"], "count": row["count"]} for row in analytics_summary(days)["top_searches"]]


def export_log():
    with _database() as db:
        return {key.decode(): db[key].decode() for key in db.keys()}


def import_log(rows):
    with _database() as db:
        if db.keys():
            raise ValueError("目標行為資料庫已有資料")
        for key, value in rows.items():
            db[key.encode()] = value.encode()
