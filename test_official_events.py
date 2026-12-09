import sqlite3
import tempfile
import unittest
from io import BytesIO
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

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

    def test_worker_retries_at_six_hours_after_network_failure(self):
        stop = Mock()
        stop.is_set.side_effect = [False, False, True]
        with patch.object(feed, "sync", side_effect=[OSError("offline"), 2]) as sync:
            with self.assertLogs(level="WARNING"):
                feed.watch(stop)
        self.assertEqual(sync.call_count, 2)
        self.assertEqual([args.args for args in stop.wait.call_args_list], [(21600,), (21600,)])
