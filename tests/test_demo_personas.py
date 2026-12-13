"""The demo-persona script leaves every business rule intact and is idempotent."""
import os, tempfile, unittest
from contextlib import closing
from unittest.mock import patch

import api, db, demo_personas


class DemoPersonaTests(unittest.TestCase):
    def test_personas_can_log_in_and_show_each_role(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"NTU_DATA_DIR": d}):
            demo_personas.main()
            demo_personas.main()  # second run is a no-op
            with closing(db.connect()) as con:
                status, body, _ = api.auth(con, "/api/login", {"email": "member7@ntu.example", "password": "Demo2026!"}, None)
                self.assertEqual(status, 200)
                self.assertEqual(body["user"]["organizations"][0]["member_role"], "Member")
                pending = con.execute("""SELECT application_type,count(*) FROM membership_application
                    WHERE status='Pending' GROUP BY 1 ORDER BY 1""").fetchall()
                self.assertEqual([tuple(r) for r in pending], [("Join", 1), ("Promotion", 1)])
                self.assertEqual(con.execute("SELECT count(*) FROM organization_application WHERE status='Pending'").fetchone()[0], 1)
                self.assertGreater(con.execute("SELECT count(*) FROM registration WHERE user_id=11 AND status='Confirmed'").fetchone()[0], 0)
                self.assertFalse(con.execute("PRAGMA foreign_key_check").fetchall())
                last_seat = con.execute("""SELECT count(*) FROM event e WHERE e.description LIKE '%示範加開場次%'
                    AND e.capacity - (SELECT count(*) FROM registration r WHERE r.event_id=e.event_id
                                      AND r.status='Confirmed') = 1""").fetchone()[0]
                self.assertEqual(last_seat, 5)
                ranked = api.route(api.Events(con, None, "v"), "GET", "/api/events",
                                   {"sort": "registrations", "page_size": "100"}, {})["events"]
                now = api.stamp(api.now())
                self.assertTrue(ranked and all(e["end_time"] >= now for e in ranked))


if __name__ == "__main__":
    unittest.main()
