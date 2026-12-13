import unittest,tempfile
from pathlib import Path
from backend.storage import Store
from backend import records,memo_assistant as memo,ui

class MemoAssistantTest(unittest.TestCase):
    def test_intents(self):
        self.assertEqual(memo.intent("帮我记下这个想法"),"write")
        self.assertEqual(memo.intent("今天还有什么事"),"read")
        self.assertEqual(memo.intent("查一下我的笔记"),"read")
        self.assertEqual(memo.intent("把会议改到周五"),"write")
        self.assertIsNone(memo.intent("怎么实现笔记功能"))
        self.assertIsNone(memo.intent("Python怎么排序"))
    def test_read_and_proposals_are_scoped_and_do_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"];v=s.create("other","longpassword")["id"]
            old=records.save(s,u,{"kind":"event","title":"会议","date":"2026-12-15"})
            records.save(s,v,{"kind":"note","body":"private other"})
            data,original=memo.snapshot(s,u,"我的日程","Asia/Tokyo")
            self.assertEqual(data["total"],1);self.assertEqual(data["items"][0]["id"],old["id"])
            self.assertEqual(data["timezone"],"Asia/Tokyo")
            patch={"type":"record","title":"改时间","action":"update","record":{"kind":"event","id":old["id"],"revision":0,"date":"2026-12-18"}}
            item=ui.validate(patch);self.assertTrue(memo.authorize(item,original))
            self.assertFalse(memo.authorize(item,{}))
            self.assertEqual(records.listing(s,u)[0]["date"],"2026-12-15")
            item["record"]["revision"]=1;self.assertFalse(memo.authorize(item,original))
            with self.assertRaises(ValueError):ui.validate({"type":"record","title":"日程","action":"create","record":{"kind":"event","title":"无日期"}})
            note=ui.validate({"type":"record","title":"笔记","action":"create","record":{"kind":"note","body":"内容"}})
            self.assertTrue(memo.authorize(note,original))
            self.assertEqual(len(records.listing(s,u)),1)

    def test_model_capture_is_a_validated_action_not_a_classifier(self):
        from backend.storage import Conflict
        import json
        text="Useful material, without a heading.\n[slot]  keep spaces and line breaks."
        tool={"type":"memo.capture","title":"Reusable material","source":"current_message"}
        p=ui.Parser()
        out=p.feed("<may-ui>"+json.dumps(tool)+"</may-ui>")+p.finish()
        self.assertEqual(out,[{"type":"memo_capture","item":tool}])
        with self.assertRaises(ValueError):ui.validate_many([tool])
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"]
            self.assertEqual(records.listing(s,u),[])
            a,created=memo.execute_capture(s,u,tool,text)
            self.assertTrue(created);self.assertEqual(a["body"],text)
            b,created=memo.execute_capture(s,u,tool,text)
            self.assertFalse(created);self.assertEqual(a["id"],b["id"])
            self.assertEqual(len(records.listing(s,u)),1)
            c,created=memo.execute_capture(s,u,{"type":"memo.capture","title":"总结","source":"composed","body":"明确结论"}, "之前讨论的内容")
            self.assertTrue(created);self.assertEqual(c["body"],"明确结论")
            with self.assertRaises(ValueError):memo.execute_capture(s,u,dict(tool,body="override"),text)
            with self.assertRaises(ValueError):memo.execute_capture(s,u,tool,"password: private123")
            records.delete(s,u,{"id":a["id"],"revision":a["revision"]})
            with self.assertRaises(Conflict):memo.execute_capture(s,u,tool,text)
