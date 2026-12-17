from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
import threading,tempfile,json
root=Path(__file__).resolve().parents[1]; pub=root/'web/public'
if not pub.exists():pub=root/'public'
s=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(pub)));threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}/'
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox']);
 for width,height in [(1366,768),(390,844)]:
  with tempfile.TemporaryDirectory() as tmp:
   c=b.new_context(viewport={'width':width,'height':height},accept_downloads=True);page=c.new_page();errs=[];page.on('pageerror',lambda e:errs.append(str(e)));page.on('dialog',lambda d:d.accept());assert page.goto(url).status==200;assert page.locator('.brand').inner_text().replace('\n',' ').strip()=='TR Teacher Roger';assert 'ENGLISH LEARNING CENTRE' not in page.locator('body').inner_text();assert page.locator('.tr40Intro').is_visible();assert page.locator('.chapterCard').count()>0;page.locator('#tr41FindBtn').click();f=page.locator('#tr41Find');assert '380 results' in f.locator('[role=status]').inner_text();f.get_by_label('Search all learning').fill('M1:6:1');f.get_by_label('Activity type').select_option('chapter');assert f.locator('.tr41Results button').count()==1;f.locator('.tr41Results button').first.click();assert page.locator('main h1').inner_text()=='Weather now';page.locator('#navHome').click();page.locator('#tr41FindBtn').click();f.get_by_label('Activity type').select_option('shared');f.get_by_label('Search all learning').fill('chapter:M1:6:1');assert f.locator('.tr41Results button').count()==1;f.locator('.tr41Results button').first.click();assert page.locator('#tr30Practice h2').inner_text()=='Weather now';page.locator('#tr30Practice').get_by_role('button',name='Close / ปิด').click()
   assert page.locator('#trInstallBtn').count()==0 and page.locator('link[rel=manifest]').count()==0
   assert page.evaluate('async()=> (await navigator.serviceWorker.getRegistrations()).length')==0
   for nav in ['#navM1','#navM5']:
    page.locator(nav).click();assert page.locator('main').inner_text().strip()
    page.locator('#navHome').click()
   page.locator('#navSharedPractice').click();d=page.locator('#tr30Practice');assert d.locator('.tr30Grid button').count()==283
   d.locator('input[type=checkbox]').check();d.locator('.tr30Grid button').first.click();row=page.evaluate('JSON.parse(document.getElementById("tr30Data").textContent)[0]');d.get_by_role('button',name=row['correct'],exact=True).click();d.get_by_role('button',name='Mark practised / ฝึกแล้ว').click();d.get_by_role('button',name='Close / ปิด').click()
   page.reload();page.locator('#navSharedPractice').click();assert '1 / 283' in d.locator('.tr30Stats').inner_text();d.get_by_role('button',name='Close / ปิด').click()
   page.locator('#navOriginalGames').click();page.locator('#tr32GameEntry button').first.click();assert page.locator('#tr260Games').is_visible();page.get_by_text('Close games',exact=True).click()
   page.locator('#helpBtn').click();assert page.locator('#helpBox').is_visible();page.keyboard.press('Escape');page.locator('#feedbackBtn').click();assert page.locator('#notes').is_visible();page.keyboard.press('Escape')
   page.locator('#trRecoveryBtn').click();rec=page.locator('#trRecovery');backup=Path(tmp)/'progress.json'
   with page.expect_download() as download:rec.get_by_role('button',name='Download progress backup').click()
   download.value.save_as(backup);assert row['id'] in json.loads(backup.read_text())['records']['tr-classroom-shared-practice-v1']['completed']
   rec.get_by_role('button',name='Close · ปิด').click();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2');assert not errs,errs
   assert page.goto(url+'suansriwittaya/').status==200;assert page.locator('.tr42School strong').inner_text().startswith('Suansriwittaya School');assert page.evaluate('window.TR_SCHOOL')=='suansriwittaya';assert page.locator('#tr41FindBtn').is_visible();page.locator('#feedbackBtn').click();page.locator('#draft').fill('Synthetic QA suggestion');page.locator('#trFeedbackCategory').select_option('lesson')
   requests=[]
   def simulated(route):
    req=route.request;data=req.post_data_json;requests.append(data);route.fulfill(status=200,headers={'Access-Control-Allow-Origin':'*'},json={'status':'received','receipt':'TRF-'+'a'*24,'received':'2026-12-17T00:00:00Z','school':data['school']})
   page.route('https://teacherroger-student-backend-tqx7.onrender.com/api/feedback',simulated);page.locator('#trSendFeedback').click();page.get_by_text('Received successfully',exact=False).wait_for();assert requests[0]['school']=='suansriwittaya' and requests[0]['category']=='lesson';assert page.locator('#draft').input_value()=='';page.keyboard.press('Escape');assert not errs,errs
   print('PASS R42 school route and simulated receipt UI',width,flush=True)
   c.close();print('PASS R42 normal website navigation, game entry, persistence, backup, support, no PWA',width,flush=True)
 b.close()
s.shutdown()
