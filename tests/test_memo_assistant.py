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

    def test_capture_reusable_material_verbatim(self):
        text="六级作文模板\nNowadays, [topic] has become increasingly common in our daily lives. From my perspective, [topic] plays a vital role in our study and life.\nIn conclusion, we should take effective measures to improve our ability."
        p=memo.capture_candidate(text)
        self.assertEqual(p["title"],"六级作文模板");self.assertEqual(p["body"],text)
        self.assertEqual(memo.capture_candidate(text)["operation"],p["operation"])
        self.assertIsNone(memo.capture_candidate(text+"\n帮我优化一下"))
        self.assertIsNone(memo.capture_candidate(text+"\n不要保存"))
        self.assertIsNone(memo.capture_candidate("我今天去上课了"*20))
