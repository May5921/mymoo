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
    def test_diary(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db");u=store.create("alice","longpassword")["id"]
            e=records.save(store,u,{"kind":"diary","body":"今天的大事件","date":"2026-12-19","origin":"自动","operation":"diary-seed:2026-12-19"})
            self.assertEqual(e["kind"],"diary");self.assertEqual(e["date"],"2026-12-19")
            again=records.save(store,u,{"kind":"diary","body":"今天的大事件","date":"2026-12-19","origin":"自动","operation":"diary-seed:2026-12-19"})
            self.assertEqual(again["id"],e["id"]);self.assertEqual(len(records.listing(store,u)),1)
    def test_validation(self):
        for p in ({"kind":"note","body":" "},{"kind":"event","title":"x"},{"kind":"event","title":"x","date":"2026-02-30"},{"kind":"task","title":"x","time":"10:00"},{"kind":"task","title":"x","date":"2026-12-15","time":"11:00","end_time":"10:00"},{"kind":"diary","body":"x"},{"kind":"diary","body":"x","date":"2026-12-19","time":"10:00"},{"kind":"diary","body":" " ,"date":"2026-12-19"}):
            with self.assertRaises(ValueError):records.validate(p)

    def test_operation_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"];v=s.create("other","longpassword")["id"]
            p={"kind":"note","body":"saved","operation":"mio:test"}
            a=records.save(s,u,p);b=records.save(s,u,p)
            self.assertEqual(a["id"],b["id"]);self.assertEqual(len(records.listing(s,u)),1)
            self.assertTrue(records.receipt(s,u,"mio:test")["saved"])
            self.assertFalse(records.receipt(s,v,"mio:test")["saved"])
