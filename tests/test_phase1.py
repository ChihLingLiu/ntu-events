"""Phase 1 contracts; every write targets a temporary database."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import db
from migrations import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parent.parent
NEW_TABLES = {'organization_application', 'membership_application',
              'organization_closure_request', 'membership_history', 'event_cancellation'}


class Phase1Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'NTU_DATA_DIR': self.temp.name, 'NTU_SEED_DATE': '2026-12-03'})
        env.start(); self.addCleanup(env.stop)

    def legacy(self, version=3):
        schema = (ROOT/'tests/fixtures/schema-v3.sql').read_text()
        if version < 3:
            schema = schema.split('-- Optional per-event public identity')[0]
        if version == 1:
            schema = schema.replace(' ON UPDATE RESTRICT', '')
        with closing(db.connect()) as c, c:
            c.executescript(schema)
            db._seed(c)
            c.execute(f'PRAGMA user_version={version}')

    def snapshot(self, c):
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {n: ([r[1] for r in c.execute(f'PRAGMA table_info("{n}")')],
                    [tuple(r) for r in c.execute(f'SELECT * FROM "{n}" ORDER BY rowid')]) for n in names}

    def test_new_schema_supports_phase2(self):
        db.init_db()
        with closing(db.connect()) as c:
            names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue(NEW_TABLES <= names, NEW_TABLES - names)
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
            self.assertIn('status', [r[1] for r in c.execute('PRAGMA table_info(organization_member)')])

    def test_v4_additive_upgrade_preserves_all_rows_and_schema(self):
        with closing(db.connect()) as c, c:
            c.executescript((ROOT/'sql'/'schema.sql').read_text() + '\n' + (ROOT/'sql'/'integrity.sql').read_text())
            db._seed(c)
            from migrations import _baseline
            _baseline(c)
            c.execute('CREATE VIEW custom_v4 AS SELECT event_id FROM event')
            c.execute('PRAGMA user_version=4')
            before = self.snapshot(c)
        db.init_db(); db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(self.snapshot(c), before)
            self.assertEqual(c.execute('SELECT count(*) FROM custom_v4').fetchone()[0], 136)
            self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchall())
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(c.execute('PRAGMA foreign_keys').fetchone()[0], 1)

    def test_v4_missing_required_guard_rolls_back_upgrade(self):
        with closing(db.connect()) as c, c:
            c.executescript((ROOT/'sql'/'schema.sql').read_text() + '\n' + (ROOT/'sql'/'integrity.sql').read_text())
            c.execute('DROP TRIGGER membership_preserve')
            c.execute('PRAGMA user_version=4')
            before = self.snapshot(c)
        with self.assertRaisesRegex(ValueError, 'membership_preserve'):
            db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 4)
            self.assertEqual(self.snapshot(c), before)
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='account_preserve'").fetchone())

    def test_future_version_rejected_without_changes(self):
        self.legacy()
        with closing(db.connect()) as c, c:
            c.execute('PRAGMA user_version=999')
            before = self.snapshot(c)
        with self.assertRaisesRegex(ValueError, '版本'):
            db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 999)
            self.assertEqual(before, self.snapshot(c))

    def test_legacy_rows_preserved_and_upgrade_idempotent(self):
        for version in (1, 2, 3):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'NTU_DATA_DIR': d}):
                self.legacy(version)
                with closing(db.connect()) as c:
                    before = self.snapshot(c)
                db.init_db(); db.init_db()
                with closing(db.connect()) as c:
                    self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                    for name, (columns, rows) in before.items():
                        cols = ','.join('"'+x+'"' for x in columns)
                        self.assertEqual(rows, [tuple(r) for r in c.execute(f'SELECT {cols} FROM "{name}" ORDER BY rowid')])
                    self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchall())
                    self.assertEqual(c.execute('SELECT count(*) FROM membership_history').fetchone()[0], 4)

    def test_duplicate_names_abort_upgrade_without_partial_changes(self):
        self.legacy()
        with closing(db.connect()) as c, c:
            c.execute("INSERT INTO organization VALUES(99,' 台大管院學生會 ','duplicate','2026-01-01T00:00:00','Pending')")
            before = self.snapshot(c)
        with self.assertRaises((ValueError, sqlite3.IntegrityError)):
            db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertEqual(before, self.snapshot(c))

    def test_unversioned_nonempty_db_refuses_seed(self):
        with closing(db.connect()) as c, c:
            c.execute('CREATE TABLE unrelated (id INTEGER PRIMARY KEY)')
            c.execute('INSERT INTO unrelated VALUES(7)')
        with self.assertRaisesRegex(ValueError, '版本'):
            db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual([r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")], ['unrelated'])


    def test_late_migration_failure_restores_data_schema_and_version(self):
        self.legacy()
        with closing(db.connect()) as c, c:
            c.execute('CREATE INDEX custom_title ON event(title)')
            c.execute('CREATE VIEW custom_events AS SELECT event_id,title FROM event')
            c.execute('CREATE TRIGGER custom_user_update AFTER UPDATE ON user_account BEGIN SELECT 1; END')
            before = self.snapshot(c)
            objects = [tuple(r) for r in c.execute('SELECT type,name,sql FROM sqlite_master ORDER BY name')]
        from migrations import migrate
        with closing(db.connect()) as c:
            with patch('migrations._baseline', side_effect=RuntimeError('late migration failure')):
                with self.assertRaisesRegex(RuntimeError, 'late migration'):
                    migrate(c)
            self.assertEqual(c.execute('PRAGMA foreign_keys').fetchone()[0],1)
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],3)
            self.assertEqual(self.snapshot(c),before)
            self.assertEqual([tuple(r) for r in c.execute('SELECT type,name,sql FROM sqlite_master ORDER BY name')],objects)
        db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM custom_events').fetchone()[0],136)
            self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('custom_title','custom_user_update')").fetchone()[0],2)

    def test_legacy_application_values_are_preserved_without_invented_type(self):
        self.legacy()
        with closing(db.connect()) as c, c:
            c.execute("INSERT INTO organization_request(user_id,organization_name,reason,status,created_at,reviewed_at,reviewed_by,review_note) VALUES(4,'old','old','Rejected','2026-01-01T00:00:00','2026-01-02T00:00:00',4,'')")
            old = tuple(c.execute('SELECT * FROM organization_request').fetchone())
        db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(tuple(c.execute('SELECT * FROM organization_request').fetchone()),old)
            self.assertEqual(c.execute('SELECT count(*) FROM organization_application').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT count(*) FROM membership_application').fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM membership_history WHERE change_type<>'Baseline'").fetchone()[0],0)

    def test_unknown_columns_refuse_to_discard_data(self):
        self.legacy()
        with closing(db.connect()) as c, c:
            c.execute('ALTER TABLE event ADD COLUMN private_notes TEXT')
            c.execute("UPDATE event SET private_notes='keep me' WHERE event_id=1")
        with self.assertRaisesRegex(ValueError,'欄位'):db.init_db()
        with closing(db.connect()) as c:
            self.assertEqual(c.execute('SELECT private_notes FROM event WHERE event_id=1').fetchone()[0],'keep me')
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],3)

    def test_backup_validates_legacy_and_new_versions(self):
        import backup
        self.legacy()
        with closing(db.connect()) as c:backup.validate_sql(c)
        db.init_db()
        with closing(db.connect()) as c, c:
            backup.validate_sql(c)
            c.execute('PRAGMA user_version=99')
            with self.assertRaisesRegex(ValueError,'版本'):backup.validate_sql(c)


class Phase1IntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {'NTU_DATA_DIR': cls.temp.name})
        env.start(); cls.addClassCleanup(env.stop)
        db.init_db()

    def setUp(self):
        self.c = db.connect(); self.addCleanup(self.c.close)
        self.c.execute('BEGIN IMMEDIATE'); self.addCleanup(self.c.rollback)

    def insert(self, table, **values):
        columns = ','.join(values)
        return self.c.execute(f'INSERT INTO {table} ({columns}) VALUES ({",".join("?" for _ in values)})', tuple(values.values())).lastrowid

    def application(self, **extra):
        values = dict(user_id=4,organization_name='測試新社團',organization_type='Club',description='test',
                      applicant_position='代表',qualification='可查核資料',contact_email='user@example.org',
                      created_at='2026-12-01T00:00:00')
        values.update(extra)
        return self.insert('organization_application', **values)

    def test_review_state_constraints_and_terminal_history(self):
        ident = self.application()
        invalid = [
            dict(status='Rejected',reviewed_at='2026-12-02T00:00:00',reviewed_by=3),
            dict(status='Rejected',reviewed_at='2026-12-02T00:00:00',reviewed_by=4,review_note='自審'),
            dict(status='Rejected',reviewed_at='2026-02-30T00:00:00',reviewed_by=3,review_note='錯誤日期'),
            dict(status='Rejected',reviewed_at='2026-11-30T00:00:00',reviewed_by=3,review_note='早於申請'),
            dict(status='Approved',reviewed_at='2026-12-02T00:00:00',reviewed_by=3),
            dict(status='Approved',organization_id=1),
            dict(status='Withdrawn'),
        ]
        for fields in invalid:
            with self.subTest(fields=fields), self.assertRaises(sqlite3.IntegrityError):
                self.c.execute('UPDATE organization_application SET '+','.join(f'{k}=?' for k in fields)+' WHERE application_id=?', (*fields.values(),ident))
        self.c.execute("UPDATE organization_application SET status='Withdrawn',withdrawn_at='2026-12-02T00:00:00' WHERE application_id=?", (ident,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute("UPDATE organization_application SET status='Pending',withdrawn_at=NULL WHERE application_id=?", (ident,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute('DELETE FROM organization_application WHERE application_id=?', (ident,))

    def test_pending_uniqueness_and_membership_domain(self):
        self.application()
        with self.assertRaises(sqlite3.IntegrityError): self.application(user_id=1,organization_name=' 測試新社團 ')
        values = dict(user_id=4,organization_id=1,application_type='Join',target_role='Member',created_at='2026-12-01T00:00:00')
        rid = self.insert('membership_application', **values)
        with self.assertRaises(sqlite3.IntegrityError): self.insert('membership_application', **{**values,'target_role':'Manager','qualification':'代表'})
        self.c.execute("UPDATE membership_application SET status='Rejected',reviewed_at='2026-12-02T00:00:00',reviewed_by=2,review_note='資格不足' WHERE application_id=?", (rid,))
        self.insert('membership_application', **values)
        with self.assertRaises(sqlite3.IntegrityError): self.insert('membership_application', **{**values,'user_id':1,'application_type':'Promotion'})
        with self.assertRaises(sqlite3.IntegrityError): self.insert('membership_application', **{**values,'user_id':1,'target_role':'Manager'})
        closure = dict(user_id=2,organization_id=1,reason='結束營運',created_at='2026-12-01T00:00:00')
        self.insert('organization_closure_request', **closure)
        with self.assertRaises(sqlite3.IntegrityError): self.insert('organization_closure_request', **{**closure,'user_id':4})

    def test_legacy_guards_reject_bad_dates_self_review_and_empty_reason(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert('organization_request',user_id=4,organization_name='legacy',reason='test',created_at='bad')
        rid = self.insert('organization_request',user_id=4,organization_name='legacy',reason='test',created_at='2026-12-01T00:00:00')
        for actor, note in ((4,'self'),(3,'')):
            with self.assertRaises(sqlite3.IntegrityError):
                self.c.execute("UPDATE organization_request SET status='Rejected',reviewed_at='2026-12-02T00:00:00',reviewed_by=?,review_note=? WHERE request_id=?",(actor,note,rid))

    def test_membership_history_atomic_soft_remove_and_rejoin(self):
        from memberships import set_membership
        import api
        original = self.c.execute('SELECT joined_at FROM organization_member WHERE organization_id=1 AND user_id=1').fetchone()[0]
        set_membership(self.c,1,1,'Member','Removed',3)
        self.assertFalse(api.user_profile(self.c,1)['organizations'])
        set_membership(self.c,1,1,'Manager','Active',3)
        self.assertFalse(set_membership(self.c,1,1,'Manager','Active',3))
        self.assertEqual(self.c.execute('SELECT joined_at FROM organization_member WHERE organization_id=1 AND user_id=1').fetchone()[0],original)
        self.assertEqual([r[0] for r in self.c.execute('SELECT change_type FROM membership_history WHERE organization_id=1 AND user_id=1 ORDER BY history_id')], ['Baseline','Removed','Rejoined'])
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute('DELETE FROM organization_member WHERE organization_id=1 AND user_id=1')
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute('UPDATE membership_history SET actor_id=3')
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute('DELETE FROM membership_history')
        with self.assertRaises(sqlite3.IntegrityError): set_membership(self.c,1,1,'Member','Active',999999)
        self.assertEqual(self.c.execute('SELECT member_role FROM organization_member WHERE organization_id=1 AND user_id=1').fetchone()[0], 'Manager')

    def test_history_rejects_unrelated_application(self):
        from memberships import set_membership
        rid = self.insert('membership_application',user_id=4,organization_id=1,application_type='Join',target_role='Member',created_at='2026-12-01T00:00:00')
        with self.assertRaises(sqlite3.IntegrityError):
            set_membership(self.c,1,1,'Manager','Active',3,membership_application_id=rid)

    def test_membership_application_target_cannot_be_swapped(self):
        rid = self.insert('membership_application',user_id=4,organization_id=1,application_type='Join',target_role='Member',created_at='2026-12-01T00:00:00')
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute('UPDATE membership_application SET organization_id=2 WHERE application_id=?',(rid,))

    def test_cancellation_metadata_preserves_history(self):
        values = dict(event_id=1,cancelled_by=2,cancelled_at='2026-12-03T00:00:00',reason='場地取消')
        with self.assertRaises(sqlite3.IntegrityError): self.insert('event_cancellation',**values)
        self.c.execute("UPDATE event SET status='Cancelled' WHERE event_id=1")
        self.insert('event_cancellation',**values)
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute('DELETE FROM event_cancellation WHERE event_id=1')

    def test_business_history_soft_delete_policy(self):
        # Use otherwise unreferenced records so FK RESTRICT alone cannot pass the test.
        uid = self.insert('user_account', user_name='Unused', email='unused@test.example',
                          password_hash='!', created_at='2026-12-01T00:00:00')
        oid = self.insert('organization', organization_name='Unused', status='Pending',
                          created_at='2026-12-01T00:00:00')
        rid = self.insert('organization_request', user_id=uid, organization_name='Unused request',
                          reason='test', created_at='2026-12-01T00:00:00')
        self.c.execute("UPDATE organization_request SET status='Rejected',reviewed_at='2026-12-02T00:00:00',reviewed_by=3,review_note='test' WHERE request_id=?", (rid,))
        for sql, ident in [('DELETE FROM user_account WHERE user_id=?',uid),
                           ('DELETE FROM organization WHERE organization_id=?',oid),
                           ('DELETE FROM organization_request WHERE request_id=?',rid),
                           ('DELETE FROM event WHERE event_id=?',1),
                           ('DELETE FROM registration WHERE registration_id=?',1)]:
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.c.execute(sql,(ident,))
        self.c.execute("UPDATE user_account SET account_status='Deactivated' WHERE user_id=?",(uid,))
        self.c.execute("UPDATE organization SET status='Closed' WHERE organization_id=?",(oid,))
        self.c.execute("UPDATE event SET status='Cancelled' WHERE event_id=1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute('DELETE FROM event WHERE event_id=1')
        self.c.execute('DELETE FROM favorite WHERE event_id=1')
        self.assertEqual(self.c.execute('SELECT count(*) FROM favorite WHERE event_id=1').fetchone()[0],0)
        draft = self.c.execute("SELECT event_id FROM event WHERE status='Draft' LIMIT 1").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute('DELETE FROM event WHERE event_id=?',(draft,))
        self.assertEqual(self.c.execute('PRAGMA recursive_triggers').fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute("INSERT OR REPLACE INTO user_account(user_id,user_name,email,password_hash,created_at) VALUES(?, 'replacement', 'unused@test.example', '!', '2026-12-01T00:00:00')", (uid,))
        self.assertEqual(self.c.execute('SELECT account_status FROM user_account WHERE user_id=?',(uid,)).fetchone()[0], 'Deactivated')

    def test_every_foreign_key_action(self):
        tables = [r[0] for r in self.c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        groups = []
        for t in tables:
            fks = self.c.execute(f'PRAGMA foreign_key_list("{t}")').fetchall()
            for ident in {r['id'] for r in fks}: groups.append([r for r in fks if r['id']==ident])
        self.assertEqual(len(groups),34)
        for group in groups:
            fk=group[0]
            self.assertEqual(fk['on_update'],'RESTRICT')
            self.assertIn(fk['on_delete'],('RESTRICT','CASCADE'))
            with self.subTest(parent=fk['table'],columns=[r['from'] for r in group]), closing(sqlite3.connect(':memory:')) as c:
                c.execute('PRAGMA foreign_keys=ON')
                cols=','.join('k'+str(i) for i in range(len(group))); defs=','.join('k'+str(i)+' INTEGER NOT NULL' for i in range(len(group)))
                values=','.join('1' for _ in group)
                c.execute(f'CREATE TABLE parent({defs},PRIMARY KEY({cols}))')
                c.execute(f"CREATE TABLE child({defs},FOREIGN KEY({cols}) REFERENCES parent({cols}) ON UPDATE {fk['on_update']} ON DELETE {fk['on_delete']})")
                c.execute(f'INSERT INTO parent VALUES({values})');c.execute(f'INSERT INTO child VALUES({values})')
                with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE parent SET k0=2')
                if fk['on_delete']=='RESTRICT':
                    with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM parent')
                else:
                    c.execute('DELETE FROM parent');self.assertEqual(c.execute('SELECT count(*) FROM child').fetchone()[0],0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
