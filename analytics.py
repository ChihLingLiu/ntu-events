"""Campus activity behaviour log, stored in a separate persistent key/value database."""
import hashlib
import dbm
import dbm.dumb
import json
import os
import random
import re
import threading
import uuid
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from settings import RANKING_DAYS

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
_DAY_INDEX_VERSION = b"index/day-version"
_DAY_PREFIX = b"index/day/"


def _day_key(at):
    return _DAY_PREFIX + at.astimezone(TAIPEI).date().isoformat().encode()


def _bucket(db, day):
    try:
        keys = json.loads(db.get(day, b"[]"))
        if not isinstance(keys, list) or any(not isinstance(key, str) or not key.startswith("log/") for key in keys):
            raise ValueError
        return keys
    except (ValueError, TypeError) as exc:
        raise ValueError("行為日期索引損壞，請檢查備份") from exc


@contextmanager
def _database(create=True, directory=None):
    directory = Path(directory if directory is not None else os.environ.get("NTU_DATA_DIR", Path(__file__).parent / "data"))
    if not create and dbm.whichdb(str(directory / "behavior")) is None:
        raise ValueError("行為資料庫不存在，請初始化或從完整備份還原")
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
        with engine.open(path, "c" if create else "w") as db:
            yield db


def visitor_key(visitor):
    return hashlib.sha256(visitor.encode("utf-8")).hexdigest()


def log_entry(kind, value, visitor, at, record_id):
    key = f"log/{at.isoformat(timespec='seconds')}/{record_id}"
    payload = json.dumps([kind, value, visitor_key(visitor)], ensure_ascii=False).encode()
    return key, payload


def _put(db, kind, value, visitor, at):
    key, payload = log_entry(kind, value, visitor, at, uuid.uuid4().hex)
    if db.get(_DAY_INDEX_VERSION) != b"1":
        db[key.encode()] = payload
        return
    day = _day_key(at)
    keys = _bucket(db, day)
    # Flush the invalidation before writing source data. A later reader can
    # rebuild if the process stops before both the log and bucket are durable.
    del db[_DAY_INDEX_VERSION]
    db.sync()
    db[key.encode()] = payload
    keys.append(key)
    db[day] = json.dumps(keys).encode()
    db.sync()
    db[_DAY_INDEX_VERSION] = b"1"


def record_view(event_id, visitor):
    if visitor:
        with _database(create=False) as db:
            _put(db, "view", int(event_id), visitor, datetime.now(TAIPEI))


def record_search(query, visitor):
    term = " ".join(str(query).split())[:120]
    if term and visitor:
        with _database(create=False) as db:
            _put(db, "search", term, visitor, datetime.now(TAIPEI))


def init_analytics(event_ids, allow_create=False, user_ids=()):
    """Populate the first-run teaching dataset once, preserving subsequent use."""
    with _database(create=allow_create) as db:
        if db.get(b"seed/version") == b"1":
            return
        if not allow_create or db.keys():
            raise ValueError("行為資料庫版本標記缺失或不支援，請從完整備份還原")
        rng = random.Random(11507)
        now = datetime.now(TAIPEI)
        ids = list(event_ids)
        users = list(user_ids)
        if ids:
            for i in range(840):
                at = now - timedelta(minutes=rng.randrange(1, 14 * 1440))
                visitor = f"u:{rng.choice(users)}" if users else f"demo/{rng.randrange(90)}"
                if i % 4:
                    _put(db, "view", rng.choice(ids), visitor, at)
                else:
                    _put(db, "search", rng.choice(("講座", "音樂", "工作坊", "職涯", "運動")), visitor, at)
        db[b"seed/version"] = b"1"


def window(days=RANKING_DAYS, at=None, *, rolling=False):
    if type(days) is not int or not 1 <= days <= 365:
        raise ValueError("天數須為 1–365")
    end = at or datetime.now(TAIPEI)
    first = (end - timedelta(days=days) if rolling else
             (end - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0))
    return first, end


