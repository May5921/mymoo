import http.client,json,tempfile,threading,time,unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from backend import confirmations, mio, records, server, taskflows, watch
from backend.storage import Store,Conflict


def reminder(title):
    return {"type":"system.tool","name":"watch.remind","args":{"title":title,"due":"2030-01-01T08:00:00+00:00"}}


class TaskFlowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"test.sqlite";self.store=Store(self.path)
        self.uid=self.store.create("alice","longpassword")["id"]
        self.other=self.store.create("bob","otherpassword")["id"]

    def run_first(self,call=None):
        run=taskflows.TaskRun(self.store,self.uid,"thread","first","请设置两个提醒")
        p=confirmations.propose(self.store,self.uid,"system",call or reminder("第一件"),thread_id="thread",message_id="first",task=run)
        run.finish("awaiting_approval")
        return run,p

    def test_multi_approval_chain_after_reopen_and_exact_once(self):
        run,p=self.run_first()
        self.store=Store(self.path)
        self.assertEqual(taskflows.listing(self.store,self.uid)[0]["status"],"waiting_approval")
        self.assertEqual(taskflows.listing(self.store,self.other),[])
        with self.assertRaises(Conflict):taskflows.TaskRun.resume(self.store,self.uid,run.id,"thread","second")
        with self.assertRaises(ValueError):taskflows.TaskRun.resume(self.store,self.other,run.id,"thread","second")
        result=confirmations.resolve(self.store,self.uid,p["token"],"confirm",{},lambda:True)
        self.assertEqual(result["taskId"],run.id)
        with self.assertRaises(Conflict):confirmations.resolve(self.store,self.uid,p["token"],"confirm",{},lambda:True)
        self.assertEqual(taskflows.listing(self.store,self.uid)[0]["status"],"ready")
        resumed=taskflows.TaskRun.resume(self.store,self.uid,run.id,"thread","second")
        self.assertEqual(resumed.question,"请设置两个提醒")
        self.assertEqual(resumed.receipts[0]["receipt"]["id"],result["id"])
        with self.assertRaises(ValueError):confirmations.propose(self.store,self.uid,"system",reminder("第一件"),task=resumed)
        next_p=confirmations.propose(self.store,self.uid,"system",reminder("第二件"),thread_id="thread",message_id="second",task=resumed)
        resumed.finish("awaiting_approval")
        confirmations.resolve(self.store,self.uid,next_p["token"],"confirm",{},lambda:True)
        final=taskflows.TaskRun.resume(Store(self.path),self.uid,run.id,"thread","third")
        self.assertEqual(len(final.receipts),2)
        final.observe({"type":"delta","text":"两件已确认"});final.observe({"type":"done","reason":"completed"})
        item=taskflows.listing(self.store,self.uid)[0]
        self.assertEqual((item["status"],item["result"],item["runs"]),("completed","两件已确认",3))
        self.assertEqual(len(watch.listing(self.store,self.uid)["tasks"]),2)
        self.assertFalse(item["canResume"])

    def test_preference_revision_does_not_turn_same_intent_into_new_action(self):
        run=taskflows.TaskRun(self.store,self.uid,"thread","m1","更新兴趣")
        def call(brief,rev):
            return {"type":"system.tool","name":"mio.preferences.set","args":{"brief":brief,"revision":rev}}
        p=confirmations.propose(self.store,self.uid,"system",call("开源",0),observed={"mio_revision":0},task=run)
        run.finish("awaiting_approval")
        confirmations.resolve(self.store,self.uid,p["token"],"confirm",{},lambda:True)
        resumed=taskflows.TaskRun.resume(self.store,self.uid,run.id,"thread","m2")
        state=mio.preferences(self.store,self.uid)
        with self.assertRaisesRegex(ValueError,"无需重复"):
            confirmations.propose(self.store,self.uid,"system",call(" 开源 ",state["revision"]),observed={"mio_revision":state["revision"]},task=resumed)
        # Even a newer externally edited value does not permit replay on this task.
        state=mio.set_preferences(self.store,self.uid,{"brief":"设计"})
        with self.assertRaisesRegex(ValueError,"不会重复"):
            confirmations.propose(self.store,self.uid,"system",call("开源",state["revision"]),observed={"mio_revision":state["revision"]},task=resumed)
        self.assertEqual(confirmations.pending(self.store,self.uid),[])
        self.assertEqual(mio.preferences(self.store,self.uid)["brief"],"设计")
        p2=confirmations.propose(self.store,self.uid,"system",call("设计与开源",state["revision"]),observed={"mio_revision":state["revision"]},task=resumed)
        self.assertNotEqual(p["token"],p2["token"])
        resumed.finish("awaiting_approval")

    def test_concurrent_resume_has_one_lease(self):
        run,p=self.run_first()
        confirmations.resolve(self.store,self.uid,p["token"],"cancel",{},lambda:True)
        def claim(mid):
            try:return taskflows.TaskRun.resume(Store(self.path),self.uid,run.id,"thread",mid)
            except Conflict:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(claim,["retry1","retry2"]))
        self.assertEqual(sum(x is not None for x in results),1)
        hit=next(x for x in results if x);self.assertEqual(hit.receipts[0]["status"],"denied");hit.finish("interrupted")

    def test_expired_approval_and_unknown_execution_never_replayed(self):
        run,p=self.run_first()
        with self.store.db() as c:c.execute("UPDATE agent_approvals SET expires=0 WHERE token=?",(p["token"],))
        item=taskflows.listing(self.store,self.uid)[0]
        self.assertEqual(item["status"],"ready");self.assertEqual(item["steps"][0]["status"],"expired")
        resumed=taskflows.TaskRun.resume(self.store,self.uid,run.id,"thread","second")
        with self.assertRaises(ValueError):confirmations.propose(self.store,self.uid,"system",reminder("第一件"),task=resumed)
        new=confirmations.propose(self.store,self.uid,"system",reminder("第二件"),task=resumed)
        resumed.finish("awaiting_approval")
        with self.store.db() as c:
            c.execute("UPDATE agent_approvals SET state='executing',expires=0 WHERE token=?",(new["token"],));taskflows.approval_transition(c,self.uid,new["token"],"executing")
        self.assertEqual(taskflows.listing(self.store,self.uid)[0]["status"],"blocked")
        with self.assertRaises(Conflict):taskflows.TaskRun.resume(self.store,self.uid,run.id,"thread","third")
        self.assertEqual(watch.listing(self.store,self.uid)["tasks"],[])

    def test_cancel_and_delete_original_thread_revoke_pending_approval(self):
        run,p=self.run_first();taskflows.cancel(self.store,self.uid,run.id)
        self.assertEqual(taskflows.listing(self.store,self.uid)[0]["status"],"cancelled")
        with self.assertRaises(Conflict):confirmations.resolve(self.store,self.uid,p["token"],"confirm",{},lambda:True)
        thread={"id":"another","title":"task","updated":1,"messages":[{"id":"m","role":"user","content":"test"}]}
        self.store.save(self.uid,0,[thread]);other=taskflows.TaskRun(self.store,self.uid,"another","m2","test")
        p2=confirmations.propose(self.store,self.uid,"system",reminder("第三件"),task=other);other.finish("awaiting_approval")
        self.store.save(self.uid,1,[])
        self.assertNotIn(other.id,[x["id"] for x in taskflows.listing(self.store,self.uid)])
        with self.assertRaises(Conflict):confirmations.resolve(self.store,self.uid,p2["token"],"confirm",{},lambda:True)

    def test_stale_run_cannot_write_and_can_resume_reads(self):
        run=taskflows.TaskRun(self.store,self.uid,"thread","m1","查询")
        run.begin_step("memo.read")
        with self.store.db() as c:c.execute("UPDATE agent_tasks SET lease_until=0 WHERE id=?",(run.id,))
        item=taskflows.listing(self.store,self.uid)[0]
        self.assertEqual(item["status"],"interrupted");self.assertEqual(item["steps"][0]["status"],"interrupted")
        resumed=taskflows.TaskRun.resume(self.store,self.uid,run.id,"thread","m2")
        self.assertTrue(run.cancelled())
        with self.assertRaises(Conflict):run.begin_step("mio.read")
        resumed.finish("completed")

    def test_http_chain_uses_original_request_and_all_receipts(self):
        old=(server.STORE,server.SINGLE_USER,server.SECURE_COOKIE)
        server.STORE=self.store;server.SINGLE_USER=False;server.SECURE_COOKIE=False
        cookie="may_session="+self.store.issue({"id":self.uid})
        httpd=ThreadingHTTPServer(("127.0.0.1",0),server.Handler);thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
        self.addCleanup(lambda:(httpd.shutdown(),httpd.server_close(),thread.join()))
        self.addCleanup(lambda:setattr(server,"STORE",old[0]));self.addCleanup(lambda:setattr(server,"SINGLE_USER",old[1]));self.addCleanup(lambda:setattr(server,"SECURE_COOKIE",old[2]))
        def request(path,payload=None):
            c=http.client.HTTPConnection("127.0.0.1",httpd.server_port,timeout=15)
            try:
                c.request("POST" if payload is not None else "GET",path,body=json.dumps(payload) if payload is not None else None,headers={"Cookie":cookie,"X-May-Request":"1","Content-Type":"application/json"})
                r=c.getresponse();raw=r.read();return r.status,([json.loads(x) for x in raw.splitlines()] if path=="/api/chat" and r.status==200 else json.loads(raw))
            finally:c.close()
        seen=[]
        def fake_stream(row,messages):
            seen.append(messages)
            if len(seen)<=2:yield {"type":"delta","text":"<may-ui>"+json.dumps(reminder("第一件" if len(seen)==1 else "第二件"))+"</may-ui>"}
            else:yield {"type":"delta","text":"两个提醒已经完成"}
        model={"model":"test","url":"https://example.com","key":"test"}
        with patch.object(server,"DEFAULT_MODEL",model),patch.object(server,"stream",fake_stream):
            def chat(mid,resume=None):
                body={"thread_id":"http-thread","message_id":mid,"messages":[{"role":"user","content":"设置两个提醒" if resume is None else "客户端占位"}],"search":"off"}
                if resume:body["resume"]={"taskId":resume}
                status,events=request("/api/chat",body);self.assertEqual(status,200,events);return events
            first=chat("m1");p=next(e["item"] for e in first if e["type"]=="confirmation_required")
            self.assertEqual(first[-1]["reason"],"awaiting_approval")
            self.assertEqual(request("/api/confirmations/resolve",{"token":p["token"],"decision":"confirm"})[0],200)
            second=chat("m2",p["taskId"]);q=next(e["item"] for e in second if e["type"]=="confirmation_required")
            self.assertEqual(q["taskId"],p["taskId"])
            self.assertIn("设置两个提醒",seen[1][0]["content"]);self.assertIn("previousApprovals",seen[1][0]["content"])
            self.assertEqual(request("/api/confirmations/resolve",{"token":q["token"],"decision":"confirm"})[0],200)
            last=chat("m3",p["taskId"]);self.assertEqual(last[-1]["reason"],"completed")
            self.assertIn("第一件",seen[-1][0]["content"]);self.assertIn("第二件",seen[-1][0]["content"])
            items=request("/api/agent/tasks")[1]["items"];self.assertEqual(items[0]["status"],"completed");self.assertEqual(len(items[0]["steps"]),2)
            self.assertEqual(len(watch.listing(self.store,self.uid)["tasks"]),2)

if __name__=="__main__":unittest.main()
