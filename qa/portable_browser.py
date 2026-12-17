"""Real file-origin guest student HTML: no HTTP connection or service worker."""
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
file=ROOT/'portable/TeacherRoger_R47_Offline_Student.html'
if not file.exists():file=ROOT/'TeacherRoger_R47_Offline_Student.html'
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox']);
 for width,height in [(1366,768),(390,844)]:
  ctx=b.new_context(viewport={'width':width,'height':height},offline=True);page=ctx.new_page();errors=[];requests=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url) if r.url.startswith(('http:','https:')) else None)
  page.goto(file.as_uri());page.locator('#tr46StartBtn').click();assert page.locator('#tr46Start li').count()==5;page.locator('#tr46Start').get_by_role('button',name='Practice library').click();d=page.locator('#tr30Practice');assert d.locator('.tr30Grid button').count()==283;d.locator('.tr30Grid button').first.click();row=page.evaluate('JSON.parse(document.getElementById("tr30Data").textContent)[0]');d.get_by_role('button',name=row['correct'],exact=True).click();d.get_by_role('button',name='Mark practised / ฝึกแล้ว').click();d.get_by_role('button',name='Close / ปิด').click();page.locator('#navOriginalGames').click();page.locator('#tr32GameEntry button').first.click();assert page.locator('#tr260Games').is_visible();page.get_by_text('Close games',exact=True).click();page.locator('#feedbackBtn').click();page.locator('#draft').fill('Synthetic test');page.locator('#trSendFeedback').click();assert 'downloaded file cannot send' in page.locator('#notice').inner_text();assert not errors,errors;assert not requests,requests;ctx.close();print('PASS R47 standalone file offline learning, game, onboarding, no outbound requests',width,flush=True)
 b.close()
