import json,tempfile,unittest
from pathlib import Path
from backend.storage import Store,Conflict
from backend import records

class RecordOrganizationTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"db");self.uid=self.store.bootstrap_personal()["id"]
    def test_pin_tags_and_existing_edit_preservation(self):
        a=records.save(self.store,self.uid,{"kind":"note","title":"学习","body":"文本","tags":["英语","英语","复习"],"pinned":True})
        self.assertEqual(a["tags"],["英语","复习"]);self.assertTrue(a["pinned"])
        self.assertTrue(records.get(self.store,self.uid,a["id"])["pinned"])
        self.assertEqual(records.listing(self.store,self.uid)[0]["tags"],["英语","复习"])
        p={k:v for k,v in a.items() if k not in ("tags","pinned")}
        p["body"]="新文本"
        b=records.save(self.store,self.uid,p)
        self.assertEqual(b["tags"],a["tags"]);self.assertTrue(b["pinned"])
        with self.assertRaises(Conflict):records.save(self.store,self.uid,a)
        self.assertIsNone(records.get(self.store,"other",a["id"]))
        records.delete(self.store,self.uid,b)
        with self.store.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM record_metadata WHERE uid=?",(self.uid,)).fetchone()[0],0)
    def test_validate_limits_and_empty_tags(self):
        base={"kind":"note","title":"笔记","body":"正文"}
        with self.assertRaises(ValueError):records.save(self.store,self.uid,{**base,"tags":["a"]*9})
        with self.assertRaises(ValueError):records.save(self.store,self.uid,{**base,"pinned":"yes"})
        a=records.save(self.store,self.uid,{**base,"tags":["学习"]})
        b=records.save(self.store,self.uid,{**a,"tags":[]})
        self.assertEqual(b["tags"],[])
