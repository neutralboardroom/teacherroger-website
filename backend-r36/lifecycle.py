"""R45 account lifecycle: explicit operator actions; no public registration or recovery tokens."""
import secrets

def init(m):
 with m.db() as c:c.executescript('CREATE TABLE IF NOT EXISTS suspended_accounts (account TEXT PRIMARY KEY REFERENCES accounts(id), changed TEXT NOT NULL);')

def active(c,account):
 return not c.execute('SELECT 1 FROM suspended_accounts WHERE account=?',(account,)).fetchone()

def revoke(m,account,suspend=True):
 with m.db() as c:
  if not c.execute('SELECT 1 FROM accounts WHERE id=?',(account,)).fetchone():raise ValueError('Unknown account')
  if suspend:c.execute('INSERT INTO suspended_accounts VALUES(?,?) ON CONFLICT(account) DO NOTHING',(account,m.now()))
  else:c.execute('DELETE FROM suspended_accounts WHERE account=?',(account,))
  c.execute('DELETE FROM sessions WHERE account=?',(account,))

def reset(m,account,pw):
 if not isinstance(pw,str) or not 12<=len(pw)<=128:raise ValueError('Invalid password length')
 salt=secrets.token_hex(16);h=m.password(pw,salt)
 with m.db() as c:
  if not c.execute('SELECT 1 FROM accounts WHERE id=?',(account,)).fetchone():raise ValueError('Unknown account')
  c.execute('UPDATE accounts SET salt=?,hash=? WHERE id=?',(salt,h,account));c.execute('DELETE FROM sessions WHERE account=?',(account,))

def change(m,c,account,current,new):
 if not isinstance(current,str) or not 1<=len(current)<=128 or not isinstance(new,str) or not 12<=len(new)<=128 or current==new:return False
 row=c.execute('SELECT salt,hash FROM accounts WHERE id=?',(account,)).fetchone()
 if not row or not secrets.compare_digest(m.password(current,row['salt']),row['hash']):return False
 salt=secrets.token_hex(16);h=m.password(new,salt)
 # Conditional write prevents a concurrent password change from being silently overwritten.
 result=c.execute('UPDATE accounts SET salt=?,hash=? WHERE id=? AND hash=?',(salt,h,account,row['hash']))
 if result.rowcount!=1:return False
 c.execute('DELETE FROM sessions WHERE account=?',(account,));return True
