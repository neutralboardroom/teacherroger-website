"""Hosted genuine browser integration with an isolated SQLite DB; synthetic data only."""
import sys, tempfile, threading, secrets, json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
# Runs from either local continuation or hosted repo.
sys.path.insert(0,str(ROOT/'backend-r36' if (ROOT/'backend-r36/server.py').exists() else ROOT))
import server,tenants,feedback,lifecycle
assert not server.PG_URL and not server.PRODUCTION, 'Browser fixture must be isolated SQLite only'
with tempfile.TemporaryDirectory() as tmp:
 server.DB=tmp+'/browser.sqlite';server.init();feedback.init(server);tenants.init(server);lifecycle.init(server);server.ENABLE_ACCOUNTS=True
 schools=('demo-th','demo-vn');pw=secrets.token_urlsafe(24)
 for school,country in zip(schools,('TH','VN')):tenants.create_school(server,school,'Synthetic '+country,country)
 for user,role,school in [('qa-teacher','teacher',schools[0]),('qa-student','student',schools[0]),('qa-unlinked','student',schools[0]),('qa-vn','student',schools[1]),('qa-admin','school_admin',schools[0]),('qa-vn-admin','school_admin',schools[1]),('qa-owner','platform_owner',None)]:server.add_account(user,role,pw,school,'M1/1' if role=='student' else '')
 tenants.link(server,'qa-teacher','qa-student')
 with server.db() as c:
  for i,school in enumerate(schools):c.execute('INSERT INTO guest_feedback VALUES(?,?,?,?,?,?,?)',('qa-fb-'+str(i),school,'lesson','Synthetic '+school+' feedback','',server.now(),'TRF-'+secrets.token_hex(12)))
 s=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);server.ORIGIN=f'http://127.0.0.1:{s.server_port}';threading.Thread(target=s.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as p:
   b=p.chromium.launch(args=['--no-sandbox']);
   for width,height in [(1366,768),(390,844)]:
    ctx=b.new_context(viewport={'width':width,'height':height});page=ctx.new_page();errs=[];page.on('pageerror',lambda e:errs.append(str(e)));assert page.goto(server.ORIGIN+'/account').status==200
    def login(account,title):
     page.get_by_label('Account ID').fill(account);page.get_by_label('Password').fill(pw);page.get_by_role('button',name='Sign in',exact=True).click();page.get_by_role('heading',name=title,exact=True).wait_for();assert page.locator('#password').input_value()=='';assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    def logout():
     page.get_by_role('button',name='Sign out',exact=True).click();page.get_by_role('heading',name='Sign in',exact=True).wait_for();assert page.locator('#view').inner_text()=='';assert ctx.request.get(server.ORIGIN+'/api/dashboard').status==401
    login('qa-teacher','Teacher dashboard');student_select=page.get_by_label('Student',exact=True);student_select.wait_for();assert student_select.locator('option').count()==1,student_select.inner_text();assert student_select.locator('option').first.get_attribute('value')=='qa-student';title='Synthetic task '+str(width);page.get_by_label('Title',exact=True).fill(title);page.get_by_label('Instructions').fill('Write one sentence.');page.get_by_role('button',name='Create assignment',exact=True).click();page.get_by_text('Assignment created by server',exact=True).wait_for();page.get_by_role('cell',name=title,exact=True).wait_for();page.screenshot(path=str(Path(tmp)/f'teacher-{width}.png'));logout()
    login('qa-student','Student dashboard');page.get_by_label('Assignment status').select_option('Not received');page.get_by_label('Answer for '+title,exact=True).fill('A synthetic answer.');page.get_by_label('Answer for '+title,exact=True).locator('..').locator('..').get_by_role('button',name='Submit work',exact=True).click();page.get_by_text('Server received:',exact=False).wait_for();page.get_by_role('heading',name='Receipts and returned feedback').wait_for();assert 'TRF-' not in page.locator('#status').inner_text();page.screenshot(path=str(Path(tmp)/f'student-{width}.png'));logout()
    login('qa-teacher','Teacher dashboard');page.get_by_label('Review status').select_option('Awaiting review');item=page.locator('.entry').filter(has_text=title);item.get_by_label('Grade',exact=True).fill('9/10');item.get_by_label('Feedback',exact=True).fill('Synthetic reviewed');item.get_by_role('button',name='Return feedback').click();page.get_by_text('Feedback saved by server',exact=True).wait_for();logout()
    login('qa-student','Student dashboard');assert 'Synthetic reviewed' in page.locator('table').inner_text();logout()
    login('qa-vn','Student dashboard');assert 'No assigned work' in page.locator('#view').inner_text() and title not in page.locator('#view').inner_text();logout()
    login('qa-admin','School administrator dashboard');assert 'qa-student' in page.locator('#view').inner_text() and 'qa-vn' not in page.locator('#view').inner_text();page.get_by_label('Search school roster').fill('qa-student');assert page.get_by_role('cell',name='qa-unlinked',exact=True).count()==0;page.get_by_label('Search school roster').fill('');page.get_by_role('button',name='Check notification delivery status').click();page.get_by_text('Email notification delivery disabled',exact=True).wait_for();page.get_by_role('button',name='Load received suggestions').click();page.get_by_text('Synthetic demo-th feedback',exact=True).wait_for();assert 'Synthetic demo-vn feedback' not in page.locator('#view').inner_text();page.screenshot(path=str(Path(tmp)/f'admin-{width}.png'));logout()
    login('qa-owner','Platform owner dashboard');assert page.get_by_text('Registered school records',exact=True).count()==1;assert 'Synthetic TH' in page.locator('#view').inner_text() and 'Synthetic VN' in page.locator('#view').inner_text();assert 'qa-student' not in page.locator('#view').inner_text();page.get_by_label('Search schools').fill('Synthetic VN');assert page.get_by_role('cell',name='Synthetic TH',exact=True).count()==0;page.get_by_label('Search schools').fill('');page.get_by_role('button',name='Load received suggestions').click();page.get_by_text('Synthetic demo-vn feedback',exact=True).wait_for();page.get_by_label('Search suggestions').fill('demo-vn');assert page.get_by_text('Synthetic demo-th feedback',exact=True).count()==0;page.get_by_label('Search suggestions').fill('');page.screenshot(path=str(Path(tmp)/f'owner-{width}.png'));logout();assert not errs,errs;assert page.evaluate('localStorage.length===0 && sessionStorage.length===0');print('PASS R47 real-origin role dashboards, scoped roster, assignment, receipt, grade, feedback, logout',width,flush=True);ctx.close()
   b.close()
 finally:s.shutdown();s.server_close()
