import os
import sqlite3
import tempfile
import unittest
from io import BytesIO
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

from contextlib import closing

import api
import db
import ntu_event_sync as feed


def response(entries):
    cards = "".join(f'<li><a href="sessionList.aspx?actID={key}"><h2><div>{title}</div></h2>'
                    '<strong class="actTime">2026/12/10 ~ 2026/12/11</strong></a></li>'
                    for key, title in entries)
    stream = BytesIO(f'<ul id="ulbox">{cards}</ul>'.encode())
    stream.headers = Message()
    return stream


class OfficialEventsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "official.sqlite3"
        cache = patch.object(feed, "cache_path", return_value=self.path)
        cache.start()
        self.addCleanup(cache.stop)

    def test_directory_reconciles_complete_snapshots(self):
        self.assertEqual(feed.directory()["events"], [])
        initial = [("A_1", "活動一"), ("B_2", "講座")]
        with patch.object(feed, "urlopen", side_effect=[
            response(initial), response(initial), response([("A_1", "活動改名")])]):
            self.assertEqual(feed.sync(self.path), 2)
            self.assertEqual(feed.sync(self.path), 2)
            self.assertEqual(len(feed.directory()["events"]), 2)
            self.assertEqual(feed.sync(self.path), 1)
        data = feed.directory()
        self.assertTrue(data["last_sync"])
        event, = data["events"]
        self.assertEqual((event["title"], event["start_date"], event["end_date"]),
                         ("活動改名", "2026-12-10", "2026-12-11"))
        self.assertEqual(event["official_url"], feed.BASE + "sessionList.aspx?actID=A_1")

    def test_bad_response_or_failed_write_keeps_last_snapshot(self):
        with patch.object(feed, "urlopen", return_value=response([("A", "原活動")])):
            feed.sync(self.path)
        before = feed.directory()
        with patch.object(feed, "urlopen", return_value=response([("B", "正常"), ("C", "")])):
            with self.assertRaises(ValueError):
                feed.sync(self.path)
        with patch.object(feed, "collect", return_value=[("B", None, "", "", "")]):
            with self.assertRaises(sqlite3.IntegrityError):
                feed.sync(self.path)
        self.assertEqual(feed.directory(), before)

    def test_campus_cards_search_pagination_and_overlap(self):
        with patch.dict(os.environ, {"NTU_DATA_DIR": str(self.path.parent)}):
            db.init_db()
            with closing(db.connect()) as conn:
                events = api.Events(conn, None, None)
                original = events.browse({})["total"]
                sample = [("2026H200_01", "官方更新標題"), ("NEW_2", "新增講座")]
                with patch.object(feed, "urlopen", return_value=response(sample)):
                    feed.sync(self.path)
                query = {"include_official": "1", "page_size": 100}
                first = events.browse(query)
                second = events.browse(dict(query, page=2))
                cards = first["events"] + second["events"]
                self.assertEqual(first["total"], original + 1)
                self.assertEqual(len(cards), first["total"])
                official = {e["official"]["title"]: e for e in cards if "official" in e}
                self.assertEqual(set(official), {title for _, title in sample})
                self.assertIn("event_id", official["官方更新標題"])
                self.assertNotIn("event_id", official["新增講座"])
                match = events.browse(dict(query, q="新增講座", date="2026-12-11"))
                self.assertEqual(match["total"], 1)
                self.assertEqual(match["events"][0]["official"]["title"], "新增講座")
                self.assertEqual(events.browse(dict(query, q="新增講座", date="2026-12-12"))["total"], 0)
                self.assertEqual(events.browse(dict(query, q="新增講座", category_id=1))["total"], 0)

    def test_bulletin_rss_uses_event_dates_and_preserves_source_links(self):
        item = """<item><title>講座</title><category>演講</category>
            <link>http://ann.cc.ntu.edu.tw/asp/showContent.asp?num=123</link>
            <pubDate>2026/12/01</pubDate><BeginDate>2026/12/10</BeginDate>
            <EndDate>2026/12/11</EndDate></item>"""
        def rss(items):
            return '<rss><channel><title>台灣大學校園公佈欄【近期】</title>' + items + '</channel></rss>'
        with patch.object(feed, "urlopen", return_value=response([("REG", "講座")])):
            feed.sync(self.path)
        with patch.object(feed, "fetch", return_value=rss(item + item + item.replace("演講", "徵才"))):
            self.assertEqual(feed.sync(self.path, feed.BULLETIN), 1)
        card, = feed.directory()["events"]
        self.assertEqual((card["start_date"], card["end_date"]), ("2026-12-10", "2026-12-11"))
        self.assertEqual(card["source_name"], "臺大活動報名系統")
        self.assertEqual(card["other_links"], [{"url": "https://ann.cc.ntu.edu.tw/asp/Show.asp?num=123",
                                               "source": "臺大校園公佈欄"}])
        with patch.object(feed, "fetch", side_effect=[OSError("offline"), "<html>"]):
            with self.assertLogs(level="WARNING"):
                self.assertEqual(feed.sync_sources(self.path), {})
        self.assertEqual(feed.directory()["events"], [card])
        with patch.object(feed, "fetch", side_effect=[OSError("offline"), rss("")]):
            with self.assertLogs(level="WARNING"):
                self.assertEqual(feed.sync_sources(self.path), {feed.BULLETIN: 0})
        remaining, = feed.directory()["events"]
        self.assertEqual(remaining["official_url"], card["official_url"])
        self.assertEqual(remaining["other_links"], [])

    def test_worker_retries_at_six_hours_after_network_failure(self):
        stop = Mock()
        stop.is_set.side_effect = [False, False, True]
        with patch.object(feed, "sync", side_effect=[OSError("offline"), 2, 1, 2]) as sync:
            with self.assertLogs(level="WARNING"):
                feed.watch(stop)
        self.assertEqual(sync.call_count, 4)
        self.assertEqual([args.args for args in stop.wait.call_args_list], [(21600,), (21600,)])
