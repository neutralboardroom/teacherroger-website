"""Run before binding public port. Synthetic records only; never enable real public accounts."""
from http.client import HTTPConnection
import json, secrets, threading
from concurrent.futures import ThreadPoolExecutor

def qualify(m):
    prefix='qa_'+secrets.token_hex(8)
    teacher,student,other,teacher2=[prefix+'_'+x for x in ('t','s','o','t2')]
    ids=(teacher,student,other,teacher2)
    pw=secrets.token_urlsafe(24)
    old_enabled,old_origin=m.ENABLE_ACCOUNTS,m.ORIGIN
    http=None
    try:
        for a,r in zip(ids,('teacher','student','student','teacher')):m.add_account(a,r,pw)
        # No public listener exists yet. Only this isolated loopback test server uses enabled accounts.
        http=m.ThreadingHTTPServer(('127.0.0.1',0),m.Handler)
        port=http.server_port;m.ORIGIN=f'http://127.0.0.1:{port}';m.ENABLE_ACCOUNTS=True
        threading.Thread(target=http.serve_forever,daemon=True).start()
        def call(path,data=None,session=None,origin=None,csrf=None):
            headers={'Origin':origin or m.ORIGIN}
            if session: headers.update({'Cookie':session[0],'X-CSRF-Token':session[1] if csrf is None else csrf})
            if data is not None:headers['Content-Type']='application/json'
            c=HTTPConnection('127.0.0.1',port,timeout=20)
            try:
                c.request('POST' if data is not None else 'GET',path,body=json.dumps(data) if data is not None else None,headers=headers)
                r=c.getresponse();return r.status,json.loads(r.read()),dict(r.getheaders())
            finally:c.close()
        def login(a):
            status,j,h=call('/api/login',{'account':a,'password':pw});assert status==200
            assert 'HttpOnly' in h['Set-Cookie'] and 'SameSite=Strict' in h['Set-Cookie']
            if m.PRODUCTION:assert 'Secure' in h['Set-Cookie']
            return h['Set-Cookie'].split(';')[0],j['csrf']
        t,s,o,t2=map(login,ids)
        status,j,_=call('/api/teacher/assign',{'student':student,'title':'Synthetic QA only','prompt':'Write a sentence.'},t);assert status==201;aid=j['id']
        assert call('/api/assignments',session=o)[1]==[]
        op={'account':student,'op':prefix.replace('_','-')+'-submission-001','kind':'submission','assignment':aid,'payload':'Synthetic QA answer.','completed':'2026-12-17T01:00:00Z'}
        assert call('/api/sync',op,o)[0]==403
        assert call('/api/sync',op,s,csrf='bad')[0]==403
        assert call('/api/sync',op,s,origin='https://invalid.example')[0]==403
        assert call('/api/sync',op)[0]==401
        def retry(_):
            status,j,h=call('/api/sync',op,s);assert status==200 and h['Cache-Control']=='no-store';return j['receipt']
        with ThreadPoolExecutor(max_workers=4) as pool:receipts=set(pool.map(retry,range(12)))
        assert len(receipts)==1;receipt=receipts.pop()
        assert call('/api/sync',{**op,'payload':'Conflict'},s)[0]==409
        status,j,_=call('/api/teacher/inbox',session=t);assert status==200 and len(j)==1 and j[0]['receipt']==receipt
        assert call('/api/teacher/inbox',session=t2)[1]==[]
        grade={'receipt':receipt,'grade':'9/10','feedback':'Synthetic feedback'}
        assert call('/api/teacher/grade',grade,t2)[0]==404
        assert call('/api/teacher/grade',grade,t)[0]==200
        status,j,_=call('/api/receipts',session=s);assert status==200 and j[0]['receipt']==receipt and j[0]['grade']=='9/10'
        assert call('/api/logout',{},s)[0]==200
        assert call('/api/receipts',session=s)[0]==401
        m.ENABLE_ACCOUNTS=False
        assert call('/api/login',{'account':student,'password':pw})[0]==503
        assert call('/healthz')[0]==200
    finally:
        if http:http.shutdown();http.server_close()
        m.ENABLE_ACCOUNTS,m.ORIGIN=old_enabled,old_origin
        # IDs are unpredictable and scoped to this invocation; no other records touched.
        with m.db() as c:
            for a in ids:
                c.execute('DELETE FROM work WHERE account=?',(a,))
                c.execute('DELETE FROM sessions WHERE account=?',(a,))
            for a in ids:c.execute('DELETE FROM assignments WHERE teacher=? OR student=?',(a,a))
            for a in ids:c.execute('DELETE FROM accounts WHERE id=?',(a,))
        with m.db() as c:
            for a in ids:assert not c.execute('SELECT 1 FROM accounts WHERE id=?',(a,)).fetchone()
    return {'database':'postgresql' if m.PG_URL else 'sqlite','api':'pass','parallel_retries':12,'receipt_count':1,'authorization':'pass','grading':'pass','logout':'pass','cleanup':'pass','public_accounts':'disabled' if not old_enabled else 'enabled'}
