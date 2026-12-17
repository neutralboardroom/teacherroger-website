"""Exercise actual update with a next-version test shell, no production change or real user data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
import json,hashlib,threading,shutil,re
root=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
 extensions_map={**SimpleHTTPRequestHandler.extensions_map,'.webmanifest':'application/manifest+json'}
 def end_headers(self):self.send_header('Cache-Control','no-store');super().end_headers()
 def log_message(self,*args):pass
with TemporaryDirectory() as tmp:
 pub=Path(tmp);shutil.copytree(root/'app/public',pub,dirs_exist_ok=True);s=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=tmp));threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}/'
 try:
  with sync_playwright() as p:
   b=p.chromium.launch(args=['--no-sandbox']);c=b.new_context();page=c.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.goto(url)
   def poll(expr,why):
    for _ in range(80):
     if page.evaluate(expr):return
     page.wait_for_timeout(250)
    raise AssertionError(why)
   poll('()=>navigator.serviceWorker.controller!==null','initial worker')
   # Retain a real guest activity in local progress before installing synthetic successor.
   page.locator('#navSharedPractice').click();d=page.locator('#tr30Practice');d.locator('input[type=checkbox]').check();d.locator('.tr30Grid button').first.click();row=page.evaluate('JSON.parse(document.getElementById("tr30Data").textContent)[0]');d.get_by_role('button',name=row['correct'],exact=True).click();d.get_by_role('button',name='Mark practised / ฝึกแล้ว').click()
   # Use real service worker update mechanics, modifying only the release identifier + test marker.
   index=pub/'index.html';index.write_text(index.read_text()+"<p id='trNextTestMarker' hidden>Next test release</p>")
   install=pub/'install.js';install.write_text(install.read_text().replace('r47-guest1','r47-testnext'))
   sw=pub/'sw.js';ss=sw.read_text().replace('r47-guest1','r47-testnext');assets=list(json.loads(re.search(r'const HASHES=(.*?);',ss).group(1)));hashes={n:hashlib.sha256((pub/n).read_bytes()).hexdigest() for n in assets};sw.write_text(re.sub(r'const HASHES=.*?;','const HASHES='+json.dumps(hashes,separators=(',',':'))+';',ss,count=1))
   page.evaluate('async()=>{const r=await navigator.serviceWorker.getRegistration();await r.update()}');poll('async()=>!!(await navigator.serviceWorker.getRegistration()).waiting','successor waiting');page.locator('#tr46UpdateNotice').wait_for(state='visible',timeout=10000);assert d.is_visible() and page.locator('#trNextTestMarker').count()==0
   d.get_by_role('button',name='Close / ปิด').click();page.locator('#tr46UpdateNotice button').click();dlg=page.get_by_role('dialog',name='Install Teacher Roger');dlg.get_by_role('button',name='Apply downloaded update').click();page.locator('#trNextTestMarker').wait_for(state='attached',timeout=20000);poll('()=>navigator.serviceWorker.controller!==null','new worker');page.locator('#navSharedPractice').click();assert '1 / 283' in d.locator('.tr30Stats').inner_text();d.get_by_role('button',name='Close / ปิด').click();c.set_offline(True);page.reload();assert page.locator('#trNextTestMarker').count()==1;assert not errors,errors;c.close();b.close();print('PASS R47 real service worker update waiting, no lesson interruption, explicit apply, retained progress, offline successor reload',flush=True)
 finally:s.shutdown();s.server_close()
