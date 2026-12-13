import tempfile, unittest
from pathlib import Path
from backend.storage import Store, Conflict
from backend import artifacts as a

class ArtifactTest(unittest.TestCase):
    def test_crud_and_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db")
            u=store.create("alice","longpassword")["id"]
            v=store.create("bob","otherpassword")["id"]
            item=a.save(store,u,{"title":"Notes","body":"hello","language":"markdown"})
            self.assertEqual(a.get(store,u,item["id"]),item)
            self.assertIsNone(a.get(store,v,item["id"]))
            self.assertEqual(a.listing(store,v),[])
            self.assertNotIn("body",a.listing(store,u)[0])
            with self.assertRaises(ValueError):a.save(store,v,item)
            updated=a.save(store,u,dict(item,body="new"))
            self.assertEqual(updated["revision"],1)
            with self.assertRaises(Conflict):a.save(store,u,item)
            with self.assertRaises(Conflict):a.delete(store,u,item)
            a.delete(store,u,updated)
            self.assertIsNone(a.get(store,u,item["id"]))
    def test_validation(self):
        with self.assertRaises(ValueError):a.validate({"title":"x","body":"x","language":"execute"})
        with self.assertRaises(ValueError):a.validate({"title":"x","body":"x"*100001,"language":"text"})
