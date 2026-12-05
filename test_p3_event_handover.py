from contextlib import closing
import sqlite3
import unittest

import api
import db
import migrations
import test_p2_applications
import test_event_usability


class EventHandoverTests(unittest.TestCase):
    setUp = test_p2_applications.ApplicationTests.setUp
    clear_sessions = test_p2_applications.ApplicationTests.clear_sessions

    def request(self, uid, method, path, body):
        return api.dispatch(method, path, {}, body, self.tokens[uid])[1]

    def test_current_manager_can_edit_published_event_after_creator_leaves(self):
        body = test_event_usability.EventUsabilityTests.payload(self, organization_id=1)
        event = self.request(2, "POST", "/api/events", body)["event"]
        path = f"/api/events/{event['event_id']}"
        self.request(1, "POST", path + "/register", {})
        application = self.request(4, "POST", "/api/organization-applications/membership", {
            "organization_id": 1, "application_type": "Join",
            "target_role": "Manager", "qualification": "接手活動",
        })
        self.request(2, "POST", f"/api/organization-applications/membership/{application['application_id']}/review",
                     {"status": "Approved"})
        self.request(2, "POST", "/api/organizations/1/membership/leave", {})
        with self.assertRaises(api.ApiError) as denied:
            self.request(2, "PUT", path, body)
        self.assertEqual(denied.exception.status, 403)
        updated = self.request(4, "PUT", path, {**body, "title": "交接後更新"})["event"]
        self.assertEqual((updated["title"], updated["status"], updated["organization_id"], updated["confirmed_count"]),
                         ("交接後更新", "Published", 1, 1))
        with closing(db.connect()) as conn:
            self.assertEqual(conn.execute("SELECT created_by FROM event WHERE event_id=?", (event["event_id"],)).fetchone()[0], 2)
            self.assertEqual(conn.execute("""SELECT status FROM registration
                WHERE event_id=? AND user_id=1""", (event["event_id"],)).fetchone()[0], "Confirmed")


    def test_v5_upgrade_preserves_seeded_rows(self):
        with closing(sqlite3.connect(":memory:")) as conn:
            for name in ("schema.sql", "integrity.sql", "integrity_v5.sql"):
                conn.executescript((migrations.ROOT / name).read_text(encoding="utf-8"))
            db._seed(conn)
            conn.execute("PRAGMA user_version=5")
            conn.commit()
            before = [line for line in conn.iterdump() if line.startswith("INSERT INTO")]
            for _ in range(2):
                self.assertFalse(migrations.migrate(conn))
            after = [line for line in conn.iterdump() if line.startswith("INSERT INTO")
                     and not line.startswith('INSERT INTO "sqlite_stat')]
            self.assertEqual(before, after)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
