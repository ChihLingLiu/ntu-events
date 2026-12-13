"""Corrupt behavior logs must not corrupt core transactions or valid restores."""
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import analytics
import api
import backup
import db
import server

class BehaviorIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env=patch.dict(os.environ,{'NTU_DATA_DIR':str(Path(self.temp.name)/'data')})
        self.env.start();self.addCleanup(self.env.stop)
        server.initialize()

    def test_corrupt_log_does_not_block_registration(self):
        now=datetime.now(analytics.TAIPEI).isoformat(timespec='seconds')
        key=f'log/{now}/'+ 'a'*32
        for value in [json.dumps(['view',[], 'a'*64]),'null',json.dumps(['view',1,{}])]:
            with self.subTest(value=value):
                with analytics._database() as store:store[key.encode()]=value.encode()
                with closing(db.connect()) as con:
                    con.execute('BEGIN IMMEDIATE')
                    e=api.Events(con,api.user_profile(con,1),None)
                    result=e.register(1)
                    self.assertEqual(result['event']['registration_status'],'Confirmed')
                    self.assertFalse(e.analytics_available)
                    with self.assertRaises(api.ApiError) as raised:e.browse({'sort':'popular'})
                    self.assertEqual(raised.exception.status,503)
                    con.rollback()

    def test_naive_timestamp_is_controlled_error(self):
        key='log/2026-12-01T00:00:00/'+'b'*32
        with analytics._database() as store:store[key.encode()]=json.dumps(['view',1,'a'*64]).encode()
        with self.assertRaises(ValueError):analytics.unique_views()

    def test_missing_behavior_store_refuses_backup(self):
        with patch.dict(os.environ,{'NTU_DATA_DIR':str(Path(self.temp.name)/'sql-only')}):
            db.init_db()
            out=Path(self.temp.name)/'missing.zip'
            with self.assertRaises((ValueError,OSError)):backup.backup(out)
            self.assertFalse(out.exists())

    def test_import_validates_before_writing(self):
        target=Path(self.temp.name)/'import'
        key='log/2026-12-01T00:00:00+08:00/'+'c'*32
        records={'seed/version':'1',key:json.dumps(['view',True,'a'*64])}
        with patch.dict(os.environ,{'NTU_DATA_DIR':str(target)}):
            with self.assertRaises(ValueError):analytics.import_log(records)
            self.assertFalse(target.exists())

    def test_incomplete_sql_schema_refuses_backup(self):
        directory=Path(self.temp.name)/'incomplete';directory.mkdir()
        records=analytics.export_log()
        with patch.dict(os.environ,{'NTU_DATA_DIR':str(directory)}):
            analytics.import_log(records)
            with closing(sqlite3.connect(directory/'events.sqlite3')) as con:
                con.execute('CREATE TABLE event (event_id INTEGER PRIMARY KEY)')
            out=Path(self.temp.name)/'incomplete.zip'
            with self.assertRaises(ValueError):backup.backup(out)
            self.assertFalse(out.exists())

    def test_restart_does_not_reseed_missing_behavior(self):
        directory=Path(os.environ['NTU_DATA_DIR'])
        held=Path(self.temp.name)/'held';held.mkdir()
        for path in directory.glob('behavior*'):
            path.rename(held/path.name)
        server.initialize()
        with self.assertRaises(ValueError):analytics.unique_views()
        self.assertFalse(list(directory.glob('behavior*')))
        with closing(db.connect()) as con:
            self.assertEqual(con.execute('SELECT count(*) FROM registration').fetchone()[0],14346)
        server.initialize(init_demo_behavior=True)
        self.assertEqual(len(analytics.export_log()),841)

    def test_restart_preserves_unversioned_behavior(self):
        with analytics._database() as store:del store[b'seed/version']
        with analytics._database() as store:before=dict(store)
        server.initialize()
        server.initialize(init_demo_behavior=True)
        with analytics._database() as store:self.assertEqual(dict(store),before)
        with self.assertRaises(ValueError):analytics.unique_views()

    def test_restore_rejects_corrupt_behavior_atomically(self):
        out=Path(self.temp.name)/'broken.zip';target=Path(self.temp.name)/'restored'
        with zipfile.ZipFile(Path(__file__).resolve().parent.parent/'demo-backup.zip') as old,zipfile.ZipFile(out,'w') as new:
            new.writestr('events.sqlite3',old.read('events.sqlite3'))
            new.writestr('behavior.json',json.dumps({'seed/version':'1','log/invalid':'[]'}))
        with self.assertRaises(ValueError):backup.restore(out,target)
        self.assertFalse(target.exists())

    def test_backup_restore_preserves_both_stores(self):
        before=analytics.export_log()
        archive=Path(self.temp.name)/'valid.zip';target=Path(self.temp.name)/'valid'
        backup.backup(archive);backup.restore(archive,target)
        with patch.dict(os.environ,{'NTU_DATA_DIR':str(target)}):
            self.assertEqual(analytics.export_log(),before)
            with closing(db.connect()) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM registration').fetchone()[0],14346)

if __name__=='__main__':unittest.main(verbosity=2)
