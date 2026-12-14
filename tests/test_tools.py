import tempfile,unittest
from pathlib import Path
from backend.storage import Store
from backend import records,tools,asset_search,mio
from unittest.mock import patch

class ToolTests(unittest.TestCase):
    def test_search_reference_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"];v=s.create("other","longpassword")["id"]
            n=records.save(s,u,{"kind":"note","title":"科研计划","body":"Python test"})
            records.save(s,v,{"kind":"note","title":"科研计划","body":"private"})
            result=asset_search.search(s,u,"科研")
            self.assertEqual([x["id"] for x in result],[n["id"]])
            ref={"kind":"record","id":n["id"],"title":n["title"]}
            messages=[{"role":"user","content":"分析","refs":[ref]}]
            data,known,mode=tools.collect(s,u,"分析",messages,"UTC",None,lambda:False,lambda x:None)
            self.assertEqual(known[n["id"]]["body"],"Python test")
            self.assertIsNone(mode)
            data,known,mode=tools.collect(s,v,"分析",messages,"UTC",None,lambda:False,lambda x:None)
            self.assertTrue(data["references"][0]["missing"])
            self.assertEqual(known,{})
            records.delete(s,u,n)
            self.assertEqual(asset_search.search(s,u,"科研"),[])
            self.assertEqual(tools.scope("查找我的文件 Python",[]),("assets","read"))
            with self.assertRaises(ValueError):tools.validate_refs([{"kind":"article","id":"bad"}])
    def test_article_cache(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"]
            article={"id":"x","title":"Test","summary":"real","sourceUrl":"https://example.org/x"}
            with patch("backend.mio.feed",return_value={"items":[article],"total":1}):
                item=mio.personalized(s,u,"discover",1)["items"][0]
            self.assertEqual(mio.get_article(s,u,item["key"])["title"],"Test")
