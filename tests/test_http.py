import http.client,json,tempfile,threading,unittest
from unittest.mock import patch
from backend.core import default_model
from pathlib import Path
from http.server import ThreadingHTTPServer
from backend import server
from backend.storage import Store

class HTTPTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old=server.STORE,server.INVITE,server.SECURE_COOKIE,server.SINGLE_USER
        server.STORE=Store(Path(self.temp.name)/"test.db")
        server.INVITE="";server.SECURE_COOKIE=False;server.SINGLE_USER=False
        server.AUTH_ATTEMPTS.clear()
        self.a=server.STORE.create("alice","longpassword")
        self.b=server.STORE.create("bob","otherpassword")
        self.http=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.http.shutdown();self.http.server_close();self.thread.join()
        server.STORE,server.INVITE,server.SECURE_COOKIE,server.SINGLE_USER=self.old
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
    def test_builtin_model_mode(self):
        a=self.login("alice","longpassword")
        row={"model":"test-model","url":"https://example.com","key":"secret","vision":True}
        self.assertIs(default_model({"a":row},"a"),row)
        with self.assertRaises(ValueError):default_model({"a":row},"missing")
        with patch.object(server,"DEFAULT_MODEL",row):
            status,cfg,_=self.request("/api/config",cookie=a)
            self.assertEqual(status,200)
            self.assertEqual(set(cfg),{"available","vision","search"})
            self.assertTrue(cfg["available"])
            self.assertTrue(cfg["vision"])
            self.assertEqual(self.request("/api/models/save",{},a)[0],403)
            self.assertEqual(self.request("/api/models/delete",{},a)[0],403)
            called=[]
            def fake_stream(selected,messages):
                called.append(selected)
                yield {"type":"delta","text":"hello"}
            with patch.object(server,"stream",fake_stream):
                c=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=10)
                try:
                    c.request("POST","/api/chat",body=json.dumps({"model":"custom:untrusted","messages":[{"role":"user","content":"hello"}]}),headers={"Cookie":a,"Content-Type":"application/json","X-May-Request":"1"})
                    response=c.getresponse()
                    self.assertEqual(response.status,200)
                    events=[json.loads(line) for line in response.read().splitlines()]
                    self.assertTrue(any(e.get("type")=="delta" for e in events))
                    self.assertEqual(called,[row])
                finally:c.close()

    def test_personal_mode_without_login(self):
        owner=server.STORE.bootstrap_personal()
        self.assertEqual(server.STORE.bootstrap_personal(),owner)
        token=self.login("bob","otherpassword")
        with patch.object(server,"SINGLE_USER",True):
            status,auth,_=self.request("/api/auth",cookie=token)
            self.assertEqual(status,200)
            self.assertTrue(auth["singleUser"])
            self.assertFalse(auth["registration"])
            self.assertEqual(auth["user"],owner)
            self.assertEqual(self.request("/api/threads")[0],200)
            self.assertEqual(self.request("/api/config")[0],200)
            for route in ("login","register","logout"):
                self.assertEqual(self.request("/api/"+route,{})[0],403)
            data={"revision":0,"threads":[{"id":"personal","title":"私有记录","updated":1,"messages":[{"id":"m","role":"user","content":"hello"}]}]}
            self.assertEqual(self.request("/api/threads",data,header=False)[0],403)
            self.assertEqual(self.request("/api/threads",data)[0],200)
            self.assertEqual(server.STORE.get(owner["id"])["threads"],data["threads"])
            self.assertEqual(server.STORE.get(self.b["id"])["threads"],[])

    def test_static_javascript_mime(self):
        root=Path(self.temp.name)/"dist";root.mkdir()
        (root/"index.html").write_text("<html>May</html>")
        (root/"assets").mkdir()
        (root/"assets"/"app.js").write_text("console.log('May')")
        with patch.object(server,"ROOT",root):
            c=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=10)
            try:
                c.request("GET","/assets/app.js")
                r=c.getresponse()
                self.assertEqual(r.status,200)
                self.assertIn("javascript",r.getheader("Content-Type"))
                self.assertIn(b"May",r.read())
                c.request("GET","/assets/missing.js")
                r=c.getresponse()
                self.assertEqual(r.status,404)
                r.read()
            finally:c.close()

    def test_invited_registration_owner_migration_and_password_change(self):
        owner=server.STORE.bootstrap_personal()
        saved={"revision":0,"threads":[{"id":"old","title":"旧数据","updated":1,"messages":[{"id":"m","role":"user","content":"private"}]}]}
        server.STORE.reset_password(owner["id"],"owner-initial-password")
        owner_cookie=self.login("may","owner-initial-password")
        self.assertEqual(self.request("/api/threads",saved,owner_cookie)[0],200)
        server.STORE.reset_password(owner["id"],"owner-new-password")
        self.assertEqual(server.STORE.get(owner["id"])["threads"],saved["threads"])
        self.assertEqual(self.request("/api/threads",cookie=owner_cookie)[0],401)
        self.assertEqual(server.STORE.login("may","owner-new-password"),owner)
        with patch.object(server,"INVITE","test-invite"),patch.object(server,"OPEN_REGISTRATION",False):
            self.assertTrue(self.request("/api/auth")[1]["registration"])
            self.assertEqual(self.request("/api/register",{"username":"newuser","password":"new-password","invite":"bad"})[0],403)
            status,body,token=self.request("/api/register",{"username":"newuser","password":"new-password","invite":"test-invite"})
            self.assertEqual(status,200)
            cookie=token.split(";")[0]
            self.assertNotEqual(body["user"]["id"],owner["id"])
            self.assertEqual(self.request("/api/threads",cookie=cookie)[1]["threads"],[])
            other=server.STORE.issue(body["user"])
            self.assertEqual(self.request("/api/account/password",{"current":"incorrect","password":"changed-password"},cookie)[0],400)
            self.assertEqual(self.request("/api/account/password",{"current":"new-password","password":"changed-password"},cookie)[0],200)
            self.assertEqual(self.request("/api/threads",cookie=cookie)[0],401)
            self.assertIsNone(server.STORE.session(other))
            self.assertIsNone(server.STORE.login("newuser","new-password"))
            self.assertEqual(server.STORE.login("newuser","changed-password"),body["user"])
    def test_account_switch_blocks_stale_tab(self):
        cookie=self.login("bob","otherpassword")
        c=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=10)
        try:
            c.request("GET","/api/threads",headers={"Cookie":cookie,"X-May-Account":self.a["id"]})
            self.assertEqual(c.getresponse().status,409)
        finally:c.close()
    def test_incremental_sync_and_asset_cleanup_http(self):
        a=self.login("alice","longpassword")
        first={"id":"inc1","title":"One","updated":1,"messages":[{"id":"m1","role":"user","content":"hi"}]}
        status,body,_=self.request("/api/threads/sync",{"upserts":[first],"deletes":[],"threadRevs":{}},a)
        self.assertEqual(status,200)
        self.assertEqual(body["threadRevs"],{"inc1":1})
        status,loaded,_=self.request("/api/threads",cookie=a)
        self.assertEqual(status,200)
        self.assertEqual(loaded["threadRevs"],{"inc1":1})
        # Stale revision triggers 409 without overwriting.
        status,_,_=self.request("/api/threads/sync",{"upserts":[{**first,"title":"Bad"}],"deletes":[],"threadRevs":{"inc1":0}},a)
        self.assertEqual(status,409)
        # Cleanup endpoint requires auth and validates keep lists.
        self.assertEqual(self.request("/api/assets/cleanup",{"keepImages":[],"keepFiles":[]})[0],401)
        status,cleaned,_=self.request("/api/assets/cleanup",{"keepImages":[],"keepFiles":[]},a)
        self.assertEqual(status,200)
        self.assertEqual(cleaned,{"deletedImages":0,"deletedFiles":0})

