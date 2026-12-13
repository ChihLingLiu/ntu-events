import os,tempfile,unittest,sqlite3
from contextlib import closing
from unittest.mock import patch
import api,db,server
from event_queries import reports
class CompletionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.env=patch.dict(os.environ,{'NTU_DATA_DIR':cls.tmp.name});cls.env.start();server.initialize()
 @classmethod
 def tearDownClass(cls):cls.env.stop();cls.tmp.cleanup()
 def test_accounts_listing_authorization(self):
  with closing(db.connect()) as con:
   user=api.user_profile(con,3);events=api.Events(con,user,None)
   data=api.route(events,'GET','/api/admin/accounts',{'q':'student'}, {})
   self.assertEqual(len(data['accounts']),2)
   self.assertNotIn('password_hash',data['accounts'][0])
   with self.assertRaises(api.ApiError):api.route(api.Events(con,api.user_profile(con,1),None),'GET','/api/admin/accounts',{}, {})
 def test_admin_survives_nosql_outage(self):
  with closing(db.connect()) as con,patch('analytics.view_counts',side_effect=OSError('offline')):
   result=api.admin_overview(api.Events(con,api.user_profile(con,3),None))
   self.assertFalse(result['analytics_available']);self.assertTrue(result['events'])
 def test_invalid_calendar_rejected(self):
  with closing(db.connect()) as con:
   for value in ['2026-02-30T12:00:00','2026-01-01T25:00:00','junk','2026-01-01']:
    with self.subTest(value=value),self.assertRaises(sqlite3.IntegrityError):
     con.execute('UPDATE user_account SET created_at=? WHERE user_id=1',(value,))
   con.rollback()
 def test_archived_event_cannot_reopen_directly(self):
  with closing(db.connect()) as con:
   con.execute("UPDATE event SET status='Removed' WHERE event_id=1")
   with self.assertRaises(sqlite3.IntegrityError):con.execute("UPDATE event SET status='Draft' WHERE event_id=1")
   con.rollback()
 def test_reports_reconcile(self):
  with closing(db.connect()) as con:
   result=reports(con,{})
   self.assertIn('cancellation_stats',result);self.assertIn('monthly_stats',result)
   total=con.execute("SELECT count(*) FROM registration r JOIN event e USING(event_id) WHERE e.registration_type='Internal'").fetchone()[0]
   self.assertEqual(sum(x['total'] for x in result['monthly_stats']),total)
   for row in result['cancellation_stats']:
    self.assertEqual(row['confirmed']+row['cancelled'],row['total'])
    self.assertGreaterEqual(row['cancelled_rate'],0);self.assertLessEqual(row['cancelled_rate'],1)
if __name__=='__main__':unittest.main(verbosity=2)
