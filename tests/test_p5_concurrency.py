"""P5: real HTTP requests and observable SQLite write contention."""
import os
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

import api
import db
import server
import test_event_usability
import test_system


class ConcurrencyTests(unittest.TestCase):
    applications = "/api/organization-applications"

    def setUp(self):
        directory = self.use_context(tempfile.TemporaryDirectory())
        self.use_context(patch.dict(os.environ, {"NTU_DATA_DIR": directory}))
        server.initialize()
        http = self.use_context(server.ThreadingHTTPServer(("127.0.0.1", 0), test_system.QuietHandler))
        worker = threading.Thread(target=http.serve_forever)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(http.shutdown)
        self.origin = f"http://127.0.0.1:{http.server_port}"

    def use_context(self, manager):
        value = manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        return value

    def client(self):
        return test_system.Client(self.origin)

    def query(self, sql, *params):
        with closing(db.connect()) as conn:
            return [tuple(row) for row in conn.execute(sql, params)]

    def race(self, first, second, assert_uncommitted):
        """Hold A after its business writes and prove B hits A's writer lock."""
        written, begin_attempted, release = (threading.Event() for _ in range(3))
        connect, route = db.connect, api.route
        connections = {}
        busy_errors = []
        first_path, _, first_uid = first
        second_path, _, second_uid = second

        def checked_connect():
            conn = connect()
            if written.is_set() and threading.get_ident() != owner:
                try:
                    # Prove lock contention on B's own connection, then restore
                    # the normal busy timeout before dispatch starts its BEGIN.
                    timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
                    conn.execute("PRAGMA busy_timeout=0")
                    try:
                        conn.execute("BEGIN IMMEDIATE")
                    except sqlite3.OperationalError as exc:
                        busy_errors.append(str(exc))
                    else:
                        conn.rollback()
                    conn.execute(f"PRAGMA busy_timeout={timeout}")
                    conn.set_trace_callback(
                        lambda sql: begin_attempted.set() if sql == "BEGIN IMMEDIATE" else None)
                except Exception:
                    conn.close()
                    raise
            return conn

        def gated_route(events, method, path, query, body):
            connections[events.uid] = events.conn
            result = route(events, method, path, query, body)
            if (path, events.uid) == (first_path, first_uid):
                self.assertTrue(events.conn.in_transaction)
                written.set()
                self.assertTrue(release.wait(8), "writer release timed out")
            return result

        def request(call):
            path, (client, method, body), _ = call
            return client.request(path, method, body)

        owner = threading.get_ident()
        with patch.object(db, "connect", checked_connect), patch.object(api, "route", gated_route):
            with ThreadPoolExecutor(2) as pool:
                a = pool.submit(request, first)
                try:
                    self.assertTrue(written.wait(5), "first request did not write")
                    b = pool.submit(request, second)
                    self.assertTrue(begin_attempted.wait(5), "second request did not attempt BEGIN")
                    self.assertEqual(busy_errors, ["database is locked"])
                    self.assertNotIn(second_uid, connections)
                    self.assertFalse(b.done())
                    assert_uncommitted()
                finally:
                    release.set()
                results = a.result(timeout=15), b.result(timeout=15)
        self.assertIsNot(connections[first_uid], connections[second_uid])
        return results

    def make_event(self, capacity):
        manager = self.client().login("manager")
        payload = test_event_usability.EventUsabilityTests.payload(
            self, title="P5 並行驗證", organization_id=1, capacity=capacity)
        event = manager.ok("/api/events", "POST", payload)["event"]
        return manager, event["event_id"], payload

    def registration_state(self, eid):
        return (
            self.query("SELECT status,capacity FROM event WHERE event_id=?", eid),
            self.query("""SELECT user_id,status,cancelled_at IS NOT NULL FROM registration
                          WHERE event_id=? ORDER BY user_id""", eid),
        )

    def assert_results(self, results, second_status, error=None):
        self.assertEqual([status for status, _ in results], [200, second_status], results)
        if error is not None:
            self.assertIn(error, results[1][1]["error"])

    def test_t1_creation_rolls_back_all_writes(self):
        applicant = self.client().login("student2")
        operator = self.client().login("admin")
        name = "P5 原子性驗證社"
        ident = applicant.ok(self.applications + "/creation", "POST", {
            "organization_name": name, "organization_type": "Club", "description": "交易驗證",
            "applicant_position": "社長", "qualification": "社團代表",
            "contact_email": "club@example.org", "verification_note": "成立會議記錄",
        })["application_id"]
        path = f"{self.applications}/creation/{ident}/review"

        def application_state():
            return self.query("""SELECT status,organization_id,reviewed_by,reviewed_at,review_note
                                 FROM organization_application WHERE application_id=?""", ident)

        def counts():
            return [self.query(f"SELECT count(*) FROM {table}")[0][0] for table in
                    ("organization", "organization_member", "membership_history")]

        before = application_state()
        self.assertEqual(before[0][:4], ("Pending", None, None, None))
        totals = counts()
        with closing(db.connect()) as conn, conn:
            conn.execute("""CREATE TRIGGER p5_fail_creation_history
                BEFORE INSERT ON membership_history WHEN NEW.organization_application_id IS NOT NULL
                BEGIN
                    SELECT CASE WHEN EXISTS (
                        SELECT 1 FROM organization_application a
                        JOIN organization o USING(organization_id)
                        JOIN organization_member m USING(organization_id,user_id)
                        WHERE a.application_id=NEW.organization_application_id
                          AND a.status='Approved' AND a.reviewed_by=3 AND a.reviewed_at IS NOT NULL
                          AND o.status='Approved' AND m.member_role='Manager' AND m.status='Active'
                    ) THEN RAISE(ABORT,'P5 late history failure')
                      ELSE RAISE(ABORT,'P5 expected preceding writes missing') END;
                END""")
        dispatch = api.dispatch
        failures = []

        def record_failure(*args, **kwargs):
            try:
                return dispatch(*args, **kwargs)
            except api.ApiError as exc:
                failures.append(str(exc.__cause__))
                raise

        try:
            with patch.object(api, "dispatch", record_failure):
                self.assertEqual(operator.request(path, "POST", {"status": "Approved"})[0], 409)
            self.assertEqual(failures, ["P5 late history failure"])
            self.assertEqual(application_state(), before)
            self.assertEqual(counts(), totals)
            self.assertEqual(self.query("SELECT 1 FROM organization WHERE organization_name=?", name), [])
        finally:
            with closing(db.connect()) as conn, conn:
                conn.execute("DROP TRIGGER p5_fail_creation_history")

        operator.ok(path, "POST", {"status": "Approved"})
        self.assertEqual(operator.request(path, "POST", {"status": "Approved"})[0], 409)
        self.assertEqual(counts(), [count + 1 for count in totals])
        status, oid, actor, reviewed_at, _ = application_state()[0]
        self.assertEqual((status, actor), ("Approved", 3))
        self.assertTrue(reviewed_at)
        self.assertEqual(self.query("SELECT organization_name,status FROM organization WHERE organization_id=?", oid),
                         [(name, "Approved")])
        self.assertEqual(self.query("""SELECT user_id,member_role,status FROM organization_member
                                       WHERE organization_id=?""", oid), [(4, "Manager", "Active")])
        self.assertEqual(self.query("""SELECT organization_id,user_id,actor_id,change_type
                                       FROM membership_history WHERE organization_application_id=?""", ident),
                         [(oid, 4, 3, "Joined")])

    def test_t2_final_seat(self):
        _, eid, _ = self.make_event(1)
        a, b = self.client().login("student"), self.client().login("student2")
        path = f"/api/events/{eid}/register"
        initial = ([("Published", 1)], [])
        self.assertEqual(self.registration_state(eid), initial)
        results = self.race((path, (a, "POST", {}), 1), (path, (b, "POST", {}), 4),
                            lambda: self.assertEqual(self.registration_state(eid), initial))
        self.assert_results(results, 409, "名額已滿")
        self.assertEqual(self.registration_state(eid), ([("Published", 1)], [(1, "Confirmed", 0)]))

    def two_managers(self, oid):
        with closing(db.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            api.set_membership(conn, oid, 4, "Manager", "Active", 2)
        self.assertEqual(self.effective_managers(oid), [(2,), (4,)])
        return self.client().login("manager"), self.client().login("student2")

    def effective_managers(self, oid):
        return self.query("""SELECT m.user_id FROM organization_member m JOIN user_account u USING(user_id)
                             WHERE organization_id=? AND m.member_role='Manager' AND m.status='Active'
                               AND u.account_status='Active' ORDER BY m.user_id""", oid)

    def test_t3_distinct_managers_review_same_application(self):
        # User 1 is already a member of org 1, so use a promotion request.
        a, b = self.two_managers(1)
        ident = self.client().login("student").ok(self.applications + "/membership", "POST", {
            "organization_id": 1, "application_type": "Promotion", "target_role": "Manager",
            "qualification": "已主持工作會議",
        })["application_id"]
        path = f"{self.applications}/membership/{ident}/review"

        def state():
            return (
                self.query("""SELECT status,reviewed_by,reviewed_at,review_note
                              FROM membership_application WHERE application_id=?""", ident),
                self.query("SELECT member_role,status FROM organization_member WHERE organization_id=1 AND user_id=1"),
                self.query("""SELECT actor_id,change_type FROM membership_history
                              WHERE membership_application_id=?""", ident),
            )

        initial = state()
        self.assertEqual(initial, ([("Pending", None, None, "")], [("Member", "Active")], []))
        results = self.race((path, (a, "POST", {"status": "Approved"}), 2),
                            (path, (b, "POST", {"status": "Rejected", "review_note": "第二個決定"}), 4),
                            lambda: self.assertEqual(state(), initial))
        self.assert_results(results, 409, "已處理")
        reviews, memberships, history = state()
        self.assertEqual(len(reviews), 1)
        self.assertEqual((reviews[0][0], reviews[0][1], reviews[0][3]), ("Approved", 2, ""))
        self.assertTrue(reviews[0][2])
        self.assertEqual(memberships, [("Manager", "Active")])
        self.assertEqual(history, [(2, "Promoted")])

    def test_t4_final_two_managers_leave(self):
        a, b = self.two_managers(1)
        path = "/api/organizations/1/membership/leave"

        def departures():
            return self.query("""SELECT user_id,actor_id,from_status,to_status FROM membership_history
                                 WHERE organization_id=1 AND change_type='Left'""")

        self.assertEqual(departures(), [])
        results = self.race((path, (b, "POST", {}), 4), (path, (a, "POST", {}), 2),
                            lambda: self.assertEqual(self.effective_managers(1), [(2,), (4,)]))
        self.assert_results(results, 409, "最後一位有效負責人")
        self.assertEqual(self.effective_managers(1), [(2,)])
        self.assertEqual(self.query("""SELECT user_id,member_role,status FROM organization_member
                                       WHERE organization_id=1 AND user_id IN (2,4) ORDER BY user_id"""),
                         [(2, "Manager", "Active"), (4, "Manager", "Left")])
        self.assertEqual(departures(), [(4, 4, "Active", "Left")])

    def test_related_capacity_reduction_and_registration(self):
        manager, eid, payload = self.make_event(2)
        a, b = self.client().login("student"), self.client().login("student2")
        path = f"/api/events/{eid}"
        a.ok(path + "/register", "POST")
        initial = ([("Published", 2)], [(1, "Confirmed", 0)])
        self.assertEqual(self.registration_state(eid), initial)
        results = self.race((path + "/register", (b, "POST", {}), 4),
                            (path, (manager, "PUT", {**payload, "capacity": 1}), 2),
                            lambda: self.assertEqual(self.registration_state(eid), initial))
        self.assert_results(results, 409, "名額")
        self.assertEqual(self.registration_state(eid),
                         ([("Published", 2)], [(1, "Confirmed", 0), (4, "Confirmed", 0)]))

    def test_related_registration_cancellation_releases_seat(self):
        _, eid, _ = self.make_event(1)
        a, b = self.client().login("student"), self.client().login("student2")
        path = f"/api/events/{eid}"
        a.ok(path + "/register", "POST")
        initial = ([("Published", 1)], [(1, "Confirmed", 0)])
        self.assertEqual(self.registration_state(eid), initial)
        results = self.race((path + "/cancel-registration", (a, "POST", {}), 1),
                            (path + "/register", (b, "POST", {}), 4),
                            lambda: self.assertEqual(self.registration_state(eid), initial))
        self.assert_results(results, 200)
        self.assertEqual(self.registration_state(eid),
                         ([("Published", 1)], [(1, "Cancelled", 1), (4, "Confirmed", 0)]))

    def test_related_event_cancellation_and_registration(self):
        manager, eid, _ = self.make_event(2)
        a, b = self.client().login("student"), self.client().login("student2")
        path = f"/api/events/{eid}"
        a.ok(path + "/register", "POST")
        initial = ([("Published", 2)], [(1, "Confirmed", 0)])
        self.assertEqual(self.registration_state(eid), initial)
        results = self.race((path + "/status", (manager, "POST", {"status": "Cancelled"}), 2),
                            (path + "/register", (b, "POST", {}), 4),
                            lambda: self.assertEqual(self.registration_state(eid), initial))
        self.assert_results(results, 409, "未開放平台報名")
        self.assertEqual(self.registration_state(eid), ([("Cancelled", 2)], [(1, "Confirmed", 0)]))
