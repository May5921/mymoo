import unittest
from unittest.mock import patch, MagicMock
from backend import mio

class MioTest(unittest.TestCase):
    def test_unconfigured_and_validation(self):
        with patch.dict("os.environ",{"MAY_MIO_URL":"","MAY_MIO_RSS":"[]","MAY_MIO_PUBLIC_SOURCES":"0"}):
            with self.assertRaises(mio.Unavailable):mio.feed("today",1)
        with self.assertRaises(ValueError):mio.feed("bad",1)
    def test_empty_bridge_uses_rss_and_keeps_provider_for_pagination(self):
        item={"id":"rss","title":"Real source","sourceUrl":"https://example.org/a"}
        with patch.dict("os.environ",{"MAY_MIO_URL":"https://bridge.example.org","MAY_MIO_RSS":'["https://example.org/feed"]',"MAY_MIO_PUBLIC_SOURCES":"0"}), patch.dict(mio._PROVIDER,{},clear=True), patch("backend.mio.bridge_feed",return_value={"items":[],"total":0}) as bridge, patch("backend.feed_sources.feed",return_value={"items":[item],"total":40,"provider":"rss"}) as rss:
            self.assertEqual(mio.feed("discover",1)["items"],[item])
            self.assertEqual(mio.feed("discover",2)["provider"],"rss")
            self.assertEqual(bridge.call_count,1)
            self.assertEqual(rss.call_count,2)
    def test_real_contract(self):
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'{"total":1,"items":[{"id":1,"title":"News","summary":"Text","source_url":"https://example.org","published_at":"2026-12-14"}]}'
        with patch.dict("os.environ",{"MAY_MIO_URL":"http://127.0.0.1:8000","MAY_MIO_PUBLIC_SOURCES":"0"}), patch("backend.mio.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value=response
            data=mio.feed("today",1)
            self.assertEqual(data["items"][0]["title"],"News")
            self.assertEqual(data["total"],1)
            self.assertIn("/api/feed?",opener.return_value.open.call_args.args[0].full_url)
        self.assertEqual(mio.safe_url("javascript:alert(1)"),"")

    def test_personal_digest_persistence_and_feedback(self):
        import tempfile
        from pathlib import Path
        from backend.storage import Store
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db");u=store.bootstrap_personal()["id"]
            v=store.create("other","longpassword")["id"]
            def article(i,title):
                return {"id":str(i),"title":title,"summary":"","sourceUrl":"https://example.org/"+str(i),"source":"source","publishedAt":"2026-12-14","category":"AI","cover":""}
            a,b=article(1,"Python 开源工具"),article(2,"体育比赛")
            mio.set_preferences(store,u,{"brief":"Python 开源"})
            with patch("backend.mio.feed",return_value={"items":[b,a],"total":2}) as upstream:
                result=mio.personalized(store,u,"discover",1)
                self.assertEqual(result["selection"],"keywords")
                self.assertEqual(result["items"][0]["title"],a["title"])
                self.assertEqual(mio.personalized(store,u,"discover",1)["items"],result["items"])
                self.assertEqual(upstream.call_count,1)
                key=mio.item_key(a)
                mio.feedback(store,u,{"key":key,"title":a["title"],"category":"AI","vote":"hide"})
                self.assertEqual(len(mio.personalized(store,u,"discover",1)["items"]),1)
                self.assertEqual(mio.preferences(store,v)["brief"],"")
                mio.feedback(store,u,{"key":key,"title":a["title"],"category":"AI","vote":"clear"})
                self.assertEqual(len(mio.personalized(store,u,"discover",1)["items"]),2)
    def test_model_cannot_invent_items(self):
        row={"key":"test"}
        from unittest.mock import patch
        item={"title":"source","summary":"","category":"AI","publishedAt":""}
        def fake(*args):
            yield {"type":"delta","text":'{"ids":[3]}'}
        with patch("backend.mio.model_stream",fake):
            self.assertIsNone(mio.rank(row,"AI",[item],[],[]))
        def good(*args):
            yield {"type":"delta","text":'{"ids":[0,0]}'}
        with patch("backend.mio.model_stream",good):
            self.assertEqual(mio.rank(row,"AI",[item],[],[]),[item])

    def test_empty_digest_is_not_reused(self):
        import tempfile
        from pathlib import Path
        from backend.storage import Store
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db");u=store.bootstrap_personal()["id"]
            mio.set_preferences(store,u,{"brief":"开源"})
            article={"id":"1","title":"Python 开源","summary":"","sourceUrl":"https://example.org/new","source":"source","publishedAt":"2026-12-14","category":"AI","cover":""}
            with patch("backend.mio.feed",side_effect=[{"items":[],"total":0},{"items":[article],"total":1}]):
                first=mio.personalized(store,u,"discover",1)
                self.assertEqual(first["empty_reason"],"no_source_items")
                self.assertEqual(mio.personalized(store,u,"discover",1)["items"][0]["title"],article["title"])

    def test_recent_focus_has_no_eight_topic_limit_and_preserves_long_term(self):
        import tempfile,time
        from pathlib import Path
        from backend.storage import Store
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db");u=store.bootstrap_personal()["id"]
            v=store.create("other","longpassword")["id"]
            mio.set_preferences(store,u,{"brief":"开源项目"})
            for i in range(12):
                mio.change_focus(store,u,{"topic":"公开主题"+str(i),"action":"follow"})
            state=mio.change_focus(store,u,{"topic":"英语六级","action":"follow"})
            self.assertEqual(len(state["focus"]),13)
            self.assertEqual(state["brief"],"开源项目")
            self.assertEqual(mio.preferences(store,v)["focus"],[])
            article={"id":"1","title":"六级英语阅读","summary":"学习英语六级","sourceUrl":"https://example.org/cet6","source":"source","publishedAt":"","category":"学习","cover":""}
            article["key"]=mio.item_key(article)
            with patch("backend.mio.candidates",return_value=[]),patch("backend.mio.topic_candidates",return_value=[article]):
                self.assertEqual(mio.personalized(store,u,"discover",1)["items"][0]["title"],article["title"])
            state=mio.change_focus(store,u,{"topic":"英语六级","action":"remove"})
            self.assertEqual(len(state["focus"]),12)
            self.assertEqual(state["brief"],"开源项目")
            with store.db() as c:c.execute("UPDATE mio_focus SET updated=? WHERE uid=?",(int(time.time())-mio.FOCUS_TTL-1,u))
            self.assertEqual(mio.preferences(store,u)["focus"],[])
