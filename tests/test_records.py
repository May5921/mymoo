import tempfile, unittest
from pathlib import Path
from backend.storage import Store, Conflict
from backend import records

class RecordsTest(unittest.TestCase):
    def test_crud_scope_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db")
            u=store.create("alice","longpassword")["id"]
            v=store.create("bob","otherpassword")["id"]
            n=records.save(store,u,{"kind":"note","body":"first line\nsecond"})
            self.assertEqual(n["title"],"first line")
            t=records.save(store,u,{"kind":"task","title":"task"})
            e=records.save(store,u,{"kind":"event","title":"meeting","date":"2026-12-15","time":"10:00","end_time":"11:00"})
            self.assertEqual(len(records.listing(store,u)),3)
            self.assertEqual(records.listing(store,v),[])
            updated=records.save(store,u,dict(t,done=True))
            self.assertTrue(updated["done"])
            with self.assertRaises(Conflict):records.save(store,u,t)
            with self.assertRaises(Conflict):records.delete(store,v,n)
            records.delete(store,u,n)
            self.assertEqual(len(records.listing(store,u)),2)
    def test_validation(self):
        for p in ({"kind":"note","body":" "},{"kind":"event","title":"x"},{"kind":"event","title":"x","date":"2026-02-30"},{"kind":"task","title":"x","time":"10:00"},{"kind":"task","title":"x","date":"2026-12-15","time":"11:00","end_time":"10:00"}):
            with self.assertRaises(ValueError):records.validate(p)
