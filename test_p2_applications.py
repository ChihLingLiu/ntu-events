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
