"""R42 gated backend candidate. PostgreSQL on Render; SQLite for isolated tests only."""
import feedback as guest_feedback
import argparse, hashlib, secrets, sqlite3, json, time, re, os, threading, contextlib, sys
from pathlib import Path
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from urllib.parse import urlsplit
ROOT=Path(__file__).parent; PUBLIC=ROOT/'public'; DB=None; ORIGIN=None; QUALIFICATION=None
PG_URL=os.environ.get('DATABASE_URL',''); PRODUCTION=os.environ.get('RENDER')=='true' or bool(PG_URL); ENABLE_ACCOUNTS=not PRODUCTION or os.environ.get('TR_ENABLE_ACCOUNTS')=='true'
MAX_CONNECTIONS=threading.BoundedSemaphore(8); LIMIT_LOCK=threading.Lock(); ATTEMPTS={}; GLOBAL_ATTEMPTS=[]
if PG_URL:
 import psycopg
 from psycopg.rows import dict_row
 DB_ERRORS=(sqlite3.IntegrityError,psycopg.IntegrityError)
else: DB_ERRORS=(sqlite3.IntegrityError,)
class PGConnection:
 def __init__(self):self.conn=psycopg.connect(PG_URL,row_factory=dict_row,connect_timeout=5,sslmode='require',options='-c statement_timeout=8000')
 def execute(self,sql,params=()):
  if sql=='BEGIN IMMEDIATE':return None
  return self.conn.execute(sql.replace('?','%s'),params)
 def executescript(self,sql):
  for statement in sql.split(';'):
   if statement.strip():self.conn.execute(statement)
 def commit(self):self.conn.commit()
 def rollback(self):self.conn.rollback()
 def close(self):self.conn.close()
@contextlib.contextmanager
def connection():
 if not MAX_CONNECTIONS.acquire(timeout=3):raise RuntimeError('Database busy')
 c=None
 try:
  if PG_URL:c=PGConnection()
  elif PRODUCTION:raise RuntimeError('DATABASE_URL is required')
  else:
   c=sqlite3.connect(DB,timeout=10);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
  yield c;c.commit()
 except BaseException:
  if c:c.rollback()
  raise
 finally:
  if c:c.close()
  MAX_CONNECTIONS.release()
def attempt_allowed(account):
 with LIMIT_LOCK:
  current=time.monotonic();GLOBAL_ATTEMPTS[:]=[t for t in GLOBAL_ATTEMPTS if current-t<60]
  for k in list(ATTEMPTS):
   ATTEMPTS[k]=[t for t in ATTEMPTS[k] if current-t<300]
   if not ATTEMPTS[k]:del ATTEMPTS[k]
  if len(GLOBAL_ATTEMPTS)>=60 or len(ATTEMPTS.get(account,[]))>=8:return False
  GLOBAL_ATTEMPTS.append(current);ATTEMPTS.setdefault(account,[]).append(current);return True
DUMMY_SALT='0'*32
COOKIE_SECURITY='; Secure' if PRODUCTION else '' 
now=lambda:datetime.now(timezone.utc).isoformat()
db=connection
def password(p,s):return hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def init():
 with db() as c:c.executescript('''CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY, role TEXT NOT NULL,salt TEXT NOT NULL,hash TEXT NOT NULL); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,account TEXT REFERENCES accounts(id),csrf TEXT,expires DOUBLE PRECISION); CREATE TABLE IF NOT EXISTS assignments(id TEXT PRIMARY KEY,teacher TEXT REFERENCES accounts(id),student TEXT REFERENCES accounts(id),title TEXT,prompt TEXT,created TEXT); CREATE TABLE IF NOT EXISTS work(account TEXT REFERENCES accounts(id),op TEXT,kind TEXT,assignment TEXT,payload TEXT,completed TEXT,received TEXT,receipt TEXT UNIQUE,grade TEXT,feedback TEXT,reviewed TEXT,PRIMARY KEY(account,op)); CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires); CREATE INDEX IF NOT EXISTS assignments_student ON assignments(student); CREATE INDEX IF NOT EXISTS assignments_teacher ON assignments(teacher);''')
