import unittest,tempfile
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
from backend import mio_tavily as t, mio, mio_reader, feed_sources
from backend.storage import Store

class TavilyMioTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"db")
        self.user=self.store.bootstrap_personal()["id"]
        env=patch.dict("os.environ",{"MAY_MIO_TAVILY":"1","TAVILY_KEY":"fake-test-only","MAY_MIO_TAVILY_SEARCH_DAILY":"1","MAY_MIO_TAVILY_EXTRACT_DAILY":"1"})
        env.start();self.addCleanup(env.stop)
    def test_search_budget_persists_and_cache_reused(self):
        result={"results":[{"title":"Real result","url":"https://example.org/a?utm_source=test","content":"Source summary"}]}
        with patch.object(t,"call",return_value=result) as call:
            a=t.topic_rows(self.store,"AI")
            self.assertEqual(a[0]["sourceUrl"],"https://example.org/a")
            self.assertEqual(a[0]["publishedAt"],"")
            self.assertEqual(a[0]["searchProvider"],"Tavily")
            self.assertEqual(t.topic_rows(self.store,"AI"),a)
            self.assertEqual(t.topic_rows(Store(Path(self.tmp.name)/"db"),"开源"),[])
            self.assertEqual(call.call_count,1)
    def test_x_only_post_urls_and_no_guessed_dates(self):
        rows=t.normalize({"results":[{"title":"Home","url":"https://x.com/OpenAI"},{"title":"Real post","url":"https://x.com/OpenAI/status/123","published_date":"2020-01-01T00:00:00Z"},{"title":"Bad","url":"https://127.0.0.1/a"}]},"社交")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["publishedAt"],"2020-01-01T00:00:00+00:00")
    def test_preference_not_sent(self):
        with patch.object(t,"call",return_value={"results":[]}) as call:
            t.personal(self.store,"喜欢开源，私人文字不应该发送")
            self.assertEqual(call.call_count,1)
            self.assertNotIn("私人文字",str(call.call_args))
    def test_extract_budget_and_restricted_urls(self):
        url="https://example.org/a"
        with patch.object(t,"call",return_value={"results":[{"url":url,"raw_content":"Source text. "*30}]}) as call:
            self.assertIsNone(t.extract(self.store,"https://127.0.0.1/a"))
            self.assertEqual(t.extract(self.store,url)["mode"],"tavily_extract")
            self.assertIsNone(t.extract(self.store,url))
            self.assertEqual(call.call_count,1)
    def test_reader_does_not_bypass_restrictions(self):
        article={"id":"a","title":"Article","summary":"Summary","sourceUrl":"https://www.nasa.gov/article/"}
        with patch.object(mio,"feed",return_value={"items":[article],"total":1}),patch.object(t,"cached",return_value=[]):
            k=mio.personalized(self.store,self.user,"discover",1)["items"][0]["key"]
        with patch.object(mio_reader,"extract_page",return_value={"mode":"unavailable","reason":"原文包含访问限制"}),patch.object(t,"extract") as ext:
            self.assertEqual(mio_reader.read(self.store,self.user,k,True)["mode"],"unavailable")
            ext.assert_not_called()
    def test_discovery_receives_search_results(self):
        x=t.normalize({"results":[{"title":"Search result","url":"https://example.org/a","content":"Summary"}]},"AI")[0]
        with patch.object(t,"cached",return_value=[x]),patch.object(feed_sources,"feed",return_value={"items":[x],"total":1}) as f:
            a=mio.personalized(self.store,self.user,"discover",1)
            self.assertEqual(a["items"][0]["title"],"Search result")
            f.assert_called_once_with("discover",1,[x])
