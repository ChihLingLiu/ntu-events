import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

import api
import db
import server


class ApplicationTests(unittest.TestCase):
    root = "/api/organization-applications"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = patch.dict(os.environ, {"NTU_DATA_DIR": directory.name})
        environment.start()
        self.addCleanup(environment.stop)
        server.initialize()
        with closing(db.connect()) as conn:
            self.tokens = {
                uid: api.session_response(conn, uid, None)[2]["Set-Cookie"].split(";", 1)[0].split("=", 1)[1]
                for uid in (1, 2, 3, 4)
            }
        self.addCleanup(self.clear_sessions)

    def clear_sessions(self):
        with api._session_lock:
            for token in self.tokens.values():
                api._sessions.pop(token, None)

    def post(self, uid, path, **body):
        return api.dispatch("POST", self.root + path, {}, body, self.tokens[uid])[1]

    def submit_join(self):
        return self.post(4, "/membership", organization_id=1,
                         application_type="Join", target_role="Member")["application_id"]

    def test_concurrent_join_review_and_rollback(self):
        ident = self.submit_join()
        path = f"/membership/{ident}/review"
        with closing(db.connect()) as conn, conn:
            # Fail after the application update and membership write.
            conn.execute("""CREATE TRIGGER test_fail_history BEFORE INSERT ON membership_history
                BEGIN SELECT RAISE(ABORT,'test rollback'); END""")
            with self.assertRaises(api.ApiError) as failed:
                self.post(2, path, status="Approved")
            self.assertEqual(failed.exception.status, 409)
            self.assertEqual(conn.execute("SELECT status FROM membership_application").fetchone()[0], "Pending")
            self.assertIsNone(conn.execute("SELECT 1 FROM organization_member WHERE organization_id=1 AND user_id=4").fetchone())
            conn.execute("DROP TRIGGER test_fail_history")

        barrier = threading.Barrier(2, timeout=5)

        def approve():
            barrier.wait()
            try:
                self.post(2, path, status="Approved")
                return 200
            except api.ApiError as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(approve) for _ in range(2)]
            self.assertEqual(sorted(job.result(timeout=10) for job in results), [200, 409])
        with closing(db.connect()) as conn:
            self.assertEqual(tuple(conn.execute("""SELECT a.status,m.member_role,m.status,count(h.history_id)
                FROM membership_application a JOIN organization_member m USING(organization_id,user_id)
                JOIN membership_history h ON h.membership_application_id=a.application_id
                WHERE a.application_id=? GROUP BY a.application_id""", (ident,)).fetchone()),
                ("Approved", "Member", "Active", 1))

    def test_review_permissions_and_promotion(self):
        ident = self.submit_join()
        path = f"/membership/{ident}/review"
        for uid, count in ((1, 0), (2, 1), (3, 0), (4, 1)):
            _, data, _ = api.dispatch("GET", self.root, {}, {}, self.tokens[uid])
            self.assertEqual(len(data["membership"]), count)
        for uid in (1, 3, 4):
            with self.assertRaises(api.ApiError) as denied:
                self.post(uid, path, status="Approved")
            self.assertEqual(denied.exception.status, 403)
        with self.assertRaises(api.ApiError) as missing_reason:
            self.post(2, path, status="Rejected")
        self.assertEqual(missing_reason.exception.status, 400)
        self.post(2, path, status="Approved")
        promoted = self.post(4, "/membership", organization_id=1, application_type="Promotion",
                             target_role="Manager", qualification="已主持工作會議")["application_id"]
        self.post(2, f"/membership/{promoted}/review", status="Approved")
        with closing(db.connect()) as conn:
            user = api.user_profile(conn, 4)
            self.assertFalse(user["is_admin"])
            self.assertEqual(user["organizations"][0]["member_role"], "Manager")

    def test_creation_approval_and_withdrawal(self):
        body = dict(organization_name="測試攝影社", organization_type="Club", description="攝影交流",
                    applicant_position="社長", qualification="社團代表", contact_email="club@example.org",
                    verification_note="社團成立會議記錄")
        ident = self.post(4, "/creation", **body)["application_id"]
        self.post(4, f"/creation/{ident}/withdraw")
        ident = self.post(4, "/creation", **body)["application_id"]
        self.post(3, f"/creation/{ident}/review", status="Approved")
        with closing(db.connect()) as conn:
            result = conn.execute("""SELECT a.status,o.organization_type,m.member_role
                FROM organization_application a JOIN organization o USING(organization_id)
                JOIN organization_member m USING(organization_id,user_id)
                WHERE application_id=?""", (ident,)).fetchone()
            self.assertEqual(tuple(result), ("Approved", "Club", "Manager"))

    def change_membership(self, uid, action):
        return api.dispatch("POST", f"/api/organizations/1/membership/{action}",
                            {}, {}, self.tokens[uid])[0]

    def test_last_manager_cannot_resign_leave_or_be_deactivated(self):
        with closing(db.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            api.set_membership(conn, 1, 4, "Manager", "Active", 2)
            # A suspended account does not count as another effective Manager.
            conn.execute("UPDATE user_account SET account_status='Suspended' WHERE user_id=4")
        for action in ("resign", "leave"):
            with self.assertRaises(api.ApiError) as blocked:
                self.change_membership(2, action)
            self.assertEqual(blocked.exception.status, 409)
        with self.assertRaises(api.ApiError) as blocked:
            api.dispatch("POST", "/api/admin/accounts/status", {},
                         {"user_id": 2, "account_status": "Deactivated"}, self.tokens[3])
        self.assertEqual(blocked.exception.status, 409)
        with closing(db.connect()) as conn:
            row = conn.execute("""SELECT m.member_role,m.status,u.account_status
                FROM organization_member m JOIN user_account u USING(user_id)
                WHERE m.organization_id=1 AND m.user_id=2""").fetchone()
            self.assertEqual(tuple(row), ("Manager", "Active", "Active"))

    def test_simultaneous_departures_preserve_one_manager(self):
        with closing(db.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            api.set_membership(conn, 1, 4, "Manager", "Active", 2)
        barrier = threading.Barrier(2, timeout=5)

        def leave(uid):
            barrier.wait()
            try:
                return self.change_membership(uid, "leave")
            except api.ApiError as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(leave, uid) for uid in (2, 4)]
            self.assertEqual(sorted(job.result(timeout=10) for job in results), [200, 409])
        with closing(db.connect()) as conn:
            self.assertEqual([row[0] for row in conn.execute("""SELECT status
                FROM organization_member WHERE organization_id=1 AND user_id IN (2,4)
                ORDER BY status""")], ["Active", "Left"])
            self.assertEqual(conn.execute("""SELECT count(*) FROM membership_history
                WHERE organization_id=1 AND change_type='Left'""").fetchone()[0], 1)

    def test_manager_can_resign_and_rejoin_as_member(self):
        with closing(db.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            api.set_membership(conn, 1, 4, "Manager", "Active", 2)
        self.assertEqual(self.change_membership(4, "resign"), 200)
        self.assertEqual(self.change_membership(4, "leave"), 200)
        ident = self.submit_join()
        self.post(2, f"/membership/{ident}/review", status="Approved")
        with closing(db.connect()) as conn:
            row = conn.execute("""SELECT member_role,status FROM organization_member
                WHERE user_id=4 AND organization_id=1""").fetchone()
            self.assertEqual(tuple(row), ("Member", "Active"))
            history = conn.execute("""SELECT change_type FROM membership_history
                WHERE user_id=4 AND organization_id=1 ORDER BY history_id""").fetchall()
            self.assertEqual([row[0] for row in history], ["Joined", "Demoted", "Left", "Rejoined"])

    def closure_call(self, uid, suffix="", **body):
        return api.dispatch("POST", "/api/organization-closures" + suffix,
                            {}, body, self.tokens[uid])[1]

    def test_closure_blocks_unfinished_event_and_preserves_history(self):
        from test_event_usability import EventUsabilityTests

        join_id = self.submit_join()
        fixture = EventUsabilityTests.payload(self, organization_id=1)
        event = api.dispatch("POST", "/api/events", {}, fixture, self.tokens[2])[1]["event"]
        draft = api.dispatch("POST", "/api/events", {}, {**fixture, "status": "Draft"}, self.tokens[2])[1]["event"]
        closure = self.closure_call(2, organization_id=1, reason="學期結束")["request_id"]
        review = f"/{closure}/review"
        for call in (
            lambda: self.closure_call(2, organization_id=1, reason="重複申請"),
            lambda: self.closure_call(3, review, status="Approved"),
            lambda: self.post(2, f"/membership/{join_id}/review", status="Approved"),
            lambda: api.dispatch("POST", f"/api/events/{draft['event_id']}/status", {},
                                 {"status": "Published"}, self.tokens[2]),
        ):
            with self.assertRaises(api.ApiError) as blocked:
                call()
            self.assertEqual(blocked.exception.status, 409)
        api.dispatch("POST", f"/api/events/{event['event_id']}/status", {},
                     {"status": "Cancelled"}, self.tokens[2])
        # A seed event may also be scheduled in the future.
        with closing(db.connect()) as conn:
            remaining = [row[0] for row in conn.execute("""SELECT event_id FROM event
                WHERE organization_id=1 AND status='Published' AND end_time>?""", (api.stamp(api.now()),))]
        for eid in remaining:
            api.dispatch("POST", f"/api/events/{eid}/status", {}, {"status": "Cancelled"}, self.tokens[2])
        self.closure_call(3, review, status="Approved")
        with closing(db.connect()) as conn:
            self.assertEqual(conn.execute("SELECT status FROM organization WHERE organization_id=1").fetchone()[0], "Closed")
            self.assertEqual(conn.execute("SELECT status FROM event WHERE event_id=?", (event["event_id"],)).fetchone()[0], "Cancelled")
            self.assertEqual(conn.execute("SELECT status FROM membership_application WHERE application_id=?", (join_id,)).fetchone()[0], "Rejected")
            self.assertIsNotNone(conn.execute("SELECT 1 FROM organization_member WHERE organization_id=1 AND user_id=2").fetchone())

    def test_closure_withdrawal_and_rejection_restore_organization(self):
        ident = self.closure_call(2, organization_id=1, reason="準備關閉")["request_id"]
        with self.assertRaises(api.ApiError) as denied:
            self.closure_call(4, f"/{ident}/withdraw")
        self.assertEqual(denied.exception.status, 403)
        self.closure_call(2, f"/{ident}/withdraw")
        ident = self.closure_call(2, organization_id=1, reason="重新申請")["request_id"]
        self.closure_call(3, f"/{ident}/review", status="Rejected", review_note="繼續營運")
        with closing(db.connect()) as conn:
            statuses = conn.execute("SELECT status FROM organization_closure_request ORDER BY request_id")
            self.assertEqual([row[0] for row in statuses], ["Withdrawn", "Rejected"])
            self.assertEqual(conn.execute("SELECT status FROM organization WHERE organization_id=1").fetchone()[0], "Approved")
