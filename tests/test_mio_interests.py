import tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from backend.storage import Store
from backend import mio,mio_interests as interests,records

class InterestTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"db");self.uid=self.store.bootstrap_personal()["id"]
    def prefs(self,**p):return mio.set_preferences(self.store,self.uid,{"brief":"",**p})
    def test_explicit_chat_only_and_opt_in(self):
        self.assertFalse(interests.observe(self.store,self.uid,"我喜欢开源项目"))
        self.prefs(learnFromMay=True)
        self.assertFalse(interests.observe(self.store,self.uid,"GitHub 怎么注册？"))
        self.assertTrue(interests.observe(self.store,self.uid,"我喜欢开源项目"))
        self.assertIn("开源项目",mio.preferences(self.store,self.uid)["mayTopics"])
        self.assertFalse(interests.observe(self.store,self.uid,"我喜欢开源项目"))
        self.assertEqual(mio.preferences(self.store,"other")["mayTopics"],[])
        self.prefs(learnFromMay=False)
        self.assertEqual(mio.preferences(self.store,self.uid)["mayTopics"],[])
    def test_memo_recent_records_and_exclusions(self):
        self.prefs(learnFromMemo=True)
        a=records.save(self.store,self.uid,{"kind":"note","title":"科研论文笔记","body":"游戏"})
        b=records.save(self.store,self.uid,{"kind":"note","title":"科研论文实验","body":"游戏"})
        p=mio.preferences(self.store,self.uid)
        self.assertIn("科研论文",p["memoTopics"])
        self.assertNotIn("游戏",p["memoTopics"])
        records.delete(self.store,self.uid,b)
        self.assertEqual(mio.preferences(self.store,self.uid)["memoTopics"],[])
        records.save(self.store,self.uid,{"kind":"task","title":"复习英语"})
        self.assertIn("英语学习",mio.preferences(self.store,self.uid)["memoTopics"])
        self.prefs(learnFromMemo=False)
        self.assertEqual(mio.preferences(self.store,self.uid)["memoTopics"],[])
    def test_strict_limit_and_manual_override(self):
        rows=[{"key":str(i),"title":"开源项目 "+str(i),"sourceUrl":"https://example"+str(i%4)+".org/"+str(i),"summary":"","publishedAt":"","category":"","marketRank":i+1,"marketEvidence":"榜单"} for i in range(20)]
        rows.append({"key":"bad","title":"热门足球比赛","sourceUrl":"https://sports.example.org/a","marketRank":1,"marketEvidence":"热榜"})
        p={"brief":"只看开源项目，不要足球","mayTopics":["体育"],"memoTopics":[]}
        shown=interests.select(rows,p,lambda x:x["sourceUrl"].split("/")[2],datetime.now(timezone.utc))
        self.assertEqual(len(shown),8)
        self.assertTrue(all("开源" in x["title"] for x in shown))
        self.assertEqual(interests.select(rows,{},lambda x:"a",datetime.now(timezone.utc)),[])
        self.assertEqual(interests.select(rows,{"brief":"量子纠缠"},lambda x:"a",datetime.now(timezone.utc)),[])