def add_account(id,role,pw):
 if not (re.fullmatch('[a-zA-Z0-9_-]{1,40}',id) and role in ('teacher','student') and 12<=len(pw)<=128):raise ValueError('Invalid account')
 s=secrets.token_hex(16)
 with db() as c:c.execute('INSERT INTO accounts VALUES(?,?,?,?)',(id,role,s,password(pw,s)))
def tokenhash(t):return hashlib.sha256(t.encode()).hexdigest()
class Handler(BaseHTTPRequestHandler):
 def setup(self):
  super().setup();self.connection.settimeout(15)
 def log_message(self,*a):pass
 def end_headers(self):
  self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()');self.send_header('X-Content-Type-Options','nosniff')
  if PRODUCTION:self.send_header('Strict-Transport-Security','max-age=31536000')
  super().end_headers()
 def reply(self,code,body,cookie=None):
  b=json.dumps(body,ensure_ascii=False).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(b)))
  if urlsplit(self.path).path=='/api/feedback' and self.headers.get('Origin') in guest_feedback.ALLOWED_ORIGINS:
   self.send_header('Access-Control-Allow-Origin',self.headers['Origin']);self.send_header('Vary','Origin')
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers();self.wfile.write(b)
 def session(self,c):
  try:
   x=SimpleCookie(self.headers.get('Cookie',''));t=x['trsession'].value
   return c.execute('SELECT s.*,a.role FROM sessions s JOIN accounts a ON a.id=s.account WHERE token=? AND expires>?',(tokenhash(t),time.time())).fetchone()
  except (KeyError,ValueError):return None
 def do_OPTIONS(self):
  if urlsplit(self.path).path!='/api/feedback' or self.headers.get('Origin') not in guest_feedback.ALLOWED_ORIGINS:return self.reply(403,{'error':'Origin rejected'})
  self.send_response(204);self.send_header('Access-Control-Allow-Origin',self.headers['Origin']);self.send_header('Access-Control-Allow-Methods','POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type');self.send_header('Vary','Origin');self.end_headers()
 def do_GET(self):
  path=urlsplit(self.path).path
  if path=='/healthz':
   try:
    with db() as c:c.execute('SELECT 1').fetchone()
    return self.reply(200,{'status':'ok','release':'R42','database':'connected','accounts_enabled':ENABLE_ACCOUNTS,'qualification':QUALIFICATION,'feedback_enabled':guest_feedback.ENABLED})
   except Exception:return self.reply(503,{'status':'unavailable','release':'R42'})
  if path.startswith('/api/'):
   if not ENABLE_ACCOUNTS:return self.reply(503,{'error':'Account pilot not enabled'})
   return self.get_api(path)
  return self.get_public(path)
 def get_api(self,path):
  try:
   with db() as c:
    s=self.session(c)
    if not s:return self.reply(401,{'error':'Sign in required'})
    a=s['account'];role=s['role']
    if path=='/api/session':return self.reply(200,{'account':a,'role':role,'csrf':s['csrf']})
    if path=='/api/assignments':
     rows=c.execute('SELECT id,title,prompt,created FROM assignments WHERE student=? ORDER BY created DESC',(a,)).fetchall() if role=='student' else c.execute('SELECT * FROM assignments WHERE teacher=? ORDER BY created DESC',(a,)).fetchall();return self.reply(200,[dict(x) for x in rows])
    if path=='/api/receipts':return self.reply(200,[dict(x) for x in c.execute('SELECT op,kind,assignment,payload,completed,received,receipt,grade,feedback,reviewed FROM work WHERE account=? ORDER BY received DESC',(a,))])
    if path=='/api/teacher/inbox' and role=='teacher':return self.reply(200,[dict(x) for x in c.execute('SELECT w.*,a.title FROM work w JOIN assignments a ON a.id=w.assignment AND a.student=w.account WHERE a.teacher=? AND w.kind=? ORDER BY w.received DESC',(a,'submission'))])
    return self.reply(404,{'error':'Not found'})
  except Exception:return self.reply(503,{'error':'Service temporarily unavailable'})
 def get_public(self,path):
  if PRODUCTION and not ENABLE_ACCOUNTS:
   return self.reply(200 if path=='/' else 404,{'service':'Teacher Roger backend','release':'R42','student_accounts':'disabled pending qualification'})
  files={'/':'index.html','/index.html':'index.html','/manifest.webmanifest':'manifest.webmanifest','/install.js':'install.js','/sw.js':'sw.js','/icon-192.png':'icon-192.png','/icon-512.png':'icon-512.png','/work.js':'work.js','/work.css':'work.css'}
  if path not in files:return self.send_error(404)
  p=PUBLIC/files[path];b=p.read_bytes();mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.png':'image/png','.webmanifest':'application/manifest+json'}[p.suffix]
  self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-cache');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(b)
 def do_POST(self):
  if urlsplit(self.path).path=='/api/feedback':
   if self.headers.get('Origin') not in guest_feedback.ALLOWED_ORIGINS or self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(403,{'error':'Origin rejected'})
   if not guest_feedback.ENABLED:return self.reply(503,{'error':'Feedback not enabled; retain draft'})
   try:
    n=int(self.headers.get('Content-Length','0'));assert 0<n<=16000;d=json.loads(self.rfile.read(n));code,result=guest_feedback.accept(sys.modules[__name__],d);return self.reply(code,result)
   except (ValueError,AssertionError,TypeError):return self.reply(400,{'error':'Invalid suggestion'})
   except Exception:return self.reply(503,{'error':'Feedback temporarily unavailable; retain draft'})
  if not ENABLE_ACCOUNTS:return self.reply(503,{'error':'Account pilot not enabled'})
  if self.headers.get('Origin')!=ORIGIN or self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(403,{'error':'Origin or content type rejected'})
  try:
   n=int(self.headers.get('Content-Length','0'));assert 0<n<=100000;d=json.loads(self.rfile.read(n));assert isinstance(d,dict)
  except Exception:return self.reply(400,{'error':'Invalid body'})
  path=urlsplit(self.path).path
  try:
   with db() as c:
    if path=='/api/login':
     account=d.get('account','');pw=d.get('password','')
     if not isinstance(account,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,40}',account) or not isinstance(pw,str) or not 1<=len(pw)<=128:return self.reply(401,{'error':'Invalid credentials'})
     if not attempt_allowed(account):return self.reply(429,{'error':'Too many attempts; try again later'})
     a=c.execute('SELECT * FROM accounts WHERE id=?',(account,)).fetchone();computed=password(pw,a['salt'] if a else DUMMY_SALT)
     if not a or not secrets.compare_digest(computed,a['hash']):return self.reply(401,{'error':'Invalid credentials'})
     c.execute('DELETE FROM sessions WHERE expires<=?',(time.time(),))
     old=self.session(c)
     if old:c.execute('DELETE FROM sessions WHERE token=?',(old['token'],))
     t=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32);c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(tokenhash(t),a['id'],csrf,time.time()+7*86400));c.commit();return self.reply(200,{'account':a['id'],'role':a['role'],'csrf':csrf},f'trsession={t}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800'+COOKIE_SECURITY)
    s=self.session(c)
    if not s:return self.reply(401,{'error':'Sign in required'})
    if not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),s['csrf']):return self.reply(403,{'error':'CSRF rejected'})
    a=s['account'];role=s['role']
    if path=='/api/logout':
     c.execute('DELETE FROM sessions WHERE token=?',(s['token'],));c.commit();return self.reply(200,{'ok':True},'trsession=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'+COOKIE_SECURITY)
    if path=='/api/teacher/assign' and role=='teacher':
     student=str(d['student']);title=str(d['title']).strip();prompt=str(d['prompt']).strip();assert 0<len(title)<=150 and 0<len(prompt)<=5000
     assert c.execute('SELECT 1 FROM accounts WHERE id=? AND role=?',(student,'student')).fetchone();id=secrets.token_hex(12);c.execute('INSERT INTO assignments VALUES(?,?,?,?,?,?)',(id,a,student,title,prompt,now()));c.commit();return self.reply(201,{'id':id})
    if path=='/api/sync' and role=='student':
     if d.get('account')!=a:return self.reply(403,{'error':'Wrong account; work retained'})
     op=str(d['op']);kind=str(d['kind']);assignment=str(d.get('assignment',''));payload=str(d['payload']);completed=str(d['completed']);assert re.fullmatch('[a-zA-Z0-9-]{16,80}',op) and kind in ('submission','practice') and 0<len(payload)<=20000 and len(completed)<=40;assert datetime.fromisoformat(completed.replace('Z','+00:00')).utcoffset() is not None
     if kind=='submission' and not c.execute('SELECT 1 FROM assignments WHERE id=? AND student=?',(assignment,a)).fetchone():return self.reply(403,{'error':'Assignment not authorized'})
     if kind=='practice':assert assignment=='' and len(payload)<=200
     if not PG_URL:c.execute('BEGIN IMMEDIATE')
     # Atomic insert is safe for concurrent retries. PostgreSQL waits for conflicting transactions.
     receipt=secrets.token_hex(12);c.execute('INSERT INTO work(account,op,kind,assignment,payload,completed,received,receipt) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(account,op) DO NOTHING',(a,op,kind,assignment,payload,completed,now(),receipt))
     old=c.execute('SELECT * FROM work WHERE account=? AND op=?',(a,op)).fetchone()
     if old:
      if (old['kind'],old['assignment'],old['payload'],old['completed'])!=(kind,assignment,payload,completed):return self.reply(409,{'error':'Operation ID conflict; work retained'})
      row=old
     else:raise RuntimeError('Receipt unavailable')
     c.commit();return self.reply(200,{k:row[k] for k in ('account','op','kind','assignment','payload','completed','received','receipt','grade','feedback','reviewed')})
    if path=='/api/teacher/grade' and role=='teacher':
     grade=str(d['grade']);feedback=str(d['feedback']);assert len(grade)<=80 and len(feedback)<=5000
     r=c.execute('UPDATE work SET grade=?,feedback=?,reviewed=? WHERE receipt=? AND kind=? AND EXISTS(SELECT 1 FROM assignments WHERE id=work.assignment AND student=work.account AND teacher=?)',(grade,feedback,now(),str(d['receipt']),'submission',a));c.commit();return self.reply(200 if r.rowcount else 404,{'ok':bool(r.rowcount)})
    return self.reply(403,{'error':'Not authorized'})
  except (KeyError,AssertionError,ValueError,TypeError,*DB_ERRORS):return self.reply(400,{'error':'Invalid request'})
  except Exception:return self.reply(503,{'error':'Service temporarily unavailable; retain local work'})
