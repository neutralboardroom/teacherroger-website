"""Synthetic account test; real browser, isolated database."""
import sys,tempfile,threading,secrets
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend-r36' if (ROOT/'backend-r36/server.py').exists() else ROOT))
import server,tenants,feedback,lifecycle
assert not server.PG_URL and not server.PRODUCTION
with tempfile.TemporaryDirectory() as tmp:
 server.DB=tmp+'/queue.sqlite';server.init();feedback.init(server);tenants.init(server);lifecycle.init(server);server.ENABLE_ACCOUNTS=True
 for school in ['qa-th','qa-vn']:tenants.create_school(server,school,school,'TH' if school=='qa-th' else 'VN')
 pw=secrets.token_urlsafe(24);phrase=secrets.token_urlsafe(24);answer='Synthetic private answer only';server.add_account('qa-student','student',pw,'qa-th','M1/1');server.add_account('qa-other','student',pw,'qa-vn','M1/1');server.add_account('qa-teacher','teacher',pw,'qa-th','');tenants.link(server,'qa-teacher','qa-student')
 with server.db() as c:c.execute('INSERT INTO assignments VALUES(?,?,?,?,?,?)',('qa-task','qa-teacher','qa-student','Test draft','Write one sentence.',server.now()))
 s=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);server.ORIGIN=f'http://127.0.0.1:{s.server_port}';threading.Thread(target=s.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as p:
   b=p.chromium.launch(args=['--no-sandbox']);ctx=b.new_context(viewport={'width':390,'height':844});page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(server.ORIGIN+'/account')
   def login(user):
    page.get_by_label('Account ID').fill(user);page.get_by_label('Password').fill(pw);page.get_by_role('button',name='Sign in',exact=True).click();page.get_by_role('heading',name='Student dashboard',exact=True).wait_for()
   def logout():
    page.get_by_role('button',name='Sign out',exact=True).click();page.get_by_role('heading',name='Sign in',exact=True).wait_for()
   def unlock(secret):
    page.get_by_label('Offline passphrase').fill(secret);page.get_by_role('button',name='Enable or unlock offline drafts').click()
   login('qa-student');unlock(phrase);page.get_by_text('0 encrypted drafts awaiting server receipt',exact=True).wait_for();ctx.set_offline(True);page.get_by_label('Answer for Test draft').fill(answer);page.get_by_role('button',name='Save encrypted draft').click();page.get_by_text('1 encrypted drafts awaiting server receipt',exact=True).wait_for();stored=page.evaluate('JSON.stringify(localStorage)');assert all(x not in stored for x in [answer,phrase,pw,'qa-student']);assert page.get_by_text('Saved encrypted draft on this device; not submitted',exact=True).is_visible()
   page.route('**/api/sync',lambda route:route.fulfill(status=200,json={'receipt':'fake'}));ctx.set_offline(False);page.get_by_text('Saved drafts retained:',exact=False).wait_for();assert page.evaluate('JSON.stringify(localStorage)')==stored;page.unroute('**/api/sync');page.get_by_role('button',name='Lock offline drafts',exact=True).click();page.get_by_text('Offline queue locked',exact=True).wait_for();logout();login('qa-other');unlock(phrase);page.get_by_text('0 encrypted drafts awaiting server receipt',exact=True).wait_for();logout();login('qa-student');unlock('wrong-passphrase-only');page.get_by_text('Offline passphrase incorrect',exact=True).wait_for();unlock(phrase);page.get_by_text('1 encrypted drafts awaiting server receipt',exact=True).wait_for();page.get_by_role('button',name='Send saved drafts').click();page.get_by_text('1 encrypted drafts received by server',exact=True).wait_for();page.get_by_text('0 encrypted drafts awaiting server receipt',exact=True).wait_for();assert answer not in page.evaluate('JSON.stringify(localStorage)');assert not errors,errors
   with server.db() as c:assert c.execute('SELECT COUNT(*) n FROM work WHERE account=? AND assignment=?',('qa-student','qa-task')).fetchone()['n']==1
   logout();ctx.close();b.close();print('PASS R47 encrypted offline draft, no plaintext, mismatched receipt retained, wrong passphrase rejected, account separation and verified sync',flush=True)
 finally:s.shutdown();s.server_close()
