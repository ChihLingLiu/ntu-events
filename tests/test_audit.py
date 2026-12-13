"""Regression coverage for the audit; all persistence is disposable."""
import os
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
import analytics
import api
import backup
import db
from test_system import PlatformTests


class AuditTests(PlatformTests):
    def create_event(self, capacity=1):
        manager = self.client().login('manager')
        t = api.now().replace(microsecond=0)
        payload = dict(title='隔離競爭測試', description='audit', status='Published',
            registration_start=api.stamp(t-timedelta(days=1)), registration_end=api.stamp(t+timedelta(days=1)),
            start_time=api.stamp(t+timedelta(days=2)), end_time=api.stamp(t+timedelta(days=2,hours=1)),
            location_type='Physical', venue_id=1, registration_type='Internal', capacity=capacity,
            organization_id=1, category_ids=[1])
        event = manager.ok('/api/events','POST',payload)['event']
        return manager, '/api/events/'+str(event['event_id']), payload

    def race(self, calls):
        barrier = threading.Barrier(len(calls))
        def invoke(call):
            barrier.wait()
            return call()
        with ThreadPoolExecutor(len(calls)) as pool:
            return list(pool.map(invoke,calls))

    def test_repeated_many_client_races(self):
        clients=[]
        for i in range(6):
            c=self.client()
            c.signup(f'race{i}@test.example',f'race{i}','Race2026!')
            clients.append(c)
        for _ in range(5):
            _, path, _ = self.create_event(2)
            result=self.race([lambda c=c: c.request(path+'/register','POST') for c in clients])
            self.assertEqual(sum(code==200 for code,_ in result),2,result)
            with closing(db.connect()) as con:
                self.assertEqual(con.execute("SELECT count(*) FROM registration WHERE event_id=? AND status='Confirmed'",(int(path.split('/')[-1]),)).fetchone()[0],2)

    def test_duplicate_cancel_capacity_and_status_races(self):
        manager,path,payload=self.create_event(2)
        a,b=self.client().login('student'),self.client().login('student2')
        result=self.race([lambda: a.request(path+'/register','POST') for _ in range(3)])
        self.assertTrue(all(code==200 for code,_ in result))
        self.race([lambda: b.request(path+'/register','POST'),lambda: manager.request(path,'PUT',{**payload,'capacity':1})])
        e=manager.ok(path+'?refresh=1')['event'];self.assertLessEqual(e['confirmed_count'],e['capacity'])
        self.race([lambda:a.request(path+'/cancel-registration','POST'),lambda:b.request(path+'/register','POST')])
        e=manager.ok(path+'?refresh=1')['event'];self.assertLessEqual(e['confirmed_count'],e['capacity'])
        self.race([lambda:a.request(path+'/register','POST'),lambda:manager.request(path+'/status','POST',{'status':'Cancelled'})])
        self.assertEqual(a.request(path+'/register','POST')[0],409)
        self.assertEqual(manager.ok(path+'?refresh=1')['event']['status'],'Cancelled')

    def test_invalid_registration_states_and_identity(self):
        manager,path,payload=self.create_event()
        student=self.client().login('student')
        for status in ['Draft','Cancelled','Removed']:
            _,path,_=self.create_event()
            actor=self.client().login('admin') if status=='Removed' else manager
            actor.ok(path+'/status','POST',{'status':status})
            self.assertEqual(student.request(path+'/register','POST')[0],409)
        _,path,payload=self.create_event()
        manager.ok(path,'PUT',{**payload,'registration_start':api.stamp(api.now()+timedelta(hours=1))})
        self.assertEqual(student.request(path+'/register','POST')[0],409)
        manager.ok(path,'PUT',payload)
        student.ok(path+'/register','POST',{'user_id':4})
        with closing(db.connect()) as con,con:
            con.execute("UPDATE user_account SET account_status='Deactivated' WHERE user_id=1")
        try:
            self.assertEqual(student.request(path+'/register','POST')[0],401)
            with closing(db.connect()) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM registration WHERE user_id=1 AND event_id=?',(int(path.split('/')[-1]),)).fetchone()[0],1)
        finally:
            with closing(db.connect()) as con,con:con.execute("UPDATE user_account SET account_status='Active' WHERE user_id=1")

    def test_nosql_outage_and_filtering(self):
        client=self.client().login('student')
        _,path,_=self.create_event()
        with patch('analytics.view_counts',side_effect=OSError('unavailable')):
            self.assertEqual(client.request('/api/events?sort=popular')[0],503)
            self.assertEqual(client.request(path+'/register','POST')[0],200)
            client.ok(path+'/cancel-registration','POST')
        with patch('analytics.record_view',side_effect=OSError('unavailable')):
            self.assertFalse(client.ok('/api/events/1')['analytics_available'])
        analytics.record_view(999999,'orphan')
        self.assertNotIn(999999,[e['event_id'] for e in client.ok('/api/events?sort=popular&page_size=100')['events']])

    def test_favorites_idempotent_and_search(self):
        c=self.client().login('student')
        for _ in range(2):c.ok('/api/events/1/favorite','POST',{'active':True})
        with closing(db.connect()) as con:
            self.assertEqual(con.execute('SELECT count(*) FROM favorite WHERE user_id=1 AND event_id=1').fetchone()[0],1)
        for _ in range(2):c.ok('/api/events/1/favorite','POST',{'active':False})
        self.assertTrue(c.ok('/api/events?q=%E5%BA%95%E7%89%87&category_id=6')['events'])

    def test_admin_account_soft_delete_and_org_isolation(self):
        manager,path,payload=self.create_event()
        admin=self.client().login('admin');student=self.client().login('student2')
        student.ok(path+'/register','POST')
        admin.ok('/api/admin/accounts/status','POST',{'user_id':4,'account_status':'Suspended'})
        try:
            self.assertEqual(student.request(path+'/register','POST')[0],401)
            with closing(db.connect()) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM registration WHERE user_id=4 AND event_id=?',(int(path.split('/')[-1]),)).fetchone()[0],1)
        finally:admin.ok('/api/admin/accounts/status','POST',{'user_id':4,'account_status':'Active'})
        self.assertEqual(manager.request('/api/events','POST',{**payload,'organization_id':2})[0],403)
        admin.ok('/api/admin/organizations/1','PUT',{'organization_name':'校園策展小組','status':'Suspended'})
        try:self.assertEqual(manager.request('/api/events','POST',payload)[0],403)
        finally:admin.ok('/api/admin/organizations/1','PUT',{'organization_name':'校園策展小組','status':'Approved'})

    def test_transaction_rollback_on_late_failure(self):
        manager,_,payload=self.create_event()
        with closing(db.connect()) as con,con:
            before=con.execute('SELECT count(*) FROM event').fetchone()[0]
            con.execute("CREATE TRIGGER audit_fail BEFORE INSERT ON event_category BEGIN SELECT RAISE(ABORT,'test'); END")
        try:
            self.assertEqual(manager.request('/api/events','POST',payload)[0],409)
            with closing(db.connect()) as con:self.assertEqual(con.execute('SELECT count(*) FROM event').fetchone()[0],before)
        finally:
            with closing(db.connect()) as con,con:con.execute('DROP TRIGGER audit_fail')

    def test_ranking_score_boundaries_and_state(self):
        manager,path,_=self.create_event();eid=int(path.split('/')[-1])
        c=self.client().login('student');c.ok(path);c.ok(path)
        first,end=analytics.window(rolling=True)
        with closing(db.connect()) as con,con:
            con.execute('INSERT INTO favorite VALUES(?,?,?)',(1,eid,api.stamp((first+timedelta(hours=1)).replace(tzinfo=None))))
            con.execute('INSERT INTO favorite VALUES(?,?,?)',(4,eid,api.stamp((end+timedelta(days=1)).replace(tzinfo=None))))
        e=c.ok(path+'?refresh=1')['event']
        self.assertEqual(e['view_count'],1);self.assertEqual(e['recent_favorites'],1)
        self.assertEqual(e['popularity_score'],1)
        manager.ok(path+'/status','POST',{'status':'Draft'})
        result=c.ok('/api/events?sort=popular&page_size=100')['events']
        self.assertNotIn(eid,[row['event_id'] for row in result])