if __name__=='__main__':
 import getpass
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=int(os.environ.get('PORT','8765')));p.add_argument('--db',default='qualification.sqlite');p.add_argument('--review-feedback',action='store_true');p.add_argument('--add-account',nargs=2,metavar=('ID','ROLE'));args=p.parse_args();DB=args.db
 if not __debug__:raise RuntimeError('Optimized Python is unsupported; validation required')
 if PRODUCTION and not PG_URL:raise RuntimeError('DATABASE_URL required in production')
 ORIGIN=os.environ.get('TR_ORIGIN') or ('https://'+os.environ['RENDER_EXTERNAL_HOSTNAME'] if PRODUCTION else f'http://127.0.0.1:{args.port}')
 init();guest_feedback.init(sys.modules[__name__])
 if args.review_feedback:
  guest_feedback.export(sys.modules[__name__]);sys.exit(0)
 if args.add_account:
  pw=getpass.getpass('Account password: ');confirm=getpass.getpass('Repeat password: ')
  if pw!=confirm:raise ValueError('Passwords do not match')
  add_account(*args.add_account,pw);print('Account created');sys.exit(0)
 if os.environ.get('TR_STARTUP_QUALIFY')=='true':
  if PRODUCTION and ENABLE_ACCOUNTS:raise RuntimeError('Qualification requires disabled public accounts')
  import qualification
  QUALIFICATION=qualification.qualify(sys.modules[__name__]);QUALIFICATION.update(guest_feedback.qualify(sys.modules[__name__]));print('TR_R42_QUALIFICATION '+json.dumps(QUALIFICATION,sort_keys=True),flush=True)
 print('R42 backend; accounts enabled:',ENABLE_ACCOUNTS,flush=True);ThreadingHTTPServer(('0.0.0.0' if PRODUCTION else '127.0.0.1',args.port),Handler).serve_forever()