def decode_record(key, raw):
    """Validate the existing portable log format without dropping bad records."""
    try:
        if not isinstance(key, str) or not isinstance(raw, str):
            raise ValueError
        parts = key.split("/")
        if len(parts) != 3 or parts[0] != "log" or not re.fullmatch(r"[0-9a-f]{32}", parts[2]):
            raise ValueError
        recorded = datetime.fromisoformat(parts[1])
        if recorded.tzinfo is None or recorded.utcoffset() is None:
            raise ValueError
        payload = json.loads(raw)
        if not isinstance(payload, list) or len(payload) != 3:
            raise ValueError
        kind, value, person = payload
        if not isinstance(person, str) or not re.fullmatch(r"[0-9a-f]{64}", person):
            raise ValueError
        if kind == "view":
            if type(value) is not int or not 1 <= value <= 2**63-1:
                raise ValueError
        elif kind == "search":
            if not isinstance(value, str) or not value.strip() or len(value) > 120:
                raise ValueError
        else:
            raise ValueError
        return recorded, kind, value, person
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("行為紀錄格式損壞，請檢查備份；未刪除原紀錄") from exc


def validate_log(rows):
    """Validate a complete archive before opening any destination store."""
    if not isinstance(rows, dict) or rows.get("seed/version") != "1":
        raise ValueError("行為備份缺少支援的版本標記")
    for key, raw in rows.items():
        if key != "seed/version":
            decode_record(key, raw)


def _ensure_day_index(db):
    if db.get(_DAY_INDEX_VERSION) == b"1":
        return
    buckets = defaultdict(list)
    for key in db.keys():
        if key == b"seed/version" or key.startswith(_DAY_PREFIX) or key == _DAY_INDEX_VERSION:
            continue
        recorded, *_ = decode_record(key.decode(), db[key].decode())
        buckets[_day_key(recorded)].append(key.decode())
    for key in db.keys():
        if key.startswith(_DAY_PREFIX):
            del db[key]
    for day, keys in buckets.items():
        db[day] = json.dumps(sorted(keys)).encode()
    db.sync()
    db[_DAY_INDEX_VERSION] = b"1"


def _recent(days, at=None, *, rolling=False):
    first, end = window(days, at, rolling=rolling)
    first_day = first.astimezone(TAIPEI).date()
    last_day = end.astimezone(TAIPEI).date()
    with _database(create=False) as db:
        if db.get(b"seed/version") != b"1":
            raise ValueError("行為資料庫版本標記缺失或不支援，請從完整備份還原")
        _ensure_day_index(db)
        rows = []
        for offset in range((last_day - first_day).days + 1):
            day = first_day + timedelta(days=offset)
            for key in _bucket(db, _DAY_PREFIX + day.isoformat().encode()):
                raw = db.get(key.encode())
                if raw is None:
                    raise ValueError("行為日期索引指向缺失紀錄")
                recorded, kind, value, person = decode_record(key, raw.decode())
                if recorded.astimezone(TAIPEI).date() != day:
                    raise ValueError("行為日期索引與紀錄日期不符")
                if first <= recorded <= end:
                    rows.append((day.isoformat(), kind, value, person))
    return first_day, rows


def unique_views(days=RANKING_DAYS, at=None, *, rolling=False, eligible=None):
    visitors = {}
    for _, kind, event_id, person in _recent(days, at, rolling=rolling)[1]:
        if kind == "view" and (eligible is None or eligible(event_id, person)):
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
    with _database(create=False) as db:
        rows = {key.decode(): db[key].decode() for key in db.keys()
                if key != _DAY_INDEX_VERSION and not key.startswith(_DAY_PREFIX)}
    validate_log(rows)
    return rows


def import_log(rows):
    validate_log(rows)
    with _database() as db:
        if db.keys():
            raise ValueError("目標行為資料庫已有資料")
        for key, value in rows.items():
            db[key.encode()] = value.encode()
