"""Sync the public NTU activity directory into a rebuildable SQLite cache."""
import logging
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

from db import ROOT

BASE = "https://my.ntu.edu.tw/actregister/"
SOURCE = BASE + "actionList.aspx"


class EventList(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_list = False
        self.record = None
        self.field = None
        self.items = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "ul" and attrs.get("id") == "ulbox":
            self.in_list = True
        if self.in_list and tag == "li":
            self.record = {"title": "", "period": ""}
        if self.record is None:
            return
        if tag == "a":
            link = re.fullmatch(r"sessionList\.aspx\?actID=([A-Za-z0-9_-]+)", attrs.get("href", ""), re.I)
            if link:
                self.record["id"] = link[1]
        elif tag == "h2":
            self.field = "title"
        elif tag == "strong" and "actTime" in attrs.get("class", "").split():
            self.field = "period"

    def handle_data(self, data):
        if self.record is not None and self.field:
            self.record[self.field] += data

    def handle_endtag(self, tag):
        if (tag, self.field) in {("h2", "title"), ("strong", "period")}:
            self.field = None
        if tag == "li" and self.record is not None:
            record = self.record
            self.record = self.field = None
            act_id = record.get("id")
            title = " ".join(record["title"].split())
            dates = re.fullmatch(r"\s*(\d{4}/\d{2}/\d{2})\s*~\s*(\d{4}/\d{2}/\d{2})\s*", record["period"])
            if not act_id or not title or not dates:
                raise ValueError("官方列表的活動欄位不完整，本次略過同步")
            start, end = (date.fromisoformat(d.replace("/", "-")).isoformat() for d in dates.groups())
            if start > end:
                raise ValueError("活動起訖日期異常")
            self.items[act_id] = (act_id, title, start, end, BASE + "sessionList.aspx?actID=" + act_id)
        if tag == "ul" and self.in_list:
            self.in_list = False


def collect():
    request = Request(SOURCE, headers={"User-Agent": "NTU-Events-CourseProject/1.0"})
    with urlopen(request, timeout=30) as response:
        data = response.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("來源頁面超出大小限制")
        parser = EventList()
        parser.feed(data.decode(response.headers.get_content_charset() or "utf-8"))
        parser.close()
    if not parser.items or parser.in_list:
        raise ValueError("無法辨識完整的官方活動列表")
    return list(parser.items.values())


INTERVAL_SECONDS = 6 * 3600


def cache_path():
    return Path(os.environ.get("NTU_DATA_DIR", ROOT / "data")) / "official-events.sqlite3"


def open_cache(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS official_event (
        act_id TEXT PRIMARY KEY, title TEXT NOT NULL, start_date TEXT NOT NULL,
        end_date TEXT NOT NULL, official_url TEXT NOT NULL, last_seen TEXT NOT NULL)""")
    return conn


def sync(path):
    rows = collect()
    seen = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # Publish the complete directory in one transaction, including removals.
    with closing(open_cache(path)) as conn, conn:
        conn.execute("DELETE FROM official_event")
        conn.executemany("INSERT INTO official_event VALUES (?, ?, ?, ?, ?, ?)",
                         [(*row, seen) for row in rows])
    return len(rows)


def directory():
    with closing(open_cache(cache_path())) as conn:
        rows = conn.execute("""SELECT title, start_date, end_date, official_url, last_seen
                               FROM official_event ORDER BY start_date, act_id""").fetchall()
    return {"events": [dict(row) for row in rows], "source": SOURCE,
            "last_sync": rows[0]["last_seen"] if rows else None}


def watch(stop):
    while not stop.is_set():
        try:
            sync(cache_path())
        except (OSError, HTTPException, ValueError, sqlite3.Error) as exc:
            logging.warning("臺大官方活動同步失敗：%s", exc)
        stop.wait(INTERVAL_SECONDS)


if __name__ == "__main__":
    print(f"已同步 {sync(cache_path())} 場臺大官方活動")
