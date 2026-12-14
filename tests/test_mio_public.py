import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import mio,mio_public,feed_sources

class PublicMioTest(unittest.TestCase):
    def test_public_board_shared_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");u=store.bootstrap_personal()["id"];v=store.create("other","longpassword")["id"]
            x=mio_public.item("Real topic","https://example.org/topic","source","Source excerpt")
            b={"id":"baidu","title":"百度热搜","items":[{**x,"rank":1}],"updated":1,"status":"live"}
            mio.set_preferences(store,u,{"brief":"AI"})
            with patch.object(mio_public,"BOARD_SPECS",[("baidu","百度热搜","")]),patch.object(mio_public,"read_board",return_value=b) as fetch:
                a=mio.personalized(store,u,"today",1)
                mio.feedback(store,u,{"key":a["items"][0]["key"],"title":x["title"],"category":"热榜","vote":"hide"})
                self.assertEqual(a,mio.personalized(store,v,"today",1))
                self.assertEqual(a,mio.personalized(store,u,"today",1))
                self.assertEqual(fetch.call_count,1)
    def test_editorial_persistent_and_no_fake_articles(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");u=store.bootstrap_personal()["id"]
            x=mio_public.item("Real article","https://example.org/read","source","Source material "*10)
            with patch.object(feed_sources,"feed",return_value={"items":[x],"total":1}),patch.object(mio,"rank",return_value=None):
                a=mio.personalized(store,u,"featured",1)
                self.assertEqual(len(a["items"]),1)
                self.assertEqual(a["items"][0]["sourceUrl"],x["sourceUrl"])
                self.assertEqual(a["items"][0]["editorialMode"],"source")
            with patch.object(feed_sources,"feed",side_effect=AssertionError("archive should be cached")):
                self.assertEqual(a,mio.personalized(store,u,"featured",1))
    def test_bilibili_source_order(self):
        raw=json.dumps({"data":{"list":[{"bvid":"BV1","title":"First"},{"bvid":"BV2","title":"Second"}]}})
        self.assertEqual([x["title"] for x in mio_public.parse_direct("bilibili",raw,"B站")],["First","Second"])
    def test_authorized_rss_only(self):
        raw=b'<rss><channel><title>Source</title><item><title>Article</title><link>https://example.org/a</link><description>Preview</description><content xmlns="urn:content"><![CDATA[<p>First</p><p>Second</p>]]></content></item></channel></rss>'
        with patch.dict("os.environ",{"MAY_MIO_FULLTEXT_FEEDS":"[]"}):
            self.assertNotIn("readerBody",feed_sources.parse(raw,"https://example.org/rss")[0])
        with patch.dict("os.environ",{"MAY_MIO_FULLTEXT_FEEDS":'["https://example.org/rss"]'}):
            self.assertEqual(feed_sources.parse(raw,"https://example.org/rss")[0]["readerBody"],"First\n\nSecond")
