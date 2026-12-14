import json,tempfile,unittest
from pathlib import Path
from backend import memory
from backend.storage import Store,Conflict

class MemoryCompactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"test.sqlite")
        self.uid=self.store.create("alice","password-123")["id"]
        self.other=self.store.create("other","password-456")["id"]
        memory.change(self.store,self.uid,{"action":"toggle","enabled":True})
        for body in ["喜欢蓝色","喜欢蓝色主题","不喜欢绿色"]:
            memory.change(self.store,self.uid,{"action":"save","body":body})

    def proposal(self):
        def stream(row,messages):
            yield {"type":"delta","text":json.dumps(["喜欢蓝色主题，不喜欢绿色"],ensure_ascii=False)}
        return memory.propose_compaction(self.store,self.uid,{},lambda:True,stream_fn=stream)

    def test_preview_does_not_change_storage(self):
        before=memory.view(self.store,self.uid)
        def fake(row,messages):
            yield {"type":"delta","text":'["喜欢蓝色主题，不喜欢绿色"]'}
        proposal=memory.propose_compaction(self.store,self.uid,{"model":"test"},lambda:True,stream_fn=fake)
        self.assertEqual(memory.view(self.store,self.uid),before)
        after=memory.change(self.store,self.uid,{"action":"compact",**proposal})
        self.assertEqual([x["body"] for x in after["items"]],["喜欢蓝色主题，不喜欢绿色"])
        self.assertEqual(memory.view(self.store,self.other)["items"],[])

    def test_stale_preview_never_replaces_recent_changes(self):
        before=memory.view(self.store,self.uid)
        revision=memory.fingerprint(before["items"])
        memory.change(self.store,self.uid,{"action":"save","body":"新信息"})
        with self.assertRaises(Conflict):
            memory.change(self.store,self.uid,{"action":"compact","revision":revision,"items":["合并"]})
        self.assertEqual(len(memory.view(self.store,self.uid)["items"]),4)

    def test_invalid_output_and_opt_out(self):
        def fake(row,messages):
            yield {"type":"delta","text":"not json"}
        with self.assertRaises(ValueError):
            memory.propose_compaction(self.store,self.uid,{"model":"test"},lambda:True,stream_fn=fake)
        memory.change(self.store,self.uid,{"action":"toggle","enabled":False})
        with self.assertRaises(ValueError):
            memory.propose_compaction(self.store,self.uid,{"model":"test"},lambda:True,stream_fn=fake)
        self.assertEqual(len(memory.view(self.store,self.uid)["items"]),3)

if __name__=="__main__":unittest.main()