class StorageTests(unittest.TestCase):
    def test_window_boundaries(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'NTU_DATA_DIR':d}):
            end=datetime(2026,11,28,12,tzinfo=analytics.TAIPEI)
            first,_=analytics.window(7,end)
            with analytics._database() as store:
                store[b'seed/version']=b'1'
                for at,person in [(first-timedelta(seconds=1),'old'),(first,'a'),(end,'a'),(end,'b'),(end+timedelta(seconds=1),'future')]:
                    analytics._put(store,'view',1,person,at)
            self.assertEqual(analytics.unique_views(7,end),{1:2})

    def test_migration_preserves_backup_and_all_fk_actions(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'restored'
            backup.restore(Path(__file__).resolve().parent.parent/'demo-backup.zip',target)
            with patch.dict(os.environ,{'NTU_DATA_DIR':str(target)}):
                with closing(db.connect()) as con:
                    names=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                    columns={n:','.join(r['name'] for r in con.execute(f'PRAGMA table_info({n})')) for n in names}
                    before={n:[tuple(r) for r in con.execute(f'SELECT {columns[n]} FROM {n} ORDER BY rowid')] for n in names}
                db.init_db();db.init_db()
                with closing(db.connect()) as con:
                    self.assertEqual(before,{n:[tuple(r) for r in con.execute(f'SELECT {columns[n]} FROM {n} ORDER BY rowid')] for n in names})
                    self.assertFalse(con.execute('PRAGMA foreign_key_check').fetchall())
                    fks=[(n,r) for n in names for r in con.execute(f'PRAGMA foreign_key_list({n})')]
                    self.assertEqual(len(fks), 35)
                    self.assertEqual(len({(table, fk["id"]) for table, fk in fks}), 34)
                    for table,fk in fks:
                        self.assertEqual(fk['on_update'],'RESTRICT')
                        self.assertIn(fk['on_delete'],('CASCADE','RESTRICT'))
                        # Execute each referential action in an isolated two-table fixture.
                        with sqlite3.connect(':memory:') as probe:
                            probe.execute('PRAGMA foreign_keys=ON')
                            probe.execute('CREATE TABLE parent(id INTEGER PRIMARY KEY)')
                            probe.execute(f"CREATE TABLE child(id INTEGER REFERENCES parent ON UPDATE {fk['on_update']} ON DELETE {fk['on_delete']})")
                            probe.execute('INSERT INTO parent VALUES(1)');probe.execute('INSERT INTO child VALUES(1)')
                            with self.assertRaises(sqlite3.IntegrityError):probe.execute('UPDATE parent SET id=2')
                            if fk['on_delete']=='RESTRICT':
                                with self.assertRaises(sqlite3.IntegrityError):probe.execute('DELETE FROM parent')
                            else:
                                probe.execute('DELETE FROM parent');self.assertEqual(probe.execute('SELECT count(*) FROM child').fetchone()[0],0)

if __name__=='__main__':unittest.main(verbosity=2)
