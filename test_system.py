"""Exercise the real HTTP, authentication and persistence boundaries using disposable data."""
import http.cookiejar
import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import analytics
import db
import server


class Client:
    def __init__(self, origin):
        self.origin = origin
        self.browser = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, path, method="GET", data=None, headers=None):
        req = Request(self.origin + path, method=method, headers={
            "Content-Type": "application/json", **(headers or {})},
            data=json.dumps(data or {}).encode() if method != "GET" else None)
        try:
            response = self.browser.open(req, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def ok(self, path, method="GET", data=None):
        status, body = self.request(path, method, data)
        if not 200 <= status < 300:
            raise AssertionError(f"{method} {path}: {status} {body}")
        return body

    def signup(self, email, name, password):
        with patch("signup.send_code") as mail:
            result = self.ok("/api/signup", "POST", dict(email=email, user_name=name, password=password))
        recipient, code = mail.call_args.args
        assert recipient == email
        return self.ok("/api/signup/verify", "POST", dict(challenge_id=result["challenge_id"], code=code))

    def login(self, name):
        self.ok("/api/login", "POST", {"email": name + "@ntu.example", "password": "Demo2026!"})
        return self


class QuietHandler(server.Handler):
    def log_message(self, *args):
        pass


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for name, empty in (("_challenges", {}), ("_recent_sends", deque())):
            isolate = patch("signup." + name, empty)
            isolate.start()
            cls.addClassCleanup(isolate.stop)
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        old = os.environ.get("NTU_DATA_DIR")
        os.environ["NTU_DATA_DIR"] = cls.temp.name
        cls.addClassCleanup(lambda: os.environ.pop("NTU_DATA_DIR", None) if old is None
                            else os.environ.update(NTU_DATA_DIR=old))
        server.initialize()
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        cls.addClassCleanup(http.server_close)
        cls.addClassCleanup(http.shutdown)
        cls.origin = f"http://127.0.0.1:{http.server_port}"

    def client(self):
        return Client(self.origin)

    def test_capacity_race_cancel_and_rejoin(self):
        a, b = self.client().login("student"), self.client().login("student2")
        gate = threading.Barrier(2)
        path = "/api/events/1/register"

        def claim(client):
            gate.wait()
            return client.request(path, "POST")

        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(claim, [a, b]))
        self.assertEqual(sum(200 <= status < 300 for status, _ in responses), 1, responses)
        self.assertTrue(any(400 <= status < 500 for status, _ in responses), responses)
        winner = a if responses[0][0] < 300 else b
        winner.ok("/api/events/1/cancel-registration", "POST")
        winner.ok(path, "POST")
        with closing(db.connect()) as con:
            self.assertEqual(tuple(con.execute("SELECT count(*),sum(status='Confirmed') FROM registration WHERE event_id=1").fetchone()), (1, 1))

    def test_accounts_favorites_and_permissions(self):
        browser = self.client()
        self.assertIn(browser.request("/api/admin")[0], (401, 403))
        browser.signup("reader@example.org", "測試讀者", "Test!2026abc")
        browser.ok("/api/login", "POST", {"email": "reader@example.org", "password": "Test!2026abc"})
        self.assertEqual(browser.request("/api/admin")[0], 403)
        browser.ok("/api/events/1/favorite", "POST", {"active": True})
        self.assertIn(1, [e["event_id"] for e in browser.ok("/api/mine")["favorites"]])
        browser.ok("/api/events/1/favorite", "POST", {"active": False})
        self.assertNotIn(1, [e["event_id"] for e in browser.ok("/api/mine")["favorites"]])
        status, _ = browser.request("/api/logout", "POST", {}, {"Origin": "https://elsewhere.example"})
        self.assertEqual(status, 403)
        second = self.client()
        second.ok("/api/login", "POST", {"email":"reader@example.org", "password":"Test!2026abc"})
        browser.ok("/api/password", "POST", {"current_password":"Test!2026abc","new_password":"NewDemo2026!"})
        self.assertIsNone(second.ok("/api/me")["user"])
        self.assertIsNotNone(browser.ok("/api/me")["user"])
        browser.ok("/api/logout", "POST")
        self.assertIsNone(browser.ok("/api/me")["user"])

    def test_publish_manage_moderate(self):
        manager, student, admin = [self.client().login(x) for x in ("manager", "student", "admin")]
        now = datetime.now(analytics.TAIPEI).replace(tzinfo=None, microsecond=0)
        meta = manager.ok("/api/meta")
        payload = dict(title="HTTP 測試講座", description="資料庫設計與活動實務", status="Published",
                       registration_start=str((now-timedelta(days=1)).isoformat()),
                       registration_end=(now+timedelta(days=1)).isoformat(), start_time=(now+timedelta(days=2)).isoformat(),
                       end_time=(now+timedelta(days=2,hours=1)).isoformat(), location_type="Physical",
                       venue_id=meta["venues"][0]["venue_id"], registration_type="Internal", capacity=8,
                       organization_id=1, category_ids=[meta["categories"][0]["category_id"]])
        self.assertEqual(student.request("/api/events", "POST", payload)[0], 403)
        event = manager.ok("/api/events", "POST", payload)["event"]
        path = f"/api/events/{event['event_id']}"
        self.assertEqual(student.request(path, "PUT", payload)[0], 403)
        manager.ok(path, "PUT", {**payload, "title": "活動已更新"})
        student.ok(path + "/register", "POST")
        roster = manager.ok(path + "/attendees")["attendees"]
        self.assertEqual([x["email"] for x in roster], ["student@ntu.example"])
        self.assertEqual(student.request(path + "/attendees")[0], 403)
        records = admin.ok("/api/admin/activity?email=student%40ntu.example")
        self.assertIn(event["event_id"], [e["event_id"] for e in records["registrations"]])
        before = admin.ok("/api/admin")["analytics"]
        self.assertTrue(all(key in before for key in ("category_stats","organization_stats","capacity_stats","activity_summary","behavior")))
        admin.ok(path + "/status", "POST", {"status": "Removed"})
        self.assertFalse(any(e["event_id"] == event["event_id"] for e in student.ok("/api/events")["events"]))
        self.assertTrue(any(e["event_id"] == event["event_id"] for e in student.ok("/api/mine")["registrations"]))
        self.assertGreaterEqual(student.request(path + "/register", "POST")[0], 400)

    def test_behavior_deduplication_and_seed(self):
        client = self.client().login("student")
        before = analytics.view_counts().get(1, 0)
        client.ok("/api/events/1")
        client.ok("/api/events/1")
        self.assertEqual(analytics.view_counts().get(1, 0), before + 1)
        logged = analytics.analytics_summary()["views"]
        client.ok("/api/events/1?refresh=1")
        self.assertEqual(analytics.analytics_summary()["views"], logged)
        client.ok("/api/events?q=NoSQLDemo")
        self.assertTrue(any(r["term"] == "NoSQLDemo" for r in analytics.search_terms()))
        with closing(db.connect()) as con:
            self.assertFalse(con.execute("PRAGMA foreign_key_check").fetchall())
            self.assertGreaterEqual(con.execute("SELECT count(*) FROM registration").fetchone()[0], 10000)
            external = con.execute("SELECT event_id FROM event WHERE status='Published' AND registration_type='External' LIMIT 1").fetchone()[0]
        code, _ = self.client().login("student2").request(f"/api/events/{external}/register", "POST")
        self.assertTrue(400 <= code < 500)

    def test_admin_delegation_and_revocation(self):
        admin, student = self.client().login("admin"), self.client().login("student2")
        admin.ok("/api/admin/organizations", "POST", {"organization_name":"策展測試社","status":"Pending"})
        org = next(o for o in admin.ok("/api/admin")["organizations"] if o["organization_name"]=="策展測試社")
        ident = org["organization_id"]
        admin.ok(f"/api/admin/organizations/{ident}", "PUT", {**org, "status":"Approved"})
        grant = {"organization_id":ident, "email":"student2@ntu.example", "member_role":"Manager"}
        admin.ok("/api/admin/members", "POST", grant)
        self.assertTrue(any(o["organization_id"]==ident and o["member_role"]=="Manager"
                            for o in student.ok("/api/me")["user"]["organizations"]))
        admin.ok("/api/admin/members","POST",{**grant, "member_role":"Remove"})
        self.assertFalse(any(o["organization_id"]==ident for o in student.ok("/api/me")["user"]["organizations"]))
        admin.ok("/api/admin/categories","POST",{"category_name":"專題測試", "is_active":True})
        cat = next(c for c in student.ok("/api/meta")["categories"] if c["category_name"]=="專題測試")
        admin.ok(f"/api/admin/categories/{cat['category_id']}","PUT",{"category_name":"專題測試","is_active":False})
        self.assertNotIn("專題測試", [c["category_name"] for c in student.ok("/api/meta")["categories"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
