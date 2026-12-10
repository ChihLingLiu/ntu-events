import os
import tempfile
import unittest
from collections import deque
from contextlib import closing
from unittest.mock import patch

import api
import db
import signup


class SignupVerificationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.enter_patch(patch.dict(os.environ, {"NTU_DATA_DIR": self.folder.name}))
        self.enter_patch(patch.object(signup, "_challenges", {}))
        self.enter_patch(patch.object(signup, "_recent_sends", deque()))
        self.clock = self.enter_patch(patch("signup.time.monotonic", return_value=1000))
        self.mail = self.enter_patch(patch.object(signup, "send_code"))
        db.init_db()
        self.email = "verify@example.org"
        self.details = dict(email=self.email, user_name="測試", password="Test!2026abc")

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def post(self, path, data):
        return api.dispatch("POST", "/api/" + path, {}, data, None)

    def request_code(self):
        status, data, headers = self.post("signup", self.details)
        self.assertEqual(status, 202)
        self.assertNotIn("Set-Cookie", headers)
        self.assertEqual(set(data), {"email", "challenge_id"})
        recipient, code = self.mail.call_args.args
        self.assertEqual(recipient, self.email)
        self.assertRegex(code, r"^[0-9]{6}$")
        return dict(challenge_id=data["challenge_id"], code=code)

    def test_one_time_verification(self):
        challenge = self.request_code()
        with closing(db.connect()) as conn:
            self.assertFalse(conn.execute("SELECT 1 FROM user_account WHERE email=?", (self.email,)).fetchone())
        with self.assertRaises(api.ApiError):
            self.post("login", self.details)
        status, data, headers = self.post("signup/verify", challenge)
        self.assertEqual(data["user"]["email"], self.email)
        self.assertIn("Set-Cookie", headers)
        with self.assertRaises(api.ApiError):
            self.post("signup/verify", challenge)

    def test_attempt_limit_and_resend(self):
        with patch("signup.secrets.randbelow", side_effect=[123, 456]):
            first = self.request_code()
            key = {"challenge_id": first["challenge_id"]}
            with self.assertRaisesRegex(api.ApiError, "頻繁"):
                self.post("signup/resend", key)
            for _ in range(5):
                with self.assertRaises(api.ApiError):
                    self.post("signup/verify", dict(key, code="111111"))
            with self.assertRaisesRegex(api.ApiError, "失效"):
                self.post("signup/verify", first)
            self.clock.return_value += 60
            self.post("signup/resend", key)
            with self.assertRaisesRegex(api.ApiError, "不正確"):
                self.post("signup/verify", first)
            self.assertEqual(self.post("signup/verify", dict(key, code="000456"))[0], 200)

    def test_expiry_and_delivery_failure(self):
        challenge = self.request_code()
        self.clock.return_value += 600
        with self.assertRaisesRegex(api.ApiError, "失效"):
            self.post("signup/verify", challenge)
        self.mail.side_effect = signup.SignupError(503, "寄送失敗")
        with self.assertRaisesRegex(api.ApiError, "寄送失敗"):
            self.post("signup", dict(self.details, email="other@example.org"))
        with closing(db.connect()) as conn:
            self.assertFalse(conn.execute("SELECT 1 FROM user_account WHERE email IN (?,?)",
                                         (self.email, "other@example.org")).fetchone())
