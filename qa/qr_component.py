from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).parent
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox']);page=b.new_page(viewport={'width':1366,'height':768});errs=[];page.on('pageerror',lambda e:errs.append(str(e)));page.set_content((root/'qr_component.html').read_text());page.locator('#tr45QRBtn').click();d=page.locator('#tr45QR');assert d.is_visible();assert d.locator('img').evaluate('(x)=>x.complete&&x.naturalWidth>0');assert 'https://teacherroger.com/go' in d.inner_text();assert d.locator('img').get_attribute('src').startswith('data:image/png;base64,');d.get_by_role('button',name='Close / ปิด').click();d.wait_for(state='hidden',timeout=5000);assert page.locator('#tr35PlannerBtn').is_visible();assert not errs,errs;print('PASS exact isolated QR block open, image, close, existing anchor; full classroom application not tested',flush=True);b.close()
