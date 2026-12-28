"""Regression for the actual home brief, canonical completion and exact article identity."""
import json,tempfile,unittest
from datetime import date,timedelta
from pathlib import Path
from backend import confirmations,mio,mio_delivery,records,user_context
from backend.storage import Store,Conflict

class NowClosureTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=Store(Path(tmp.name)/"test.sqlite")
        self.uid=self.store.create("owner","long-password")["id"];self.other=self.store.create("other","different-password")["id"]
        self.today=date.today().isoformat()
    def completion(self,item,done=True):
        return records.complete(self.store,self.uid,{"id":item["id"],"revision":item["revision"],"date":self.today,"done":done})
    def test_display_and_completion_never_overwrite_long_record_fields(self):
        for length in (81,136,160):
            # Prior homepage truncated to 80 and blindly saved the summary.
            title="题"*length
            item=records.save(self.store,self.uid,{"kind":"task","title":title,"body":"完整正文\n第二段","date":self.today,"time":"09:02","end_time":"10:03","origin":"对话","pinned":True,"tags":["项目"]})
            brief=next(x for x in user_context.brief(self.store,self.uid)["plans"] if x["id"]==item["id"])
            self.assertEqual(brief["title"],title);self.assertNotIn("body",brief)
            saved=self.completion(brief)
            self.assertTrue(saved["done"]);self.assertEqual(saved["revision"],item["revision"]+1)
            for k in ("id","title","body","date","time","end_time","origin","pinned","tags"):self.assertEqual(saved[k],item[k],k)
            self.assertNotIn(item["id"],[x["id"] for x in user_context.brief(self.store,self.uid)["plans"]])
            with self.assertRaises(Conflict):self.completion(brief)
            with self.assertRaises(Conflict):records.complete(self.store,self.other,{"id":item["id"],"revision":saved["revision"],"date":self.today})
            restored=self.completion(saved,False);self.assertFalse(restored["done"])
            self.assertEqual(restored["title"],title);self.assertEqual(restored["body"],item["body"])
            self.assertEqual(self.completion(restored,False)["revision"],restored["revision"])
            records.delete(self.store,self.uid,restored)
    def test_event_and_future_repeat_are_rejected_before_and_after_approval(self):
        event=records.save(self.store,self.uid,{"kind":"event","title":"日程","date":self.today})
        future=(date.today()+timedelta(days=2)).isoformat()
        pending=records.save(self.store,self.uid,{"kind":"task","title":"未来重复","date":future,"repeat":"daily"})
        due=records.save(self.store,self.uid,{"kind":"task","title":"长"*160,"body":"原正文","date":self.today,"time":"08:00","repeat":"daily"})
        for invalid in (event,pending):
            with self.assertRaises(ValueError):self.completion(invalid)
            with self.assertRaises(ValueError):confirmations.propose(self.store,self.uid,"system",{"type":"system.tool","name":"memo.complete","args":{"id":invalid["id"],"revision":invalid["revision"],"done":True}})
            self.assertEqual(records.get(self.store,self.uid,invalid["id"]),invalid)
        proposal=confirmations.propose(self.store,self.uid,"system",{"type":"system.tool","name":"memo.complete","args":{"id":due["id"],"revision":due["revision"],"done":True}})
        receipt=confirmations.resolve(self.store,self.uid,proposal["token"],"confirm",None,lambda:True)
        self.assertIn("本次已完成",receipt["label"]);after=records.get(self.store,self.uid,due["id"])
        self.assertFalse(after["done"]);self.assertEqual(after["date"],(date.today()+timedelta(days=1)).isoformat())
        self.assertEqual(after["title"],due["title"]);self.assertEqual(after["body"],due["body"]);self.assertEqual(after["time"],due["time"])
        self.assertEqual(records.completions(self.store,self.uid)["items"][0]["title"],due["title"])
    def test_exact_signals_from_account_and_public_cache_without_network(self):
        items=[{"id":"legacy-"+str(i),"title":"资讯"+str(i),"summary":"摘要"+str(i),"source":"Local","sourceUrl":f"https://example.org/{i}","readerMode":"authorized_feed","readerBody":"实际正文"+str(i)} for i in (1,2)]
        with self.store.db() as c:
            mio_delivery.tables(c)
            c.execute("INSERT INTO mio_delivery VALUES(?,?,?,?,?,?)",(self.uid,0,1,json.dumps({"items":items}),1,1))
        signals=user_context.brief(self.store,self.uid)["signals"]
        self.assertEqual([x["key"] for x in signals],[mio.item_key(x) for x in items])
        for signal,item in zip(signals,items):
            opened=user_context.open_signal(self.store,self.uid,signal["key"])
            self.assertEqual(opened["title"],item["title"])
            self.assertEqual(opened["readerBody"],item["readerBody"])
            self.assertEqual(mio.get_article(self.store,self.uid,signal["key"])["sourceUrl"],item["sourceUrl"])
            self.assertIsNone(user_context.open_signal(self.store,self.other,signal["key"]))
        self.assertIsNone(user_context.open_signal(self.store,self.uid,"a"*64))
        with self.assertRaises(ValueError):user_context.open_signal(self.store,self.uid,"legacy-1")
        pub={"id":"public","title":"公共榜单","sourceUrl":"https://example.org/public"}
        with self.store.db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS mio_public_boards(id TEXT PRIMARY KEY,body TEXT NOT NULL,updated INTEGER NOT NULL)")
            c.execute("INSERT INTO mio_public_boards VALUES(?,?,?)",("test",json.dumps({"title":"测试榜单","items":[pub]}),2))
        self.assertEqual(user_context.open_signal(self.store,self.other,mio.item_key(pub))["title"],pub["title"])
