from pathlib import Path
import sys,tempfile,threading,json,secrets,contextlib,io
from http.client import HTTPConnection
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server,feedback
with tempfile.TemporaryDirectory() as d:
 server.DB=d+'/feedback.sqlite';server.init();feedback.init(server);server.ENABLE_ACCOUNTS=False;feedback.ENABLED=True
 s=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);threading.Thread(target=s.serve_forever,daemon=True).start()
 def call(method,path,body=None,origin='https://teacherroger.com'):
  c=HTTPConnection('127.0.0.1',s.server_port,timeout=10);h={'Origin':origin,'Content-Type':'application/json'};c.request(method,path,json.dumps(body) if body else None,h);r=c.getresponse();v=r.read();result=(r.status,dict(r.getheaders()),json.loads(v) if v else None);c.close();return result
 d={'school':'suansriwittaya','category':'lesson','message':'Synthetic suggestion','op':'a'*8+'-aaaa-aaaa-aaaa-'+'b'*12,'activity':'M1:6:1'}
 assert call('OPTIONS','/api/feedback')[0]==204
 assert call('POST','/api/feedback',d,'https://invalid.example')[0]==403
 code,h,j=call('POST','/api/feedback',d);assert code==200 and h['Access-Control-Allow-Origin']=='https://teacherroger.com';assert call('POST','/api/feedback',d)[2]==j
 assert call('GET','/api/receipts')[0]==503
 assert call('GET','/api/feedback')[0]==503
 out=io.StringIO()
 with contextlib.redirect_stdout(out):feedback.export(server)
 assert json.loads(out.getvalue())[0]['receipt']==j['receipt']
 feedback.ENABLED=False;assert call('POST','/api/feedback',d)[0]==503
 s.shutdown();s.server_close();print('PASS HTTP CORS, gated account access, receipt, retry, protected CLI review, feedback disable')
