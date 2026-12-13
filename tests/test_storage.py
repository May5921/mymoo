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
