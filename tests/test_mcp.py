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
        self.assertEqual(mcp.authenticate(self.store, "Bearer " + raw), (self.a["id"], "Muse"))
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
            self.assertEqual(names, ["diary.write", "diary.read", "note.capture"])
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join()
            server.STORE, server.INVITE, server.SECURE_COOKIE, server.SINGLE_USER = old


if __name__ == "__main__":
    unittest.main()
