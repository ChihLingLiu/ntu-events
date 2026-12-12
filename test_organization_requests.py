import unittest,tempfile,os,json
from unittest.mock import patch
import api,db,server
import test_event_usability

class OrganizationRequestTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.env=patch.dict(os.environ,{'NTU_DATA_DIR':self.tmp.name});self.env.start();self.addCleanup(self.env.stop)
  server.initialize();self.con=db.connect();self.addCleanup(self.con.close)
  self.con.execute('BEGIN IMMEDIATE');self.addCleanup(self.con.rollback)
 def call(self,uid,method,path,body=None):
  return api.route(api.Events(self.con,api.user_profile(self.con,uid),None),method,path,{},body or {})
 def test_approval_grants_only_organization_manager(self):
  r=self.call(4,'POST','/api/organization-requests',{'organization_id':1,'reason':'社團負責人申請'})['request']
  with self.assertRaises(api.ApiError):self.call(4,'POST',f"/api/admin/organization-requests/{r['request_id']}",{'status':'Approved'})
  self.call(3,'POST',f"/api/admin/organization-requests/{r['request_id']}",{'status':'Approved','review_note':'已確認'})
  user=api.user_profile(self.con,4);self.assertFalse(user['is_admin']);self.assertEqual(user['organizations'][0]['member_role'],'Manager')
  with self.assertRaises(api.ApiError):self.call(3,'POST',f"/api/admin/organization-requests/{r['request_id']}",{'status':'Approved'})
 def test_pending_duplicate_and_private_history(self):
  body={'organization_id':1,'reason':'代表申請'}
  self.call(4,'POST','/api/organization-requests',body)
  with self.assertRaises(api.ApiError):self.call(4,'POST','/api/organization-requests',body)
  self.assertEqual(len(self.call(1,'GET','/api/organization-requests')['requests']),0)
 def test_new_organization_rejection_and_approval(self):
  r=self.call(4,'POST','/api/organization-requests',{'organization_name':'測試攝影社','reason':'社長代表'})['request']
  self.call(3,'POST',f"/api/admin/organization-requests/{r['request_id']}",{'status':'Rejected','review_note':'資料不足'})
  self.assertFalse(api.user_profile(self.con,4)['organizations'])
  r=self.call(4,'POST','/api/organization-requests',{'organization_name':'測試攝影社','reason':'補充代表資料'})['request']
  self.call(3,'POST',f"/api/admin/organization-requests/{r['request_id']}",{'status':'Approved'})
  self.assertEqual(api.user_profile(self.con,4)['organizations'][0]['organization_name'],'測試攝影社')
 def test_alias_does_not_expose_account_name(self):
  service=api.Events(self.con,api.user_profile(self.con,1),None)
  payload=test_event_usability.EventUsabilityTests.payload(self,host_alias='匿名攝影人')
  event=service.write_event(payload)['event']
  self.assertEqual(event['creator_name'],'匿名攝影人')
  public=api.Events(self.con,None,None).get(event['event_id'])
  self.assertNotIn('學生一號',json.dumps(public,ensure_ascii=False))
  self.assertIn(event['event_id'],[e['event_id'] for e in service.browse({'q':'匿名攝影人'})['events']])

 def test_password_hash_and_session_invalidation(self):
  first=db.hash_password('NewDemo2026!');second=db.hash_password('NewDemo2026!')
  self.assertNotEqual(first,second);self.assertNotIn('NewDemo2026!',first)
  self.assertTrue(db.verify_password('NewDemo2026!',first));self.assertFalse(db.verify_password('wrong',first))
  self.con.rollback()
  _,_,headers=api.dispatch('POST','/api/login',{},dict(email='student@ntu.example',password='Demo2026!'),None)
  token=headers['Set-Cookie'].split(';')[0].split('=',1)[1]
  api.dispatch('POST','/api/password',{},dict(current_password='Demo2026!',new_password='Changed2026!'),token)
  self.assertIsNone(api.session_user(token))
  with self.assertRaises(api.ApiError):api.dispatch('POST','/api/login',{},dict(email='student@ntu.example',password='Demo2026!'),None)
  self.assertEqual(api.dispatch('POST','/api/login',{},dict(email='student@ntu.example',password='Changed2026!'),None)[0],200)

 def test_parallel_approval_only_grants_once(self):
  import threading
  from concurrent.futures import ThreadPoolExecutor
  r=self.call(4,'POST','/api/organization-requests',{'organization_id':1,'reason':'代表申請'})['request']
  self.con.commit()
  _,_,headers=api.session_response(self.con,3,None)
  token=headers['Set-Cookie'].split(';')[0].split('=',1)[1]
  barrier=threading.Barrier(2)
  def approve():
   barrier.wait()
   try:return api.dispatch('POST',f"/api/admin/organization-requests/{r['request_id']}",{}, {'status':'Approved'},token)[0]
   except api.ApiError as exc:return exc.status
  with ThreadPoolExecutor(2) as pool:result=list(pool.map(lambda _:approve(),range(2)))
  self.assertEqual(sorted(result),[200,409])

