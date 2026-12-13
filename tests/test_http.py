import http.client,json,tempfile,threading,unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from backend import server
from backend.storage import Store

class HTTPTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old=server.STORE,server.INVITE,server.SECURE_COOKIE
        server.STORE=Store(Path(self.temp.name)/"test.db")
        server.INVITE="";server.SECURE_COOKIE=False
        server.AUTH_ATTEMPTS.clear()
        self.a=server.STORE.create("alice","longpassword")
        self.b=server.STORE.create("bob","otherpassword")
        self.http=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.http.shutdown();self.http.server_close();self.thread.join()
        server.STORE,server.INVITE,server.SECURE_COOKIE=self.old
    def request(self,path,payload=None,cookie="",header=True):
        c=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=10)
        headers={"Cookie":cookie}
        if payload is not None:
            headers["Content-Type"]="application/json"
            if header:headers["X-May-Request"]="1"
        try:
            c.request("POST" if payload is not None else "GET",path,body=json.dumps(payload) if payload is not None else None,headers=headers)
            r=c.getresponse()
            return r.status,json.loads(r.read()),r.getheader("Set-Cookie")
        finally:c.close()
    def login(self,username,password):
        status,body,cookie=self.request("/api/login",{"username":username,"password":password})
        self.assertEqual(status,200)
        self.assertIn("HttpOnly",cookie)
        return cookie.split(";")[0]
    def test_session_and_history(self):
        self.assertEqual(self.request("/api/threads")[0],401)
        self.assertEqual(self.request("/api/register",{"username":"carol","password":"longpassword"})[0],403)
        a=self.login("alice","longpassword");b=self.login("bob","otherpassword")
        self.assertEqual(self.request("/api/threads",cookie=a)[1]["revision"],0)
        data={"revision":0,"threads":[{"id":"one","title":"private","updated":1,"messages":[{"id":"m","role":"user","content":"secret"}]}]}
        self.assertEqual(self.request("/api/threads",data,a)[0],200)
        self.assertEqual(self.request("/api/threads",data,a)[0],409)
        self.assertEqual(self.request("/api/threads",cookie=b)[1]["threads"],[])
        self.assertEqual(self.request("/api/threads",data,a,header=False)[0],403)
        self.assertEqual(self.request("/api/logout",{},a)[0],200)
        self.assertEqual(self.request("/api/threads",cookie=a)[0],401)
