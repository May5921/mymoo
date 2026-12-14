import tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store,Conflict
from backend import confirmations
from backend.agent_runtime import AgentRuntime

class ApprovalResumeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(Path(tmp.name)/"test.sqlite")
        self.uid=self.store.create("alice","password-123")["id"]
        self.other=self.store.create("other","password-456")["id"]

    def test_receipt_is_account_and_message_bound(self):
        call={"type":"system.tool","name":"watch.remind","args":{"title":"test","due":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}}
        with patch("backend.confirmations.watch.enabled",return_value=True):
            p=confirmations.propose(self.store,self.uid,"system",call,thread_id="thread",message_id="message")
        with self.assertRaises(ValueError):
            confirmations.resume_receipt(self.store,self.uid,p["token"],"thread","message")
        with patch("backend.confirmations.execute_confirmed",return_value={"target":"watch","id":"test","label":"saved"}) as execute:
            result=confirmations.resolve(self.store,self.uid,p["token"],"confirm",{},lambda:True)
            self.assertTrue(result["resume"])
            self.assertEqual(confirmations.resume_receipt(self.store,self.uid,p["token"],"thread","message")["receipt"]["label"],"saved")
            with self.assertRaises(Conflict):
                confirmations.resolve(self.store,self.uid,p["token"],"confirm",{},lambda:True)
            execute.assert_called_once()
        for uid,tid,mid in [(self.other,"thread","message"),(self.uid,"other","message"),(self.uid,"thread","other")]:
            with self.assertRaises(ValueError):
                confirmations.resume_receipt(self.store,uid,p["token"],tid,mid)

    def test_read_only_resume_cannot_propose_writes(self):
        runtime=AgentRuntime(self.store,self.uid,None,{},lambda:True,{},allow_mutations=False)
        with self.assertRaises(ValueError):
            runtime.invoke({"type":"system.tool","name":"watch.remind","args":{"title":"test","due":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}})

if __name__=="__main__":unittest.main()