class AudienceTests(OrganizationRequestTests):
 def test_members_only_allows_other_managers_and_members(self):
  t=api.stamp(api.now())
  self.con.execute("INSERT INTO organization_member(organization_id,user_id,member_role,joined_at) VALUES(1,4,'Manager',?)",(t,))
  self.con.execute("INSERT INTO organization_member(organization_id,user_id,member_role,joined_at) VALUES(1,1,'Member',?) ON CONFLICT DO NOTHING",(t,))
  owner=api.Events(self.con,api.user_profile(self.con,2),None)
  e=owner.write_event(test_event_usability.EventUsabilityTests.payload(self,organization_id=1,members_only=True))['event']
  outsider=api.Events(self.con,api.user_profile(self.con,3),None)
  with self.assertRaises(api.ApiError):outsider.register(e['event_id'])
  import sqlite3
  with self.assertRaises(sqlite3.IntegrityError):
   self.con.execute("INSERT INTO registration(user_id,event_id,registered_at,status) VALUES(3,?,?,'Confirmed')",(e['event_id'],t))
  for uid in (1,4):
   self.assertEqual(api.Events(self.con,api.user_profile(self.con,uid),None).register(e['event_id'])['event']['registration_status'],'Confirmed')
  with self.assertRaises(api.ApiError):owner.register(e['event_id'])
 def test_cannot_restrict_personal_or_another_organization(self):
  actor=api.Events(self.con,api.user_profile(self.con,2),None)
  with self.assertRaises(api.ApiError):actor.write_event(test_event_usability.EventUsabilityTests.payload(self,members_only=True))
  with self.assertRaises(api.ApiError):actor.write_event(test_event_usability.EventUsabilityTests.payload(self,organization_id=2,members_only=True))

 def test_edit_after_member_leaves_preserves_registration(self):
  self.con.execute("INSERT INTO organization_member(organization_id,user_id,member_role,joined_at) VALUES(1,1,'Member',?) ON CONFLICT DO NOTHING",(api.stamp(api.now()),))
  owner=api.Events(self.con,api.user_profile(self.con,2),None)
  payload=test_event_usability.EventUsabilityTests.payload(self,organization_id=1,members_only=True)
  e=owner.write_event(payload)['event']
  api.Events(self.con,api.user_profile(self.con,1),None).register(e['event_id'])
  self.con.execute("UPDATE organization_member SET status='Left' WHERE organization_id=1 AND user_id=1")
  updated=owner.write_event({**payload,'title':'更新活動內容'},e['event_id'])['event']
  self.assertEqual(updated['confirmed_count'],1)
 def test_audience_cannot_be_moved_with_direct_sql(self):
  import sqlite3
  owner=api.Events(self.con,api.user_profile(self.con,2),None)
  restricted=owner.write_event(test_event_usability.EventUsabilityTests.payload(self,organization_id=1,members_only=True))['event']
  personal=owner.write_event(test_event_usability.EventUsabilityTests.payload(self))['event']
  with self.assertRaises(sqlite3.IntegrityError):self.con.execute('UPDATE event_audience SET event_id=? WHERE event_id=?',(personal['event_id'],restricted['event_id']))
