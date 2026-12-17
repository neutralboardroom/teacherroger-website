"""R44: explicit school membership and least-privilege dashboard reads.
No public registration or automatic migration of unscoped legacy accounts.
"""
import re, secrets
SCHOOL_RE=r'[a-z0-9][a-z0-9-]{1,39}'
ID_RE=r'[A-Za-z0-9_-]{1,40}'
ROLES={'student','teacher','school_admin','platform_owner'}

def init(m):
 with m.db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS schools (id TEXT PRIMARY KEY, name TEXT NOT NULL, country TEXT NOT NULL); CREATE TABLE IF NOT EXISTS school_members (account TEXT PRIMARY KEY REFERENCES accounts(id), school TEXT REFERENCES schools(id), class_code TEXT NOT NULL); CREATE TABLE IF NOT EXISTS teacher_roster (teacher TEXT REFERENCES school_members(account), student TEXT REFERENCES school_members(account), PRIMARY KEY(teacher,student)); CREATE INDEX IF NOT EXISTS school_member_scope ON school_members(school); CREATE INDEX IF NOT EXISTS roster_student ON teacher_roster(student);''')
  c.execute('INSERT INTO schools VALUES(?,?,?) ON CONFLICT(id) DO NOTHING',('suansriwittaya','Suansriwittaya School','TH'))

def create_school(m,school,name,country):
 if not re.fullmatch(SCHOOL_RE,school) or not name.strip() or len(name)>150 or not re.fullmatch('[A-Z]{2}',country):raise ValueError('Invalid school')
 with m.db() as c:c.execute('INSERT INTO schools VALUES(?,?,?)',(school,name.strip(),country))

def add_account(m,id,role,pw,school=None,class_code=''):
 if not isinstance(id,str) or not re.fullmatch(ID_RE,id) or role not in ROLES or not isinstance(pw,str) or not 12<=len(pw)<=128:raise ValueError('Invalid account')
 if role=='platform_owner':
  if school is not None:raise ValueError('Platform owner must not have a school scope')
 elif not isinstance(school,str) or not re.fullmatch(SCHOOL_RE,school):raise ValueError('Explicit school required')
 if not isinstance(class_code,str) or not re.fullmatch('[A-Za-z0-9 /_-]{0,40}',class_code):raise ValueError('Invalid class code')
 salt=secrets.token_hex(16)
 with m.db() as c:
  if school is not None and not c.execute('SELECT 1 FROM schools WHERE id=?',(school,)).fetchone():raise ValueError('Unknown school')
  c.execute('INSERT INTO accounts VALUES(?,?,?,?)',(id,role,salt,m.password(pw,salt)))
  c.execute('INSERT INTO school_members VALUES(?,?,?)',(id,school,class_code))

def link(m,teacher,student):
 with m.db() as c:
  row=c.execute('SELECT 1 FROM school_members t JOIN school_members s ON t.school=s.school JOIN accounts ta ON ta.id=t.account JOIN accounts sa ON sa.id=s.account WHERE t.account=? AND s.account=? AND ta.role=? AND sa.role=?',(teacher,student,'teacher','student')).fetchone()
  if not row:raise ValueError('Roster relationship not authorized')
  c.execute('INSERT INTO teacher_roster VALUES(?,?) ON CONFLICT(teacher,student) DO NOTHING',(teacher,student))

def member(c,account):
 return c.execute('SELECT a.role,m.school,m.class_code FROM accounts a JOIN school_members m ON m.account=a.id WHERE a.id=? AND ((a.role=? AND m.school IS NULL) OR (a.role IN (?,?,?) AND m.school IS NOT NULL))',(account,'platform_owner','teacher','student','school_admin')).fetchone()

def can_assign(c,teacher,student):
 return bool(c.execute('SELECT 1 FROM teacher_roster r JOIN school_members t ON t.account=r.teacher JOIN school_members s ON s.account=r.student AND s.school=t.school JOIN accounts ta ON ta.id=t.account JOIN accounts sa ON sa.id=s.account WHERE r.teacher=? AND r.student=? AND ta.role=? AND sa.role=?',(teacher,student,'teacher','student')).fetchone())
# Every assignment read/write requires the same scoped relationship. No client-supplied school/role.
ASSIGN_SCOPE=''' EXISTS(SELECT 1 FROM teacher_roster r JOIN school_members tm ON tm.account=r.teacher JOIN school_members sm ON sm.account=r.student AND tm.school=sm.school WHERE r.teacher=a.teacher AND r.student=a.student) '''

def assignment_allowed(c,aid,student):
 return bool(c.execute('SELECT 1 FROM assignments a WHERE a.id=? AND a.student=? AND '+ASSIGN_SCOPE,(aid,student)).fetchone())

def assignments(c,account,role):
 if role not in ('teacher','student'):return None
 col='a.teacher' if role=='teacher' else 'a.student'
 fields='a.*' if role=='teacher' else 'a.id,a.title,a.prompt,a.created'
 return [dict(x) for x in c.execute(f'SELECT {fields} FROM assignments a WHERE {col}=? AND '+ASSIGN_SCOPE+' ORDER BY a.created DESC LIMIT 500',(account,))]

def inbox(c,teacher):
 return [dict(x) for x in c.execute('SELECT w.*,a.title FROM work w JOIN assignments a ON a.id=w.assignment AND a.student=w.account WHERE a.teacher=? AND w.kind=? AND '+ASSIGN_SCOPE+' ORDER BY w.received DESC LIMIT 500',(teacher,'submission'))]

def receipts(c,student):
 return [dict(x) for x in c.execute('SELECT op,kind,assignment,payload,completed,received,receipt,grade,feedback,reviewed FROM work w WHERE account=? AND (kind=? OR EXISTS(SELECT 1 FROM assignments a WHERE a.id=w.assignment AND a.student=w.account AND '+ASSIGN_SCOPE+')) ORDER BY received DESC LIMIT 500',(student,'practice'))]

def grade(c,teacher,receipt,grade,feedback,reviewed):
 return c.execute('UPDATE work SET grade=?,feedback=?,reviewed=? WHERE receipt=? AND kind=? AND EXISTS(SELECT 1 FROM assignments a WHERE a.id=work.assignment AND a.student=work.account AND a.teacher=? AND '+ASSIGN_SCOPE+')',(grade,feedback,reviewed,receipt,'submission',teacher)).rowcount

def n(c,sql,args=()):return c.execute(sql,args).fetchone()['n']

def school_stats(c,school):
 counts={r['role']:r['n'] for r in c.execute('SELECT a.role,COUNT(*) AS n FROM school_members m JOIN accounts a ON a.id=m.account WHERE m.school=? GROUP BY a.role',(school,))}
 return {'students':counts.get('student',0),'teachers':counts.get('teacher',0),'administrators':counts.get('school_admin',0),'assignments':n(c,'SELECT COUNT(*) AS n FROM assignments a JOIN school_members m ON m.account=a.student WHERE m.school=? AND '+ASSIGN_SCOPE,(school,)),'submissions':n(c,'SELECT COUNT(*) AS n FROM work w JOIN assignments a ON a.id=w.assignment AND a.student=w.account JOIN school_members m ON m.account=w.account WHERE m.school=? AND w.kind=? AND '+ASSIGN_SCOPE,(school,'submission')),'feedback_count':n(c,'SELECT COUNT(*) AS n FROM guest_feedback WHERE school=?',(school,))}

def dashboard(c,s):
 a,role,school=s['account'],s['role'],s['school'];out={'account':a,'role':role,'school':school,'data_source':'server_records','limits':{'rows':500}}
 if role=='student':
  work=receipts(c,a);out.update(assignments=assignments(c,a,role),receipts=work,counts={'received_submissions':sum(w['kind']=='submission' for w in work),'reviewed_submissions':sum(w['kind']=='submission' and bool(w['reviewed']) for w in work),'practice_receipts':sum(w['kind']=='practice' for w in work)},counts_scope='latest 500 receipts')
 elif role=='teacher':
  rows=[dict(x) for x in c.execute('SELECT m.account AS student,m.class_code FROM teacher_roster r JOIN school_members m ON m.account=r.student JOIN school_members t ON t.account=r.teacher AND t.school=m.school WHERE r.teacher=? ORDER BY m.class_code,m.account LIMIT 500',(a,))];work=inbox(c,a);out.update(roster=rows,assignments=assignments(c,a,role),inbox=work,counts={'roster':len(rows),'awaiting_review':sum(not w['reviewed'] for w in work),'reviewed':sum(bool(w['reviewed']) for w in work)},counts_scope='latest 500 rows per list')
 elif role=='school_admin':
  out.update(counts=school_stats(c,school),roster=[dict(x) for x in c.execute('SELECT m.account,a.role,m.class_code FROM school_members m JOIN accounts a ON a.id=m.account WHERE m.school=? ORDER BY a.role,m.class_code,m.account LIMIT 500',(school,))],classes=[dict(x) for x in c.execute('SELECT m.class_code,COUNT(*) AS n FROM school_members m JOIN accounts a ON a.id=m.account WHERE m.school=? AND a.role=? GROUP BY m.class_code ORDER BY m.class_code',(school,'student'))])
 elif role=='platform_owner':
  out.update(schools=[{**dict(x),**school_stats(c,x['id'])} for x in c.execute('SELECT id,name,country FROM schools ORDER BY id LIMIT 500')],general_feedback_count=n(c,'SELECT COUNT(*) AS n FROM guest_feedback WHERE school=?',('general',)),analytics_note='Counts of actual database records, not active users or adoption estimates. No student-level records.')
 else:raise ValueError('Invalid role')
 return out

def feedback_rows(c,s):
 if s['role']=='platform_owner':sql='SELECT school,category,message,activity,received,receipt FROM guest_feedback ORDER BY received DESC LIMIT 500';args=()
 elif s['role']=='school_admin':sql='SELECT school,category,message,activity,received,receipt FROM guest_feedback WHERE school=? ORDER BY received DESC LIMIT 500';args=(s['school'],)
 else:return None
 return [dict(x) for x in c.execute(sql,args)]
