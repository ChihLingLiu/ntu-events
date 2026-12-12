"""Admin listings stay paged at scale; role boundaries for the platform administrator."""
import os, tempfile, unittest
from contextlib import closing
from unittest.mock import patch

import api, db, server

ADMIN, STUDENT, MANAGER, STUDENT2 = 3, 1, 2, 4


class AdminScaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {"NTU_DATA_DIR": cls.tmp.name})
        cls.env.start()
        server.initialize()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    def call(self, uid, method, path, query=None, body=None):
        with closing(db.connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            return api.route(api.Events(con, api.user_profile(con, uid), "visitor"), method, path, query or {}, body or {})

    def test_accounts_are_paged_with_total(self):
        first = self.call(ADMIN, "GET", "/api/admin/accounts", {"page_size": "10"})
        second = self.call(ADMIN, "GET", "/api/admin/accounts", {"page_size": "10", "page": "2"})
        self.assertEqual(len(first["accounts"]), 10)
        self.assertGreater(first["total"], 800)
        self.assertNotEqual(first["accounts"][0]["user_id"], second["accounts"][0]["user_id"])
        self.assertNotIn("password_hash", first["accounts"][0])
        filtered = self.call(ADMIN, "GET", "/api/admin/accounts", {"status": "Suspended"})
        self.assertEqual(filtered["total"], 0)

    def test_organizations_and_members_listing(self):
        orgs = self.call(ADMIN, "GET", "/api/admin/organizations", {"q": "管院"})["organizations"]
        self.assertEqual([o["organization_name"] for o in orgs], ["台大管院學生會"])
        self.assertEqual((orgs[0]["manager_count"], orgs[0]["member_count"]), (1, 2))
        members = self.call(ADMIN, "GET", "/api/admin/organizations/1/members")["members"]
        self.assertEqual(members[0]["member_role"], "Manager")

    def test_unified_review_inbox(self):
        self.call(STUDENT2, "POST", "/api/organization-applications/creation", body=dict(
            organization_name="攝影社", organization_type="Club", description="拍照", applicant_position="社長",
            qualification="創社", contact_email="s2@ntu.example", verification_note="社團博覽會"))
        inbox = self.call(ADMIN, "GET", "/api/admin/applications", {"status": "Pending"})
        self.assertEqual([(a["kind"], a["organization_name"]) for a in inbox["applications"]], [("creation", "攝影社")])
        self.assertEqual(self.call(ADMIN, "GET", "/api/admin/applications", {"kind": "closure"})["total"], 0)
        with self.assertRaises(api.ApiError):
            self.call(STUDENT, "GET", "/api/admin/applications")

    def test_admin_does_not_create_or_favorite(self):
        with self.assertRaises(api.ApiError) as created:
            self.call(ADMIN, "POST", "/api/events", body={"title": "x"})
        self.assertEqual(created.exception.status, 403)
        with self.assertRaises(api.ApiError) as saved:
            self.call(ADMIN, "POST", "/api/events/2/favorite", body={"active": True})
        self.assertEqual(saved.exception.status, 403)

    def test_spotlight_skips_own_events(self):
        spot = self.call(STUDENT, "GET", "/api/spotlight")
        self.assertIn(spot["reason"], ("almost_full", "popular", "upcoming"))
        if spot["event"]:
            self.assertNotEqual(spot["event"]["created_by"], STUDENT)
            self.assertEqual(spot["event"]["status"], "Published")

    def test_profile_reports_manager_count(self):
        self.assertEqual(self.call(MANAGER, "GET", "/api/me")["user"]["organizations"][0]["manager_count"], 1)

    def test_organiser_removes_attendee_but_admin_cannot(self):
        with closing(db.connect()) as con:
            eid, uid = con.execute("""SELECT r.event_id,r.user_id FROM registration r JOIN event e USING(event_id)
                WHERE e.organization_id=1 AND e.status='Published' AND e.end_time>? AND r.status='Confirmed'
                ORDER BY e.start_time LIMIT 1""", (api.stamp(api.now()),)).fetchone()
        path = f"/api/events/{eid}/attendees/{uid}/remove"
        for actor in (ADMIN, STUDENT2):
            with self.subTest(actor=actor), self.assertRaises(api.ApiError) as denied:
                self.call(actor, "POST", path)
            self.assertEqual(denied.exception.status, 403)
        before = self.call(MANAGER, "GET", f"/api/events/{eid}")["event"]["confirmed_count"]
        after = self.call(MANAGER, "POST", path)["event"]["confirmed_count"]
        self.assertEqual(after, before - 1)
        with closing(db.connect()) as con:
            self.assertEqual(con.execute("SELECT status FROM registration WHERE event_id=? AND user_id=?",
                                         (eid, uid)).fetchone()[0], "Cancelled")
        with self.assertRaises(api.ApiError):
            self.call(MANAGER, "POST", path)

    def test_user_can_rename(self):
        user = self.call(STUDENT2, "POST", "/api/profile", body={"user_name": "  新名字  "})["user"]
        self.assertEqual(user["user_name"], "新名字")
        with self.assertRaises(api.ApiError):
            self.call(STUDENT2, "POST", "/api/profile", body={"user_name": ""})
        self.call(STUDENT2, "POST", "/api/profile", body={"user_name": "學生二號"})

    def test_organization_status_transitions(self):
        body = {"organization_name": "台大管院學生會", "description": ""}
        with self.assertRaises(api.ApiError) as back:
            self.call(ADMIN, "PUT", "/api/admin/organizations/1", body={**body, "status": "Pending"})
        self.assertEqual(back.exception.status, 409)
        self.call(ADMIN, "PUT", "/api/admin/organizations/1", body={**body, "status": "Suspended"})
        self.call(ADMIN, "PUT", "/api/admin/organizations/1", body={**body, "status": "Approved"})
        with self.assertRaises(api.ApiError):
            self.call(ADMIN, "POST", "/api/admin/organizations", body={"organization_name": "新社", "status": "Suspended"})

    def test_last_manager_cannot_be_suspended(self):
        with self.assertRaises(api.ApiError) as blocked:
            self.call(ADMIN, "POST", "/api/admin/accounts/status", body={"user_id": 5, "account_status": "Suspended"})
        self.assertEqual(blocked.exception.status, 409)

    def test_other_category_exists_once(self):
        server.initialize()
        names = [c["category_name"] for c in self.call(STUDENT, "GET", "/api/meta")["categories"]]
        self.assertEqual(names.count("其他"), 1)


if __name__ == "__main__":
    unittest.main()
