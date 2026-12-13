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
                conn.executescript((migrations.SQL_DIR / name).read_text(encoding="utf-8"))
            db._seed(conn)
            conn.execute("PRAGMA user_version=5")
            conn.commit()
            before = [line for line in conn.iterdump() if line.startswith("INSERT INTO")]
            for _ in range(2):
                self.assertFalse(migrations.migrate(conn))
            after = [line for line in conn.iterdump() if line.startswith("INSERT INTO")
                     and not line.startswith('INSERT INTO "sqlite_stat')]
            self.assertEqual(before, after)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], migrations.SCHEMA_VERSION)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_closing_organization_can_edit_published_event_but_not_publish_draft(self):
        body = test_event_usability.EventUsabilityTests.payload(self, organization_id=1)
        event = self.request(2, "POST", "/api/events", body)["event"]
        draft = self.request(2, "POST", "/api/events", {**body, "status": "Draft"})["event"]
        path = f"/api/events/{event['event_id']}"
        draft_path = f"/api/events/{draft['event_id']}"
        self.request(1, "POST", path + "/register", {})
        self.request(2, "POST", "/api/organization-closures", {
            "organization_id": 1, "reason": "暫停營運",
        })
        with self.assertRaises(api.ApiError) as denied:
            self.request(4, "PUT", path, body)
        self.assertEqual(denied.exception.status, 403)
        updated = self.request(2, "PUT", path, {**body, "title": "更新場次資訊", "category_ids": [2]})["event"]
        self.assertEqual((updated["title"], updated["status"], updated["confirmed_count"]),
                         ("更新場次資訊", "Published", 1))
        self.assertEqual([category["category_id"] for category in updated["categories"]], [2])
        self.assertIn(event["event_id"], [e["event_id"] for e in self.request(2, "GET", "/api/mine", {})["managed"]])
        for method, url, payload in (
            ("PUT", draft_path, body),
            ("POST", draft_path + "/status", {"status": "Published"}),
            ("POST", "/api/events", body),
        ):
            with self.assertRaises(api.ApiError) as denied:
                self.request(2, method, url, payload)
            self.assertEqual(denied.exception.status, 409)
        with closing(db.connect()) as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE event SET status='Published' WHERE event_id=?", (draft["event_id"],))
            self.assertEqual(conn.execute("SELECT status FROM event WHERE event_id=?",
                                          (draft["event_id"],)).fetchone()[0], "Draft")

    def test_v6_upgrade_preserves_live_event(self):
        payload = test_event_usability.EventUsabilityTests.payload(self, organization_id=1)
        eid = self.request(2, "POST", "/api/events", payload)["event"]["event_id"]
        with closing(db.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            migrations.execute_script(conn, (migrations.SQL_DIR / "integrity_v6.sql").read_text(encoding="utf-8"))
            conn.execute("PRAGMA user_version=6")
            before = tuple(conn.execute("SELECT * FROM event WHERE event_id=?", (eid,)).fetchone())
        db.init_db()
        with closing(db.connect()) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 7)
            self.assertEqual(tuple(conn.execute("SELECT * FROM event WHERE event_id=?", (eid,)).fetchone()), before)

    def test_operator_cannot_register_for_public_internal_event(self):
        body = test_event_usability.EventUsabilityTests.payload(self, organization_id=1, capacity=1)
        event = self.request(2, "POST", "/api/events", body)["event"]
        path = f"/api/events/{event['event_id']}"
        with self.assertRaises(api.ApiError) as denied:
            self.request(3, "POST", path + "/register", {})
        self.assertEqual(denied.exception.status, 403)
        self.assertEqual(self.request(3, "GET", path, {})["event"]["confirmed_count"], 0)
        self.assertEqual(self.request(4, "POST", path + "/register", {})["event"]["confirmed_count"], 1)
        attendees = self.request(3, "GET", path + "/attendees", {})["attendees"]
        self.assertEqual([row["user_id"] for row in attendees], [4])
