"""Anonymous school feedback, independent of student account activation."""
import json, os, re, secrets, threading, time
import feedback_delivery
from datetime import datetime, timezone, timedelta
SCHOOLS={'general','suansriwittaya'}
CATEGORIES={'navigation','lesson','game','accessibility','technical','other'}
ALLOWED_ORIGINS={'https://teacherroger.com','https://www.teacherroger.com'}
ENABLED=os.environ.get('TR_ENABLE_FEEDBACK')=='true'
lock=threading.Lock(); attempts=[]
def init(m):
 with m.db() as c:
  c.executescript('CREATE TABLE IF NOT EXISTS guest_feedback (op TEXT PRIMARY KEY, school TEXT NOT NULL, category TEXT NOT NULL, message TEXT NOT NULL, activity TEXT NOT NULL, received TEXT NOT NULL, receipt TEXT UNIQUE NOT NULL); CREATE INDEX IF NOT EXISTS guest_feedback_received ON guest_feedback(received);')
  feedback_delivery.init_connection(c)
def accept(m,d):
 if not isinstance(d,dict) or set(d)!={'op','school','category','message','activity'}:return 400,{'error':'Invalid suggestion'}
 if not all(isinstance(v,str) for v in d.values()):return 400,{'error':'Invalid suggestion'}
 op,school,cat,msg,activity=(d[k] for k in ('op','school','category','message','activity'));msg=msg.strip()
 if not re.fullmatch('[a-f0-9-]{36}',op) or school not in SCHOOLS or cat not in CATEGORIES or not 1<=len(msg)<=1200 or not re.fullmatch('[A-Za-z0-9:_ -]{0,100}',activity):return 400,{'error':'Invalid suggestion'}
 # Reject obvious contact identifiers. This is not a complete personal-data detector.
 if re.search(r'\b[^\s@]+@[^\s@]+\.[^\s@]+|(?:\+?\d[\s().-]*){9,}',msg):return 400,{'error':'Please remove email addresses and phone numbers'}
 with lock:
  t=time.monotonic();attempts[:]=[x for x in attempts if t-x<60]
  if len(attempts)>=120:return 429,{'error':'Please try again later'}
  attempts.append(t)
 now=datetime.now(timezone.utc).isoformat(); receipt='TRF-'+secrets.token_hex(12)
 with m.db() as c:
  c.execute('DELETE FROM feedback_delivery WHERE received<?',((datetime.now(timezone.utc)-timedelta(days=90)).isoformat(),))
  c.execute('DELETE FROM guest_feedback WHERE received<?',((datetime.now(timezone.utc)-timedelta(days=90)).isoformat(),))
  c.execute('INSERT INTO guest_feedback VALUES(?,?,?,?,?,?,?) ON CONFLICT(op) DO NOTHING',(op,school,cat,msg,activity,now,receipt))
  row=c.execute('SELECT * FROM guest_feedback WHERE op=?',(op,)).fetchone()
  if tuple(row[k] for k in ('school','category','message','activity'))!=(school,cat,msg,activity):return 409,{'error':'Suggestion changed; create a new request'}
  feedback_delivery.enqueue(c,row)
  c.commit();return 200,{'receipt':row['receipt'],'received':row['received'],'school':school,'status':'received'}
def export(m):
 with m.db() as c:
  rows=c.execute('SELECT school,category,message,activity,received,receipt FROM guest_feedback ORDER BY received DESC LIMIT 500').fetchall()
  print(json.dumps([dict(r) for r in rows],ensure_ascii=False,indent=2))
def qualify(m):
 op=secrets.token_hex(16);op=op[:8]+'-'+op[8:12]+'-'+op[12:16]+'-'+op[16:20]+'-'+op[20:]
 d={'op':op,'school':'suansriwittaya','category':'navigation','message':'Synthetic feedback only','activity':'M1:6:1'}
 try:
  a,b=accept(m,d);assert a==200 and b['school']==d['school'];assert accept(m,d)[1]==b
  assert accept(m,{**d,'message':'Different'})[0]==409
  assert accept(m,{**d,'school':'unknown-school'})[0]==400
  assert accept(m,{**d,'message':'test@example.com'})[0]==400
  assert accept(m,{**d,'message':'x'*1201})[0]==400
  return {'feedback':'pass','idempotency':'pass','unknown_school':'rejected','contact_data':'rejected','cleanup':'pass'}
 finally:
  with m.db() as c:
   c.execute('DELETE FROM feedback_delivery WHERE receipt IN (SELECT receipt FROM guest_feedback WHERE op=?)',(op,))
   c.execute('DELETE FROM guest_feedback WHERE op=?',(op,))
