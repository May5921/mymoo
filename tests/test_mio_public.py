import tempfile,unittest,json,time
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import mio,mio_public,feed_sources

class PublicMioTest(unittest.TestCase):
    def test_public_board_shared_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");u=store.bootstrap_personal()["id"];v=store.create("other","longpassword")["id"]
            x=mio_public.item("Real topic","https://example.org/topic","source","Source excerpt")
            b={"id":"baidu","title":"百度热搜","items":[{**x,"rank":1}],"updated":int(time.time()),"status":"live"}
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

    def test_configured_aggregator_and_correct_video_rank(self):
        import os
        from urllib.error import HTTPError
        rows={"status":"success","items":[{"title":"Video","url":"https://www.bilibili.com/video/BV1"}]}
        with patch.dict(os.environ,{"MAY_MIO_NEWSNOW_URL":"http://127.0.0.1:4444","MAY_MIO_DAILYHOT_URL":""}),patch.object(mio_public,"fetch",return_value=json.dumps(rows)) as fetch:
            board=mio_public.read_board(("bilibili","B站热门视频","https://example.org/direct"))
            self.assertEqual(board["provider"],"newsnow")
            self.assertEqual(board["items"][0]["rank"],1)
            self.assertIn("id=bilibili-ranking",fetch.call_args.args[0])
        daily={"code":200,"data":[{"title":"Topic","url":"https://s.weibo.com/weibo?q=topic","hot":100}]}
        with patch.dict(os.environ,{"MAY_MIO_NEWSNOW_URL":"","MAY_MIO_DAILYHOT_URL":"http://127.0.0.1:6688"}),patch.object(mio_public,"fetch",return_value=json.dumps(daily)):
            board=mio_public.read_board(("weibo","微博热搜",""))
            self.assertEqual(board["provider"],"dailyhot")
            self.assertEqual(board["items"][0]["title"],"Topic")

    def test_chinanews_public_html_section(self):
        raw='<h2>其他内容</h2><a href="/sh/2026/12-14/111.shtml">无关的新闻</a><h2>中新热榜</h2><ul><li><a href="/sh/2026/12-14/222.shtml" title="第一条真实新闻标题">第一条...</a></li><li><a href="https://example.org/sh/2026/12-14/333.shtml">外站无关标题</a></li><li><a href="/cj/2026/12-14/444.shtml">第二条真实新闻标题</a></li></ul><h2>热门图片</h2><a href="/sh/2026/12-14/555.shtml">不在热榜的新闻</a>'
        rows=mio_public.parse_direct("chinanews",raw,"中新热榜")
        self.assertEqual([x["title"] for x in rows],["第一条真实新闻标题","第二条真实新闻标题"])
        with self.assertRaises(ValueError):
            mio_public.parse_direct("chinanews","<html>没有榜单</html>","中新热榜")

    def test_official_appstore_order(self):
        raw=json.dumps({"feed":{"results":[{"name":"App One","url":"https://apps.apple.com/cn/app/id1","artistName":"Developer"},{"name":"App Two","url":"https://apps.apple.com/cn/app/id2"}]}})
        self.assertEqual([x["title"] for x in mio_public.parse_direct("appstore",raw,"App Store 免费榜")],["App One","App Two"])
