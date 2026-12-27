import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import mcp, records, server
from backend.storage import Store


class McpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "mcp.sqlite3")
        self.a = self.store.create("alice", "longpassword")
        self.b = self.store.create("bob", "otherpassword")

    def test_token_lifecycle_and_isolation(self):
        created = mcp.create_token(self.store, self.a["id"], "Muse")
        raw = created["token"]
        self.assertTrue(raw.startswith(mcp.TOKEN_PREFIX))
        # Listing never exposes the secret token.
        listed = mcp.list_tokens(self.store, self.a["id"])
        self.assertEqual(len(listed), 1)
        self.assertNotIn("token", listed[0])
        self.assertEqual(listed[0]["label"], "Muse")
        self.assertEqual(mcp.list_tokens(self.store, self.b["id"]), [])
        # Authentication returns (uid, label) and records lastUsed.
        self.assertEqual(mcp.authenticate(self.store, "Bearer " + raw), (self.a["id"], "Muse", False))
        self.assertFalse(listed[0]["diaryRead"])
        self.assertGreater(mcp.list_tokens(self.store, self.a["id"])[0]["lastUsed"], 0)
        # Other account cannot revoke Alice's token.
        with self.assertRaises(ValueError):
            mcp.revoke_token(self.store, self.b["id"], created["id"])
        mcp.revoke_token(self.store, self.a["id"], created["id"])
        self.assertIsNone(mcp.authenticate(self.store, "Bearer " + raw))

    def test_diary_write_append_without_overwriting_human_and_secret_guard(self):
        # Human writes today's diary first.
        human = records.save(
            self.store,
            self.a["id"],
            {"kind": "diary", "date": "2026-12-24", "title": "我写的总结", "body": "今天自己写的内容", "origin": "手动"},
        )
        # Agent writes on the same day; must create a separate Muse entry.
        st, res = mcp.handle_rpc(
            self.store,
            self.a["id"],
            "Muse",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "diary.write",
                    "arguments": {"date": "2026-12-24", "title": "Muse 今日观察", "body": "完成了三项调研。"},
                },
            },
        )
        self.assertEqual(st, 200)
        first = json.loads(res["result"]["content"][0]["text"])
        self.assertEqual(first["action"], "created")
        self.assertEqual(first["author"], "Muse")
        self.assertNotEqual(first["id"], human["id"])

        # Second write by Muse on same day appends cleanly instead of overwriting human diary.
        _, res2 = mcp.handle_rpc(
            self.store,
            self.a["id"],
            "Muse",
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "diary.write",
                    "arguments": {"date": "2026-12-24", "title": "Muse 今日观察（晚间）", "body": "补充一条晚餐记录。"},
                },
            },
        )
        second = json.loads(res2["result"]["content"][0]["text"])
        self.assertEqual(second["action"], "appended")
        self.assertEqual(second["id"], first["id"])
        # Human entry stays untouched.
        self.assertEqual(records.get(self.store, self.a["id"], human["id"])["body"], "今天自己写的内容")
        # Secret injection must be rejected.
        _, bad = mcp.handle_rpc(
            self.store,
            self.a["id"],
            "Muse",
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "note.capture",
                    "arguments": {"title": "key", "body": "api_key=sk-1234567890abcdef123456"},
                },
            },
        )
        self.assertTrue(bad["result"]["isError"])

    def test_diary_scope_explicit_opt_in_and_account_isolation(self):
        records.save(self.store,self.a["id"],{"kind":"diary","date":"2026-12-24","title":"Alice","body":"human-only"})
        records.save(self.store,self.b["id"],{"kind":"diary","date":"2026-12-24","title":"Bob","body":"different-account"})
        token=mcp.create_token(self.store,self.a["id"],"Reader",True)
        self.assertTrue(token["diaryRead"])
        payload={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"diary.read","arguments":{}}}
        uid,label,allowed=mcp.authenticate(self.store,"Bearer "+token["token"])
        _,data=mcp.handle_rpc(self.store,uid,label,payload,diary_read=allowed)
        text=data["result"]["content"][0]["text"]
        self.assertIn("human-only",text);self.assertNotIn("different-account",text)
        with self.assertRaises(ValueError):mcp.restrict_diary_read(self.store,self.b["id"],token["id"])
        mcp.restrict_diary_read(self.store,self.a["id"],token["id"])
        self.assertFalse(mcp.authenticate(self.store,"Bearer "+token["token"])[2])
        self.assertFalse(mcp.list_tokens(self.store,self.a["id"])[0]["diaryRead"])

    def test_legacy_scope_migration_preserves_existing_integration(self):
        # Model the exact prior schema, reopen through real Store initialization.
        oldpath=Path(self.tmp.name)/"legacy.sqlite3"
        old=Store(oldpath); owner=old.create("legacy","longpassword")
        token=mcp.TOKEN_PREFIX+"test_old_token"
        with old.db() as c:
            c.execute("DROP TABLE mcp_tokens")
            c.execute("CREATE TABLE mcp_tokens(id TEXT PRIMARY KEY,uid TEXT NOT NULL,label TEXT NOT NULL,digest TEXT UNIQUE NOT NULL,prefix TEXT NOT NULL,created INTEGER NOT NULL,last_used INTEGER NOT NULL DEFAULT 0)")
            c.execute("INSERT INTO mcp_tokens VALUES(?,?,?,?,?,?,?)",("a"*24,owner["id"],"Old",mcp._digest(token),"safe",1,0))
        upgraded=Store(oldpath)
        self.assertEqual(mcp.authenticate(upgraded,"Bearer "+token),(owner["id"],"Old",True))
        self.assertFalse(mcp.create_token(upgraded,owner["id"],"New")["diaryRead"])
        mcp.restrict_diary_read(upgraded,owner["id"],"a"*24)
        self.assertFalse(mcp.authenticate(Store(oldpath),"Bearer "+token)[2])

    def test_http_mcp_endpoint_bearer_only(self):
        old = server.STORE, server.INVITE, server.SECURE_COOKIE, server.SINGLE_USER
        server.STORE = self.store
        server.INVITE = ""
        server.SECURE_COOKIE = False
        server.SINGLE_USER = False
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            def call(method, path, payload=None, headers=None):
                conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=10)
                try:
                    conn.request(method, path, body=json.dumps(payload) if payload is not None else None, headers=headers or {})
                    resp = conn.getresponse()
                    raw = resp.read()
                    return resp.status, json.loads(raw) if raw else None
                finally:
                    conn.close()

            # Unauthenticated call rejected with 401.
            self.assertEqual(call("POST", "/api/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})[0], 401)
            # Browser session cookie alone cannot call /api/mcp.
            session_tok = self.store.issue(self.a)
            self.assertEqual(
                call("POST", "/api/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, {"Cookie": f"may_session={session_tok}", "Content-Type": "application/json"})[0],
                401,
            )
            # Create token via authenticated HTTP API.
            st, tok_res = call(
                "POST",
                "/api/mcp/tokens",
                {"action": "create", "label": "Muse"},
                {"Cookie": f"may_session={session_tok}", "Content-Type": "application/json", "X-May-Request": "1"},
            )
            self.assertEqual(st, 200)
            bearer = {"Authorization": f"Bearer {tok_res['token']}", "Content-Type": "application/json"}
            # Initialize & tools/list & notification.
            st, init = call("POST", "/api/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize"}, bearer)
            self.assertEqual(st, 200)
            self.assertEqual(init["result"]["serverInfo"]["name"], "mymoo-memo")
            st, notif = call("POST", "/api/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"}, bearer)
            self.assertEqual(st, 202)
            self.assertIsNone(notif)
            st, listed = call("POST", "/api/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, bearer)
            names = [t["name"] for t in listed["result"]["tools"]]
            self.assertEqual(names, ["diary.write", "note.capture"])
            payload={"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"diary.read","arguments":{}}}
            self.assertTrue(call("POST","/api/mcp",payload,bearer)[1]["result"]["isError"])
            # Opt in via the actual owner-authenticated HTTP endpoint.
            owner={"Cookie": f"may_session={session_tok}", "Content-Type":"application/json", "X-May-Request":"1"}
            status, allowed=call("POST","/api/mcp/tokens",{"action":"create","label":"Reader","diaryRead":True}, owner)
            self.assertEqual(status,200)
            reader={"Authorization":f"Bearer {allowed['token']}","Content-Type":"application/json"}
            self.assertFalse(call("POST","/api/mcp",payload,reader)[1]["result"]["isError"])
            self.assertEqual(call("POST","/api/mcp/tokens",{"action":"restrict_diary_read","id":allowed["id"]},owner)[0],200)
            self.assertTrue(call("POST","/api/mcp",payload,reader)[1]["result"]["isError"])
            write={"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"note.capture","arguments":{"body":"test ordinary note"}}}
            self.assertFalse(call("POST","/api/mcp",write,reader)[1]["result"]["isError"])
            self.assertEqual(call("POST","/api/mcp/tokens",{"action":"create","label":"Bad","diaryRead":"true"},owner)[0],400)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join()
            server.STORE, server.INVITE, server.SECURE_COOKIE, server.SINGLE_USER = old


if __name__ == "__main__":
    unittest.main()
