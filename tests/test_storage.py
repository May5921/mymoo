import tempfile, unittest
from pathlib import Path
from backend.storage import Store, Conflict

class StorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"test.db")
        self.a=self.store.create("alice","longpassword")
        self.b=self.store.create("bob","otherpassword")
    def test_auth(self):
        self.assertIsNone(self.store.login("alice","wrongpass"))
        self.assertEqual(self.store.login("ALICE","longpassword"),self.a)
        token=self.store.issue(self.a)
        self.assertEqual(self.store.session(token),self.a)
        self.store.revoke(token)
        self.assertIsNone(self.store.session(token))
    def test_isolation_and_conflict(self):
        t=[{"id":"one","title":"hello","messages":[{"id":"m","role":"user","content":"secret"}],"updated":1}]
        self.assertEqual(self.store.save(self.a["id"],0,t),1)
        self.assertEqual(self.store.get(self.a["id"]),{"revision":1,"threads":t})
        self.assertEqual(self.store.get(self.b["id"]),{"revision":0,"threads":[]})
        with self.assertRaises(Conflict):self.store.save(self.a["id"],0,[])
        self.assertEqual(self.store.get(self.a["id"])["threads"],t)
    def test_invalid_snapshot(self):
        with self.assertRaises(ValueError):self.store.save(self.a["id"],0,[{"id":"bad"}])
        self.assertEqual(self.store.get(self.a["id"])["revision"],0)
    def test_quota(self):
        self.assertTrue(self.store.charge(self.a["id"],1))
        self.assertFalse(self.store.charge(self.a["id"],1))
        self.assertTrue(self.store.charge(self.b["id"],1))
    def test_incremental_sync_and_conflict_isolation(self):
        t1 = {"id": "t1", "title": "First", "messages": [{"id": "m1", "role": "user", "content": "hi"}], "updated": 1}
        t2 = {"id": "t2", "title": "Second", "messages": [{"id": "m2", "role": "user", "content": "hello"}], "updated": 2}
        r1 = self.store.sync_threads(self.a["id"], [t1, t2], [], {})
        self.assertEqual(r1["threadRevs"], {"t1": 1, "t2": 1})
        # Updating t1 on device A does not conflict with updating t2 on device B.
        t1_new = {**t1, "title": "First edited", "updated": 3}
        t2_new = {**t2, "title": "Second edited", "updated": 4}
        r2 = self.store.sync_threads(self.a["id"], [t1_new], [], {"t1": 1})
        self.assertEqual(r2["threadRevs"], {"t1": 2})
        r3 = self.store.sync_threads(self.a["id"], [t2_new], [], {"t2": 1})
        self.assertEqual(r3["threadRevs"], {"t2": 2})
        # Stale edit to t1 must fail atomically without modifying t2.
        with self.assertRaises(Conflict):
            self.store.sync_threads(self.a["id"], [{**t1, "title": "Stale"}], [], {"t1": 1})
        self.assertEqual(self.store.get_thread(self.a["id"], "t1")["title"], "First edited")
        self.assertEqual(self.store.get_thread(self.a["id"], "t2")["title"], "Second edited")
        # Deleting t1 keeps t2 intact.
        self.store.sync_threads(self.a["id"], [], ["t1"], {"t1": 2})
        self.assertIsNone(self.store.get_thread(self.a["id"], "t1"))
        self.assertIsNotNone(self.store.get_thread(self.a["id"], "t2"))
    def test_legacy_history_migration_and_asset_cleanup(self):
        import json
        img_keep = "a" * 64
        img_draft = "b" * 64
        img_orphan = "c" * 64
        doc_keep = "d" * 64
        doc_orphan = "e" * 64
        legacy_threads = [{
            "id": "old1",
            "title": "Legacy",
            "updated": 1,
            "messages": [{"id": "m1", "role": "user", "content": "x", "images": [img_keep], "files": [{"id": doc_keep, "name": "a.txt"}]}],
        }]
        with self.store.db() as c:
            c.execute("DELETE FROM thread_meta WHERE uid=?", (self.a["id"],))
            c.execute("UPDATE history SET rev=7, body=? WHERE uid=?", (json.dumps(legacy_threads), self.a["id"]))
            for mid in (img_keep, img_draft, img_orphan):
                c.execute("INSERT INTO images VALUES(?,?,?,?)", (self.a["id"], mid, "image/jpeg", b"x"))
            for mid in (doc_keep, doc_orphan):
                c.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (self.a["id"], mid, "f.txt", 1, "body", 0))
        loaded = self.store.get_with_thread_revs(self.a["id"])
        self.assertEqual(loaded["revision"], 7)
        self.assertEqual(loaded["threadRevs"], {"old1": 7})
        self.assertEqual(loaded["threads"][0]["id"], "old1")
        cleaned = self.store.prune_unreferenced_assets(self.a["id"], keep_images=[img_draft], keep_files=[])
        self.assertEqual(cleaned, {"deletedImages": 1, "deletedFiles": 1})

