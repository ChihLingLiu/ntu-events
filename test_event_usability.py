"""Exercise creator restrictions and editable locations against real databases."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

import api
import db
import server


class EventUsabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {'NTU_DATA_DIR': cls.temp.name})
        env.start(); cls.addClassCleanup(env.stop)
        server.initialize()

    def setUp(self):
        self.con = db.connect()
        self.addCleanup(self.con.close)
        self.con.execute('BEGIN IMMEDIATE')
        self.addCleanup(self.con.rollback)
        self.events = api.Events(self.con, api.user_profile(self.con, 1), None)

    def payload(self, **extra):
        t = api.now()
        data = dict(title='自由地點測試', description='地點與報名測試', status='Published',
                    start_time=api.stamp(t+timedelta(days=2)), end_time=api.stamp(t+timedelta(days=2,hours=2)),
                    registration_start=api.stamp(t-timedelta(days=1)), registration_end=api.stamp(t+timedelta(days=1)),
                    location_type='Physical', venue_id=1, organization_id=None,
                    registration_type='Internal', capacity=10, category_ids=[1])
        data.update(extra)
        return data

    def create(self, **extra):
        return self.events.write_event(self.payload(**extra))['event']

    def test_creator_cannot_register_but_other_users_can(self):
        e = self.create()
        with self.assertRaises(api.ApiError) as error:
            self.events.register(e['event_id'])
        self.assertEqual(error.exception.status, 403)
        other = api.Events(self.con, api.user_profile(self.con, 2), None)
        self.assertEqual(other.register(e['event_id'])['event']['registration_status'], 'Confirmed')
        self.assertTrue(self.events.get(e['event_id'])['is_creator'])
        self.assertFalse(other.get(e['event_id'])['is_creator'])

    def test_database_rejects_creator_insert_and_rejoin(self):
        e = self.create(); t = api.stamp(api.now())
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("INSERT INTO registration(user_id,event_id,registered_at,status) VALUES(1,?,?,'Confirmed')", (e['event_id'],t))
        self.con.execute("INSERT INTO registration(user_id,event_id,registered_at,status,cancelled_at) VALUES(1,?,?,'Cancelled',?)", (e['event_id'],t,t))
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE registration SET status='Confirmed',cancelled_at=NULL WHERE event_id=? AND user_id=1", (e['event_id'],))
        with self.assertRaises(api.ApiError):self.events.register(e['event_id'])
        self.assertEqual(self.events.register(e['event_id'],cancel=True)['event']['registration_status'], 'Cancelled')

    def test_custom_venue_reuse_and_edit_isolation(self):
        one = self.create(venue_id=None, venue_name='  河岸工作室  ', address='  新北市三重區示範路 1 號  ')
        two = self.create(venue_id=None, venue_name='河岸工作室', address='新北市三重區示範路 1 號')
        self.assertEqual(one['venue_name'], '河岸工作室')
        self.assertEqual(one['venue_id'], two['venue_id'])
        changed = self.events.write_event(self.payload(venue_name='河岸工作室',address='桃園市示範路 2 號'),one['event_id'])['event']
        self.assertNotEqual(changed['venue_id'],two['venue_id'])
        self.assertEqual(self.events.get(two['event_id'])['address'],'新北市三重區示範路 1 號')

    def test_invalid_venues_rejected_and_online_ignores_venue(self):
        for values in [dict(venue_name=' '),dict(venue_name='x'*151),dict(venue_name='場地',address='x'*301)]:
            with self.subTest(values=values),self.assertRaises(api.ApiError):self.create(**values)
        count = self.con.execute('SELECT count(*) FROM venue').fetchone()[0]
        e = self.create(location_type='Online',online_url='https://example.org/meeting',venue_name='不應新增的場地')
        self.assertIsNone(e['venue_id'])
        self.assertEqual(self.con.execute('SELECT count(*) FROM venue').fetchone()[0],count)

    def test_search_matches_venue_address_and_host_with_type_filter(self):
        e = self.create(venue_name='河岸工作室',address='新北市三重區示範路 1 號')
        for q in ['河岸工作室','三重區示範路','學生一號']:
            with self.subTest(q=q):
                found=self.events.browse({'q':q,'page_size':100})['events']
                self.assertIn(e['event_id'],[row['event_id'] for row in found])
        self.assertEqual(self.events.browse({'q':'河岸工作室','location_type':'Online'})['total'],0)
        self.assertEqual(self.events.browse({'q':'河岸工作室','location_type':'Physical'})['total'],1)
        with self.assertRaises(api.ApiError):self.events.browse({'location_type':'Elsewhere'})

    def test_failed_event_creation_rolls_back_venue(self):
        before=self.con.execute('SELECT count(*) FROM venue').fetchone()[0]
        before_events=self.con.execute('SELECT count(*) FROM event').fetchone()[0]
        self.con.execute("CREATE TRIGGER fail_category BEFORE INSERT ON event_category BEGIN SELECT RAISE(ABORT,'late failure'); END")
        self.con.commit()
        _,_,headers=api.session_response(self.con,1,None)
        token=headers['Set-Cookie'].split(';')[0].split('=',1)[1]
        try:
            with self.assertRaises(api.ApiError) as error:
                api.dispatch('POST','/api/events',{},self.payload(venue_id=None,venue_name='只存在失敗交易的場地',address='測試地址'),token)
            self.assertEqual(error.exception.status,409)
            self.assertEqual(self.con.execute('SELECT count(*) FROM venue').fetchone()[0],before)
            self.assertEqual(self.con.execute('SELECT count(*) FROM event').fetchone()[0],before_events)
        finally:
            self.con.execute('DROP TRIGGER fail_category');self.con.commit()
            api.dispatch('POST','/api/logout',{}, {},token)


if __name__ == '__main__':
    unittest.main(verbosity=2)
