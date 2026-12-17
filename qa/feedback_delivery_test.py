import sys,json,uuid,os
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'backend-r36' if (root/'backend-r36/server.py').exists() else root));import server,feedback,feedback_delivery,tenants,lifecycle
from tempfile import TemporaryDirectory
with TemporaryDirectory() as tmp:
 if not server.PG_URL:server.DB=tmp+'/qa.sqlite'
 server.init();feedback.init(server);tenants.init(server);lifecycle.init(server)
 assert not os.getenv('TR_ENABLE_EMAIL_DELIVERY')=='true'
 op=str(uuid.uuid4());data={'op':op,'school':'general','category':'lesson','message':'Synthetic QA suggestion only','activity':''};code,j=feedback.accept(server,data);assert code==200;assert feedback.accept(server,data)[1]==j
 try:
  with server.db() as c:assert c.execute('SELECT COUNT(*) n FROM feedback_delivery WHERE receipt=?',(j['receipt'],)).fetchone()['n']==1
  try:feedback_delivery.configuration();raise AssertionError('not gated')
  except RuntimeError:pass
  def failure(row,config):assert row['receipt']==j['receipt'];raise OSError('mock')
  assert feedback_delivery.deliver_one(server,failure,None)['state']=='retry'
  def fake(row,config):assert 'message' not in row and row['receipt']==j['receipt'];return 'mock-provider-123'
  assert feedback_delivery.deliver_one(server,fake,None)['state']=='sent';assert feedback_delivery.deliver_one(server,fake,None) is None
  print('PASS R47 feedback queue transactional dedup, fail-closed, retry, sent state; simulated provider, no email sent',flush=True)
 finally:
  with server.db() as c:c.execute('DELETE FROM feedback_delivery WHERE receipt=?',(j['receipt'],));c.execute('DELETE FROM guest_feedback WHERE op=?',(op,))
