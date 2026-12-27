import tempfile,unittest
from pathlib import Path
from backend.storage import Store
from backend import records,tools,asset_search,mio,mio_reader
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
    def test_asset_search_requires_actual_phrase_or_all_explicit_terms(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"]
            hit=records.save(s,u,{"kind":"note","title":"科研计划","body":"Python 测试记录"})
            records.save(s,u,{"kind":"note","title":"无关测试","body":"只有一个相同词"})
            self.assertEqual(asset_search.search(s,u,"不存在的交互测试字串Q8V4XZ"),[])
            self.assertEqual([x["id"] for x in asset_search.search(s,u,"科研 Python")],[hit["id"]])
            self.assertEqual([x["id"] for x in asset_search.search(s,u,"科研计划")],[hit["id"]])
            self.assertEqual(asset_search.search(s,u,"科研 Q8V4XZ"),[])
    def test_article_reference_reuses_what_user_read_not_just_title(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"];v=s.create("other","longpassword")["id"]
            article={"id":"x","title":"Test","summary":"摘要","sourceUrl":"https://example.org/x"}
            with patch("backend.mio.feed",return_value={"items":[article],"total":1}):
                item=mio.personalized(s,u,"discover",1)["items"][0]
            ref={"kind":"article","id":item["key"],"title":"Test"};messages=[{"role":"user","content":"分析","refs":[ref]}]
            def context(who):
                data,_,_=tools.collect(s,who,"分析",messages,"UTC",None,lambda:False,lambda x:None,model_directed=True)
                return data["references"][0]
            self.assertEqual(context(u)["object"]["readerMode"],"summary_only")
            mio_reader.remember_reference(s,u,item["key"],{"mode":"extracted","body":"真实正文，而不只是标题"})
            with patch("backend.mio_reader.read",side_effect=AssertionError("must not fetch during chat")):
                self.assertEqual(context(u)["object"]["readerBody"],"真实正文，而不只是标题")
                self.assertTrue(context(v)["missing"])
    def test_article_cache(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"]
            article={"id":"x","title":"Test","summary":"real","sourceUrl":"https://example.org/x"}
            with patch("backend.mio.feed",return_value={"items":[article],"total":1}):
                item=mio.personalized(s,u,"discover",1)["items"][0]
            self.assertEqual(mio.get_article(s,u,item["key"])["title"],"Test")
