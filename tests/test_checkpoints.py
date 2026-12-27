import tempfile,unittest
from pathlib import Path
from backend.storage import Store
from backend import checkpoints

class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(Path(tmp.name)/"test.sqlite")
        self.uid=self.store.create("alice","password-123")["id"]
        self.other=self.store.create("other","password-456")["id"]
        self.thread={"id":"thread","title":"Test","updated":1,"messages":[{"id":"msg","role":"assistant","content":"hello"}]}
        self.store.save(self.uid,0,[self.thread])

    def test_recovers_only_matching_existing_message(self):
        cp=checkpoints.ReplyCheckpoint(self.store,self.uid,"thread","msg")
        cp.observe({"type":"delta","text":"hello world"})
        cp.flush()
        result=checkpoints.recover(self.store,self.uid,self.store.get(self.uid))
        self.assertEqual(result["threads"][0]["messages"][0]["content"],"hello world")
        self.assertTrue(result["threads"][0]["messages"][0]["stopped"])
        self.assertEqual(checkpoints.recover(self.store,self.other,self.store.get(self.other))["threads"],[])
        self.store.save(self.uid,1,[])
        self.assertEqual(checkpoints.recover(self.store,self.uid,self.store.get(self.uid))["threads"],[])
        with self.store.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM chat_checkpoints WHERE uid=?",(self.uid,)).fetchone()[0],0)

    def test_incomplete_budget_end_keeps_partial_checkpoint(self):
        cp=checkpoints.ReplyCheckpoint(self.store,self.uid,"thread","msg")
        cp.observe({"type":"delta","text":"hello partial"})
        cp.observe({"type":"done","reason":"tool_limit"})
        result=checkpoints.recover(self.store,self.uid,self.store.get(self.uid))
        self.assertTrue(result["threads"][0]["messages"][0]["stopped"])

    def test_completed_checkpoint_and_divergent_text(self):
        cp=checkpoints.ReplyCheckpoint(self.store,self.uid,"thread","msg")
        cp.observe({"type":"delta","text":"hello world"})
        cp.observe({"type":"done"})
        result=checkpoints.recover(self.store,self.uid,self.store.get(self.uid))
        self.assertFalse(result["threads"][0]["messages"][0]["stopped"])
        self.thread["messages"][0]["content"]="different reply"
        self.store.save(self.uid,1,[self.thread])
        result=checkpoints.recover(self.store,self.uid,self.store.get(self.uid))
        self.assertEqual(result["threads"][0]["messages"][0]["content"],"different reply")

if __name__=="__main__":unittest.main()
