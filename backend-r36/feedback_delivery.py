"""R46 candidate: durable notification queue. No provider call unless explicit config and worker invocation.
Email contains receipt metadata only. Student-entered text stays in protected review.
"""
import json,os,re,secrets,urllib.request
from datetime import datetime,timezone,timedelta

def stamp():return datetime.now(timezone.utc).isoformat()
def init_connection(c):
 c.executescript('CREATE TABLE IF NOT EXISTS feedback_delivery(receipt TEXT PRIMARY KEY, school TEXT NOT NULL, category TEXT NOT NULL, received TEXT NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL, first_attempt TEXT, lease TEXT, lease_until TEXT, provider_id TEXT, updated TEXT NOT NULL); CREATE INDEX IF NOT EXISTS feedback_delivery_state ON feedback_delivery(state,received);')
def enqueue(c,row):
 c.execute('INSERT INTO feedback_delivery VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(receipt) DO NOTHING',(row['receipt'],row['school'],row['category'],row['received'],'pending',0,None,None,None,None,stamp()))
def configuration():
 if os.environ.get('TR_ENABLE_EMAIL_DELIVERY')!='true':raise RuntimeError('Email delivery is disabled')
 key=os.environ.get('TR_RESEND_API_KEY',''); sender=os.environ.get('TR_FEEDBACK_EMAIL_FROM','');recipient=os.environ.get('TR_FEEDBACK_EMAIL_TO','')
 if not key or not all(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',x) for x in (sender,recipient)):raise RuntimeError('Approved sender, owner inbox and secret are required')
 return key,sender,recipient

def resend(row,config):
 key,sender,recipient=config
 data={'from':sender,'to':[recipient],'subject':'Teacher Roger feedback receipt','text':'A suggestion was received.\nSchool: '+row['school']+'\nCategory: '+row['category']+'\nReceipt: '+row['receipt']+'\nReceived: '+row['received']+'\nReview the suggestion in the protected owner dashboard. No student-entered text is sent by email.'}
 req=urllib.request.Request('https://api.resend.com/emails',data=json.dumps(data).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Idempotency-Key':'tr-feedback-'+row['receipt']},method='POST')
 with urllib.request.urlopen(req,timeout=15) as response:
  result=json.loads(response.read(20000));provider=result.get('id');
  if not isinstance(provider,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{8,100}',provider):raise RuntimeError('Provider receipt unavailable')
  return provider

def claim(m):
 now=stamp(); cutoff=(datetime.now(timezone.utc)-timedelta(hours=20)).isoformat();lease=secrets.token_hex(16);until=(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()
 with m.db() as c:
  if not m.PG_URL:c.execute('BEGIN IMMEDIATE')
  c.execute("UPDATE feedback_delivery SET state='needs_review',updated=? WHERE state IN ('pending','retry','sending') AND first_attempt IS NOT NULL AND first_attempt<?",(now,cutoff))
  c.execute("UPDATE feedback_delivery SET state='needs_review',updated=? WHERE state='sending' AND lease_until<? AND attempts>=5",(now,now))
  row=c.execute("SELECT receipt FROM feedback_delivery WHERE (state IN ('pending','retry') OR (state='sending' AND lease_until<?)) AND attempts<5 ORDER BY received LIMIT 1"+(' FOR UPDATE SKIP LOCKED' if m.PG_URL else ''),(now,)).fetchone()
  if not row:return None
  c.execute("UPDATE feedback_delivery SET state='sending',attempts=attempts+1,first_attempt=COALESCE(first_attempt,?),lease=?,lease_until=?,updated=? WHERE receipt=?",(now,lease,until,now,row['receipt']))
  return dict(c.execute('SELECT * FROM feedback_delivery WHERE receipt=?',(row['receipt'],)).fetchone())
def deliver_one(m,transport,config):
 row=claim(m)
 if not row:return None
 try:provider=transport(row,config);state='sent'
 except Exception:provider=None;state='needs_review' if row['attempts']>=5 else 'retry'
 with m.db() as c:
  n=c.execute('UPDATE feedback_delivery SET state=?,provider_id=?,lease=NULL,lease_until=NULL,updated=? WHERE receipt=? AND lease=?',(state,provider,stamp(),row['receipt'],row['lease'])).rowcount
  if n!=1:raise RuntimeError('Delivery lease changed; review required')
 return {'receipt':row['receipt'],'state':state}
def run(m,limit=10):
 config=configuration() # Fail before any claim or provider request.
 for _ in range(min(limit,50)):
  result=deliver_one(m,resend,config)
  if result is None:break
  print(json.dumps(result),flush=True)
  if result['state']!='sent':break # avoid rapid retries in a single invocation
