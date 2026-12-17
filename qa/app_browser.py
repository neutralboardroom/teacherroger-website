"""Real-origin Chromium test. Uses only synthetic guest progress, never real accounts."""
import json, hashlib, threading, os, tempfile, time
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; PUBLIC=ROOT/'app'/'public'
if not PUBLIC.exists():PUBLIC=ROOT/'public'
class Handler(SimpleHTTPRequestHandler):
    extensions_map={**SimpleHTTPRequestHandler.extensions_map,'.webmanifest':'application/manifest+json'}
    def log_message(self,*args):pass
s=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(PUBLIC)))
threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}/'
with sync_playwright() as p:
    args={'args':['--no-sandbox','--disable-gpu']}
    if os.environ.get('TR_CHROMIUM'):args['executable_path']=os.environ['TR_CHROMIUM']
    b=p.chromium.launch(**args)
    for width,height in [(1366,768),(390,844)]:
        with tempfile.TemporaryDirectory() as tmp:
            c=b.new_context(viewport={'width':width,'height':height},accept_downloads=True);page=c.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
            assert page.goto(url,timeout=30000).status==200;assert page.locator('.brand').inner_text().replace('\n',' ').strip()=='TR Teacher Roger';assert 'ENGLISH LEARNING CENTRE' not in page.locator('body').inner_text();assert page.locator('.tr40Intro').is_visible();assert page.locator('.chapterCard').count()>0;page.locator('#tr41FindBtn').click();f=page.locator('#tr41Find');assert '380 results' in f.locator('[role=status]').inner_text();f.get_by_label('Search all learning').fill('M1:6:1');f.get_by_label('Activity type').select_option('chapter');assert f.locator('.tr41Results button').count()==1;f.locator('.tr41Results button').first.click();assert page.locator('main h1').inner_text()=='Weather now';page.locator('#navHome').click();page.locator('#tr41FindBtn').click();f.get_by_label('Activity type').select_option('shared');f.get_by_label('Search all learning').fill('chapter:M1:6:1');assert f.locator('.tr41Results button').count()==1;f.locator('.tr41Results button').first.click();assert page.locator('#tr30Practice h2').inner_text()=='Weather now';page.locator('#tr30Practice').get_by_role('button',name='Close / ปิด').click()
            
            for attempt in range(60):
                if page.evaluate('() => navigator.serviceWorker.controller!==null'):break
                page.wait_for_timeout(500)
            else:raise AssertionError('Service worker did not take control')
            assert page.evaluate('''async()=>{const c=await caches.open('tr-student-public-r47-guest1');return (await c.keys()).length}''')==8
            page.locator('#tr46StartBtn').click();start=page.locator('#tr46Start');assert start.is_visible() and start.locator('li').count()==5;start.get_by_role('button',name='Close · ปิด').click();assert page.locator('#tr46UpdateNotice').is_hidden();page.locator('#tr43DashboardBtn').click();dash=page.locator('#tr43Dashboard');assert dash.locator('.tr43Stat').count()==4;dash.get_by_role('button',name='Close · ปิด').click();page.locator('#navSharedPractice').click();d=page.locator('#tr30Practice');assert d.locator('.tr30Grid button').count()==283
            d.locator('input[type=checkbox]').check();d.locator('.tr30Grid button').first.click();row=page.evaluate('JSON.parse(document.getElementById("tr30Data").textContent)[0]');d.get_by_role('button',name=row['correct'],exact=True).click();d.get_by_role('button',name='Mark practised / ฝึกแล้ว').click();d.get_by_role('button',name='Close / ปิด').click()
            page.locator('#trRecoveryBtn').click();rec=page.locator('#trRecovery');backup=Path(tmp)/'progress.json'
            with page.expect_download() as download:rec.get_by_role('button',name='Download progress backup').click()
            download.value.save_as(backup);data=json.loads(backup.read_text());assert row['id'] in data['records']['tr-classroom-shared-practice-v1']['completed']
            rec.get_by_role('button',name='Close · ปิด').click();c.set_offline(True);page.reload(timeout=30000);page.locator('#tr43DashboardBtn').click();assert any(x.startswith('1 /') for x in dash.locator('.tr43Stat strong').all_inner_texts());dash.get_by_role('button',name='Close · ปิด').click();page.locator('#navSharedPractice').click();assert '1 / 283' in d.locator('.tr30Stats').inner_text();d.get_by_role('button',name='Close / ปิด').click()
            page.locator('#trRecoveryBtn').click();
            with page.expect_navigation(wait_until='load'):rec.get_by_role('button',name='Remove remembered progress').click()
            page.locator('#trRecoveryBtn').click();rec.get_by_label('Choose progress backup').set_input_files(backup);
            with page.expect_navigation(wait_until='load'):rec.get_by_role('button',name='Merge backup into this device').click()
            page.locator('#navSharedPractice').click();assert '1 / 283' in d.locator('.tr30Stats').inner_text();assert not errors,errors
            d.get_by_role('button',name='Close / ปิด').click();page.goto(url+'?school=suansriwittaya');assert page.evaluate('window.TR_SCHOOL')=='suansriwittaya';assert page.locator('.tr42School strong').inner_text().startswith('Suansriwittaya School');c.set_offline(False);c.close();print('PASS real-origin offline cache, practice persistence, export/clear/restore',width,flush=True)
    b.close()
s.shutdown()
