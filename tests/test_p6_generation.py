import os
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, time
from pathlib import Path
from unittest.mock import patch

import analytics
import api
import backup
import db
import generate_data as generator
import server
from p6_validation import validate


class GenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.source = cls.root / "generated"
        cls.day = generator.DEFAULT_DATE
        cls.anchor = datetime.combine(cls.day, time())
        cls.report = generator.generate(cls.source, "small", generator.DEFAULT_SEED, cls.day)

    def test_profiles_and_verified_population(self):
        size = generator.SIZES["small"]
        report = self.report
        self.assertEqual(len(report["tables"]), 19)
        self.assertEqual(report["tables"]["user_account"], size.users)
        self.assertEqual(report["tables"]["organization_member"], size.members)
        self.assertGreater(report["tables"]["registration"], 10_000)
        self.assertEqual(report["integrity_check"], "ok")
        self.assertEqual(report["foreign_key_violations"], 0)
        self.assertTrue(report["violations"])
        self.assertFalse(any(report["violations"].values()))
        self.assertEqual(report["views"]["total"], size.views)
        self.assertGreater(report["views"]["recent_7_days"], 0)
        self.assertGreater(report["views"]["older"], 0)
        self.assertEqual(set(report["distribution"]["seat_utilization"]), {"empty", "partial", "full"})
        self.assertEqual(set(report["distribution"]["organization_closure_request"]),
                         {"Approved", "Pending", "Rejected", "Withdrawn"})
        self.assertFalse((self.source / ".p6-incomplete").exists())

    def test_same_seed_reproduces_logical_content(self):
        repeated = generator.generate(self.root / "repeat", "small", generator.DEFAULT_SEED, self.day)
        self.assertEqual(repeated["relational_sha256"], self.report["relational_sha256"])
        self.assertEqual(repeated["views"]["logical_sha256_sum"], self.report["views"]["logical_sha256_sum"])
        self.assertEqual(repeated["distribution"], self.report["distribution"])

    def test_refuses_existing_and_protected_data(self):
        path = self.source / "p6-manifest.json"
        before = path.read_bytes()
        with self.assertRaises(FileExistsError):
            generator.generate(self.source, "small", generator.DEFAULT_SEED, self.day)
        self.assertEqual(path.read_bytes(), before)
        with patch.dict(os.environ, {"NTU_DATA_DIR": str(self.source)}):
            with self.assertRaisesRegex(ValueError, "正式資料目錄"):
                generator.generate(self.source / "nested", "small", generator.DEFAULT_SEED, self.day)
        with self.assertRaisesRegex(ValueError, "正式資料目錄"):
            generator.generate(db.ROOT / "data" / "nested", "small", generator.DEFAULT_SEED, self.day)

    def test_interrupted_build_has_no_completion_manifest(self):
        target = self.root / "interrupted"
        with patch.object(generator, "write_views", side_effect=OSError("simulated disk failure")):
            with self.assertRaisesRegex(OSError, "simulated disk failure"):
                generator.generate(target, "small", generator.DEFAULT_SEED, self.day)
        self.assertTrue((target / ".p6-incomplete").is_file())
        self.assertFalse((target / "p6-manifest.json").exists())

    def test_portable_backup_restore_and_application_ranking(self):
        archive = self.root / "small.zip"
        restored = self.root / "restored"
        with patch.dict(os.environ, {"NTU_DATA_DIR": str(self.source)}):
            backup.backup(archive)
        backup.restore(archive, restored)
        report = validate(restored, self.anchor)
        self.assertEqual(report["relational_sha256"], self.report["relational_sha256"])
        self.assertEqual(report["views"]["logical_sha256_sum"], self.report["views"]["logical_sha256_sum"])
        # 排行視窗也固定在資料產生的基準時間，避免測試隨實際日期推移而失效。
        original_window = analytics.window
        anchored = self.anchor.replace(tzinfo=db.TAIPEI)
        def fixed_window(days=analytics.RANKING_DAYS, at=None, *, rolling=False):
            return original_window(days, at or anchored, rolling=rolling)
        with patch.dict(os.environ, {"NTU_DATA_DIR": str(restored)}), patch.object(api, "now", return_value=self.anchor), \
                patch.object(analytics, "window", fixed_window):
            server.initialize()
            status, result, _ = api.dispatch("GET", "/api/events", {"sort": "popular"}, {}, None)
            self.assertEqual(status, 200)
            self.assertTrue(any(event["view_count"] > 0 for event in result["events"]))
        # Inject an orphan view into the restored copy and verify the cross-store audit rejects it.
        with analytics._database(directory=restored) as store:
            key, payload = analytics.log_entry("view", 999999, "u:1",
                                               self.anchor.replace(tzinfo=db.TAIPEI), "f" * 32)
            store[key.encode()] = payload
        with self.assertRaisesRegex(ValueError, "參照不合法"):
            validate(restored, self.anchor)

    def test_snapshot_preserves_former_member_registrations(self):
        with closing(db.connect(self.source)) as conn:
            historical = conn.execute("""SELECT count(*) FROM registration r JOIN event e USING(event_id)
                JOIN event_audience a USING(event_id)
                JOIN organization_member m ON m.organization_id=e.organization_id AND m.user_id=r.user_id
                WHERE m.status='Left'""").fetchone()[0]
        self.assertGreater(historical, 0)


if __name__ == "__main__":
    unittest.main()
