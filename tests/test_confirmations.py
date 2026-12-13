import tempfile, unittest
from pathlib import Path
from backend import confirmations, records, system_tools, mio
from backend.storage import Store, Conflict

class ConfirmationTest(unittest.TestCase):
    def test_create_update_delete_require_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");uid=store.bootstrap_personal()["id"];other=store.create("other","longpassword")["id"]
            def resolve(p,decision="confirm",who=uid):
                return confirmations.resolve(store,who,p["token"],decision,None,lambda:False)
            item={"action":"create","record":{"kind":"note","title":"测试","body":"内容"}}
            p=confirmations.propose(store,uid,"record",item)
            self.assertEqual(records.listing(store,uid),[])
            with self.assertRaises(Conflict):resolve(p,who=other)
            resolve(p,"cancel")
            self.assertEqual(records.listing(store,uid),[])
            with self.assertRaises(Conflict):resolve(p)
            p=confirmations.propose(store,uid,"record",item)
            saved=resolve(p);old=records.get(store,uid,saved["id"])
            self.assertEqual(old["body"],"内容")
            with self.assertRaises(Conflict):resolve(p)
            patch={"action":"update","record":{"kind":"note","id":old["id"],"revision":old["revision"],"body":"修改"}}
            p=confirmations.propose(store,uid,"record",patch,{old["id"]:old})
            self.assertEqual(records.get(store,uid,old["id"])["body"],"内容")
            resolve(p)
            new=records.get(store,uid,old["id"])
            self.assertEqual(new["body"],"修改")
            p=confirmations.propose(store,uid,"delete",{"id":new["id"],"revision":new["revision"]},{new["id"]:new})
            self.assertIsNotNone(records.get(store,uid,new["id"]))
            resolve(p)
            self.assertIsNone(records.get(store,uid,new["id"]))

    def test_mio_read_is_direct_and_write_is_gated(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");uid=store.bootstrap_personal()["id"];observed={}
            old,_=system_tools.execute(store,uid,{"type":"system.tool","name":"mio.preferences","args":{}},None,None,lambda:False,{},observed=observed)
            call={"type":"system.tool","name":"mio.preferences.set","args":{"brief":"开源","revision":old["revision"]}}
            with self.assertRaises(ValueError):system_tools.execute(store,uid,call,None,None,lambda:False,{})
            p=confirmations.propose(store,uid,"system",call,observed=observed)
            self.assertEqual(mio.preferences(store,uid)["brief"],old["brief"])
            confirmations.resolve(store,uid,p["token"],"confirm",None,lambda:False)
            self.assertEqual(mio.preferences(store,uid)["brief"],"开源")
