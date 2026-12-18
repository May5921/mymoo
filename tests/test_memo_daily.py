import tempfile,unittest
from datetime import date,timedelta
from pathlib import Path
from backend.storage import Store,Conflict
from backend import records

class MemoDailyTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"db");self.uid=self.store.bootstrap_personal()["id"]
    def test_recurring_task_completion_rolls_forward_without_duplication(self):
        today=date.today().isoformat()
        a=records.save(self.store,self.uid,{"kind":"task","title":"阅读","date":today,"repeat":"daily"})
        b=records.complete(self.store,self.uid,{"id":a["id"],"revision":a["revision"],"date":today})
        self.assertEqual(b["id"],a["id"])
        self.assertFalse(b["done"])
        self.assertEqual(b["date"],(date.today()+timedelta(days=1)).isoformat())
        self.assertEqual(len(records.completions(self.store,self.uid)["items"]),1)
        with self.assertRaises(Conflict):records.complete(self.store,self.uid,{"id":a["id"],"revision":a["revision"],"date":today})
        with self.assertRaises(ValueError):records.complete(self.store,self.uid,{"id":b["id"],"revision":b["revision"],"date":today})
    def test_month_end_and_weekday(self):
        self.assertEqual(records.next_due(date(2026,1,31),date(2026,1,31),"monthly",31),date(2026,2,28))
        self.assertEqual(records.next_due(date(2026,2,28),date(2026,2,28),"monthly",31),date(2026,3,31))
        self.assertEqual(records.next_due(date(2026,12,1),date(2026,12,12),"weekly",1),date(2026,12,15))
    def test_version_restore_preserves_current_metadata_and_revision(self):
        a=records.save(self.store,self.uid,{"kind":"note","title":"日记","body":"初版","tags":["日记"]})
        b=records.save(self.store,self.uid,{**a,"body":"新版"})
        old=records.versions(self.store,self.uid,a["id"])["items"][0]
        self.assertEqual(old["body"],"初版")
        c=records.save(self.store,self.uid,{**b,"title":old["title"],"body":old["body"]})
        self.assertEqual(c["body"],"初版");self.assertEqual(c["tags"],["日记"]);self.assertGreater(c["revision"],b["revision"])
        with self.assertRaises(ValueError):records.versions(self.store,"other",a["id"])
        records.delete(self.store,self.uid,c)
        with self.assertRaises(ValueError):records.versions(self.store,self.uid,a["id"])
    def test_repeat_validation(self):
        for p in ({"kind":"note","body":"x","repeat":"daily"},{"kind":"task","title":"x","repeat":"daily"},{"kind":"task","title":"x","date":date.today().isoformat(),"repeat":"monthly","done":True}):
            with self.assertRaises(ValueError):records.save(self.store,self.uid,p)
