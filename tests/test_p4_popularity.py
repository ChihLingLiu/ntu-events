from contextlib import closing
from datetime import datetime, timedelta
import os
import tempfile
import unittest
from unittest.mock import patch

import analytics
import api
import db
import test_event_usability
import test_p2_applications


class PopularityTests(unittest.TestCase):
    setUp = test_p2_applications.ApplicationTests.setUp
    clear_sessions = test_p2_applications.ApplicationTests.clear_sessions

    def request(self, uid, method, path, body=None, query=None):
        return api.dispatch(method, path, query or {}, body or {}, self.tokens.get(uid), "guest")[1]

    def test_rolling_window_and_eligible_unique_viewers(self):
        fixture = test_event_usability.EventUsabilityTests.payload(self, organization_id=1)
        event = self.request(2, "POST", "/api/events", fixture)["event"]
        eid, at = event["event_id"], analytics.window(rolling=True)[1].replace(microsecond=0)
        path = f"/api/events/{eid}"
        with closing(db.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            api.set_membership(conn, 1, 4, "Manager", "Active", 2)
            conn.execute("UPDATE user_account SET account_status='Suspended' WHERE user_id=3")
        with analytics._database(create=False) as log:
            start = at - timedelta(hours=168)
            for when, person in ((start, "u:1"), (at, "u:1"), (at, "u:2"), (at, "u:4"),
                                 (at, "u:3"), (at, "anonymous"), (start-timedelta(seconds=1), "u:5"),
                                 (at+timedelta(seconds=1), "u:6")):
                analytics._put(log, "view", eid, person, when)
        with closing(db.connect()) as conn:
            service = api.Events(conn, None, None)
            service.window_end = at
            self.assertEqual(service.recent_views(eid), 1)
        # Compare persisted records so elapsed wall time cannot move the fixture into the window.
        before = analytics.export_log()
        self.request(None, "GET", path)
        self.request(1, "GET", path, query={"refresh": "1"})
        self.assertEqual(analytics.export_log(), before)

    def test_popular_filters_before_pagination_and_ignores_favorites(self):
        fixture = test_event_usability.EventUsabilityTests.payload(self, organization_id=1)
        public = self.request(2, "POST", "/api/events", {**fixture, "title": "公開測試甲"})["event"]
        other = self.request(2, "POST", "/api/events", {**fixture, "title": "公開測試乙"})["event"]
        private = self.request(2, "POST", "/api/events", {**fixture, "members_only": True})["event"]
        for event in (public, private):
            self.request(2 if event == private else 1, "GET", f"/api/events/{event['event_id']}")
        self.request(4, "POST", f"/api/events/{other['event_id']}/favorite", {"active": True})
        ranking = self.request(1, "GET", "/api/events", query={"sort": "popular", "q": "公開測試", "page_size": 1})
        self.assertEqual(ranking["total"], 2)
        self.assertEqual(ranking["events"][0]["event_id"], public["event_id"])
        self.assertEqual(ranking["events"][0]["popularity_score"], 1)
        self.request(2, "POST", f"/api/events/{public['event_id']}/status", {"status": "Cancelled"})
        with closing(db.connect()) as conn, conn:
            conn.execute("UPDATE event SET start_time=?,end_time=?,registration_start=?,registration_end=? WHERE event_id=?",
                         ("2001-01-03T10:00:00", "2001-01-03T12:00:00", "2001-01-01T10:00:00",
                          "2001-01-02T10:00:00", other["event_id"]))
        events = self.request(1, "GET", "/api/events", query={"sort": "popular", "page_size": 100})["events"]
        self.assertFalse({public["event_id"], private["event_id"], other["event_id"]} & {e["event_id"] for e in events})


class DateIndexTests(unittest.TestCase):
    def test_legacy_rebuild_queries_only_selected_date_buckets(self):
        end = datetime(2026, 12, 5, 20, tzinfo=analytics.TAIPEI)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"NTU_DATA_DIR": directory}):
            with analytics._database() as store:
                store[b"seed/version"] = b"1"
                analytics._put(store, "view", 1, "old", end - timedelta(days=30))
                analytics._put(store, "view", 1, "current", end)
                self.assertNotIn(analytics._DAY_INDEX_VERSION, store)
            before = analytics.export_log()
            self.assertEqual(analytics.unique_views(7, end, rolling=True), {1: 1})
            with patch("analytics.decode_record", wraps=analytics.decode_record) as decode:
                self.assertEqual(analytics.unique_views(7, end, rolling=True), {1: 1})
                self.assertEqual(decode.call_count, 1)
            self.assertEqual(analytics.export_log(), before)
            with analytics._database(create=False) as store:
                analytics._put(store, "view", 1, "new", end)
                self.assertIn(analytics._DAY_INDEX_VERSION, store)
            self.assertEqual(analytics.unique_views(7, end, rolling=True), {1: 2})

    def test_rebuild_recovers_record_written_before_interruption(self):
        end = datetime(2026, 12, 5, 20, tzinfo=analytics.TAIPEI)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"NTU_DATA_DIR": directory}):
            with analytics._database() as store:
                store[b"seed/version"] = b"1"
                analytics._put(store, "view", 1, "first", end)
            self.assertEqual(analytics.unique_views(7, end, rolling=True), {1: 1})
            with analytics._database(create=False) as store:
                # Model a failure after persisting the source log but before updating its bucket.
                del store[analytics._DAY_INDEX_VERSION]
                analytics._put(store, "view", 1, "second", end)
            self.assertEqual(analytics.unique_views(7, end, rolling=True), {1: 2})
            with analytics._database(create=False) as store:
                self.assertEqual(store[analytics._DAY_INDEX_VERSION], b"1")
