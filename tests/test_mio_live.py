import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from backend import mio_live as m, mio_public, feed_sources

class LiveSourcesTest(unittest.TestCase):
    def test_hotboard_rejects_old_and_missing_dates(self):
        rows=[{"title":"A","url":"https://example.org/a"}]
        with patch.object(m,"fetch_json",return_value={"update_time":"2020-01-01T00:00:00Z","list":rows}):
            with self.assertRaises(ValueError):m.hotboard("weibo")
        with patch.object(m,"fetch_json",return_value={"update_time":datetime.now(timezone.utc).isoformat(),"list":rows}):
            data,updated=m.hotboard("weibo")
            self.assertEqual(data[0]["publishedAt"],"")
            self.assertEqual(data[0]["category"],"趋势")
            self.assertGreater(updated,0)
    def test_video_embed_uses_validated_url(self):
        rows=m.parse("bilibili",{"code":0,"data":{"list":[{"bvid":"BV13RCCzqEUX","title":"Video","pubdate":1797160602,"stat":{"view":312346}}]}})
        self.assertEqual(rows[0]["metric"],"312346")
        self.assertIn("player.bilibili.com",m.embed(rows[0]["sourceUrl"])["embedUrl"])
        self.assertIsNone(m.embed("https://evil.com/video/BV13RCCzqEUX"))
        self.assertIsNone(m.embed("https://x.com@evil.com/abc/status/1"))
        self.assertEqual(m.embed("https://x.com/Interior/status/507185938620219395")["embedId"],"507185938620219395")
    def test_lemmy_filters_removed(self):
        base={"name":"Real","ap_id":"https://lemmy.world/post/1","body":"Text","published":"2026-12-14T00:00:00Z"}
        data={"posts":[{"post":base},{"post":dict(base,nsfw=True)},{"post":dict(base,deleted=True)}]}
        with patch.dict("os.environ",{"MAY_SINGLE_USER":"1"}):
            rows=m.parse("lemmy",data)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["readerBody"],"Text")
        with patch.dict("os.environ",{"MAY_SINGLE_USER":"0"}):
            self.assertNotIn("readerBody",m.parse("lemmy",data)[0])
    def test_feed_with_public_sources(self):
        x=m.make("Public","https://example.org/public","Test",published=datetime.now(timezone.utc).isoformat())
        with patch.dict("os.environ",{"MAY_MIO_PUBLIC_SOURCES":"1","MAY_MIO_RSS":"[]"}),patch.object(m,"collect",return_value=[x]),patch.dict(feed_sources.CACHE,{"time":0,"config":"","items":[],"groups":{}},clear=True):
            self.assertEqual(feed_sources.feed("today",1)["items"],[x])
    def test_uapis_board_preserves_source_update(self):
        row=m.make("Topic","https://example.org/one","Test")
        with patch.dict("os.environ",{"MAY_MIO_PUBLIC_SOURCES":"1","MAY_MIO_NEWSNOW_URL":"","MAY_MIO_DAILYHOT_URL":""}),patch.object(m,"hotboard",return_value=([row],123)):
            board=mio_public.read_board(("douyin","抖音",""))
        self.assertEqual(board["updated"],123)
        self.assertEqual(board["provider"],"uapis")
        self.assertEqual(board["items"][0]["rank"],1)
