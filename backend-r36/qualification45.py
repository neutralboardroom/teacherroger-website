"""R45 isolated synthetic API qualification; no student data or public listener."""
import json, secrets, threading
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import tenants, lifecycle

def qualify(m):
 prefix='qa_'+secrets.token_hex(7); schools=(prefix.replace('_','-')+'-th',prefix.replace('_','-')+'-vn'); pw=secrets.token_urlsafe(24)
 t,s,o,u,t2,admin,admin2,owner,legacy=[prefix+'_'+x for x in ('t','s','o','u','t2','ad','ad2','own','old')];ids=(t,s,o,u,t2,admin,admin2,owner,legacy)
 old_enabled,old_origin=m.ENABLE_ACCOUNTS,m.ORIGIN;http=None
 try:
  for school,country in zip(schools,('TH','VN')):tenants.create_school(m,school,'Synthetic QA '+country,country)
  for a,role,school in [(t,'teacher',schools[0]),(s,'student',schools[0]),(o,'student',schools[1]),(u,'student',schools[0]),(t2,'teacher',schools[1]),(admin,'school_admin',schools[0]),(admin2,'school_admin',schools[1]),(owner,'platform_owner',None)]:m.add_account(a,role,pw,school,'M1/1' if role=='student' else '')
  with m.db() as c:
   salt=secrets.token_hex(16);c.execute('INSERT INTO accounts VALUES(?,?,?,?)',(legacy,'student',salt,m.password(pw,salt)))
  tenants.link(m,t,s);tenants.link(m,t2,o)
  try:tenants.link(m,t,o)
  except ValueError:pass
  else:raise AssertionError('cross school roster accepted')
  http=m.ThreadingHTTPServer(('127.0.0.1',0),m.Handler);port=http.server_port;m.ORIGIN=f'http://127.0.0.1:{port}';m.ENABLE_ACCOUNTS=True
  threading.Thread(target=http.serve_forever,daemon=True).start()
  def call(path,data=None,session=None,csrf=None,origin=None):
   headers={'Origin':origin or m.ORIGIN}
   if session:headers.update({'Cookie':session[0],'X-CSRF-Token':session[1] if csrf is None else csrf})
   if data is not None:headers['Content-Type']='application/json'
   c=HTTPConnection('127.0.0.1',port,timeout=20)
   try:
    c.request('GET' if data is None else 'POST',path,json.dumps(data) if data is not None else None,headers);r=c.getresponse();return r.status,json.loads(r.read()),dict(r.getheaders())
   finally:c.close()
  def login(a):
   code,d,h=call('/api/login',{'account':a,'password':pw});assert code==200,(a,code,d);assert 'HttpOnly' in h['Set-Cookie'] and 'SameSite=Strict' in h['Set-Cookie'];assert not m.PRODUCTION or 'Secure' in h['Set-Cookie'];return h['Set-Cookie'].split(';')[0],d['csrf']
  T,S,O,U,T2,A,A2,OWN=map(login,ids[:-1]);assert call('/api/login',{'account':legacy,'password':pw})[0]==401
  assert call('/api/dashboard')[0]==401
  a={'student':s,'title':'Synthetic assignment','prompt':'Write one sentence.'}
  assert call('/api/teacher/assign',{**a,'student':o},T)[0]==403
  assert call('/api/teacher/assign',{**a,'student':u},T)[0]==403
  assert call('/api/teacher/assign',a,A)[0]==403
  assert call('/api/teacher/assign',a,T,csrf='bad')[0]==403
  code,d,_=call('/api/teacher/assign',a,T);assert code==201,(code,d);aid=d['id']
  assert call('/api/assignments',session=O)[1]==[]
  assert call('/api/assignments',session=U)[1]==[]
  op={'account':s,'op':prefix.replace('_','-')+'-submission-001','kind':'submission','assignment':aid,'payload':'Synthetic answer','completed':'2026-12-17T01:00:00Z'}
  assert call('/api/sync',{**op,'account':o},O)[0]==403
  assert call('/api/sync',op,S,origin='https://invalid.example')[0]==403
  assert call('/api/sync',op,S,csrf='bad')[0]==403
  def retry(_):
   code,d,h=call('/api/sync',op,S);assert code==200,(code,d);assert h['Cache-Control']=='no-store';return d['receipt']
  with ThreadPoolExecutor(max_workers=4) as pool:receipts=set(pool.map(retry,range(12)))
  assert len(receipts)==1;receipt=receipts.pop();assert call('/api/sync',{**op,'payload':'conflict'},S)[0]==409
  grade={'receipt':receipt,'grade':'9/10','feedback':'Synthetic grade'}
  assert call('/api/teacher/grade',grade,T2)[0]==404
  assert call('/api/teacher/grade',grade,T)[0]==200
  sd=call('/api/dashboard',session=S)[1];assert sd['school']==schools[0] and sd['counts']['reviewed_submissions']==1 and sd['receipts'][0]['receipt']==receipt
  td=call('/api/dashboard',session=T)[1];assert [x['student'] for x in td['roster']]==[s] and td['counts']['reviewed']==1
  ad=call('/api/dashboard',session=A)[1];assert {x['account'] for x in ad['roster']}=={t,s,u,admin} and ad['counts']['students']==2
  ad2=call('/api/dashboard',session=A2)[1];assert {x['account'] for x in ad2['roster']}=={t2,o,admin2} and ad2['counts']['submissions']==0
  own=call('/api/dashboard',session=OWN)[1];assert 'roster' not in own and 'receipts' not in own and s not in json.dumps(own);assert any(x['id']==schools[0] and x['submissions']==1 for x in own['schools'])
  assert call('/api/teacher/inbox',session=T2)[1]==[]
  assert call('/api/receipts',session=OWN)[0]==404
  assert call('/api/admin/feedback',session=S)[0]==403
  with m.db() as c:
   for index,school in enumerate(schools):c.execute('INSERT INTO guest_feedback VALUES(?,?,?,?,?,?,?)',(prefix+'-feedback-'+str(index),school,'lesson','Synthetic QA only','',m.now(),'TRF-'+secrets.token_hex(12)))
  rows=call('/api/admin/feedback',session=A)[1];assert len(rows)==1 and rows[0]['school']==schools[0]
  rows2=call('/api/admin/feedback',session=A2)[1];assert len(rows2)==1 and rows2[0]['school']==schools[1]
  assert set(schools).issubset({x['school'] for x in call('/api/admin/feedback',session=OWN)[1]})
  assert call('/api/logout',{},S)[0]==200 and call('/api/dashboard',session=S)[0]==401
  U=login(u);lifecycle.revoke(m,u);assert call('/api/dashboard',session=U)[0]==401;assert call('/api/login',{'account':u,'password':pw})[0]==401
  lifecycle.revoke(m,u,False);U=login(u);new=secrets.token_urlsafe(24);assert call('/api/password/change',{'current':'wrong','new':new},U)[0]==400;assert call('/api/password/change',{'current':pw,'new':new},U)[0]==200;assert call('/api/dashboard',session=U)[0]==401
  assert call('/api/login',{'account':u,'password':pw})[0]==401;assert call('/api/login',{'account':u,'password':new})[0]==200
  lifecycle.reset(m,u,pw);assert call('/api/login',{'account':u,'password':new})[0] in (401,429)
  m.ENABLE_ACCOUNTS=False;assert call('/api/login',{'account':s,'password':pw})[0]==503
 finally:
  if http:http.shutdown();http.server_close()
  m.ENABLE_ACCOUNTS,m.ORIGIN=old_enabled,old_origin
  with m.db() as c:
   for a in ids:c.execute('DELETE FROM work WHERE account=?',(a,));c.execute('DELETE FROM sessions WHERE account=?',(a,))
   for a in ids:c.execute('DELETE FROM assignments WHERE student=? OR teacher=?',(a,a));c.execute('DELETE FROM teacher_roster WHERE student=? OR teacher=?',(a,a))
   for a in ids:c.execute('DELETE FROM suspended_accounts WHERE account=?',(a,));c.execute('DELETE FROM school_members WHERE account=?',(a,));c.execute('DELETE FROM accounts WHERE id=?',(a,))
   for i,school in enumerate(schools):
    c.execute('DELETE FROM guest_feedback WHERE op=?',(prefix+'-feedback-'+str(i),));c.execute('DELETE FROM schools WHERE id=?',(school,))
  with m.db() as c:
   for a in ids:assert not c.execute('SELECT 1 FROM accounts WHERE id=?',(a,)).fetchone()
 return {'database':'postgresql' if m.PG_URL else 'sqlite','roles':4,'account_lifecycle':'pass','schools':2,'cross_school':'rejected','unlinked_roster':'rejected','legacy_unscoped':'rejected','owner_aggregate_only':'pass','parallel_retries':12,'receipt_count':1,'grading':'pass','logout':'pass','cleanup':'pass','public_accounts':'disabled' if not old_enabled else 'local test only'}
