import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import mio_market as market,mio_live,mio_search,mio_tavily,mio_delivery,mio
from datetime import datetime,timedelta

class MarketTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"db")
        self.uid=self.store.bootstrap_personal()["id"]
    def test_cold_start_uses_456_real_unique_archive_links(self):
        with patch.object(market.mio_live,"fetch_json",side_effect=AssertionError("no upstream needed for seed")):
            data=market.serve(self.store,self.uid,"featured",1)
            with self.store.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM mio_market").fetchone()[0],456)
            self.assertGreaterEqual(data["total"],400)
            self.assertEqual(len(data["items"]),20)
            self.assertTrue(all(x.get("sourceArchive") and not x["publishedAt"] for x in data["items"]))
            self.assertTrue(all(not x.get("metricKind") for x in data["items"]))
            self.assertGreater(len({x["source"] for x in data["items"]}),1)
            self.assertIsNotNone(mio.get_article(self.store,self.uid,data["items"][0]["key"]))
            self.assertFalse(set(x["key"] for x in data["items"])&set(x["key"] for x in market.serve(self.store,self.uid,"featured",2)["items"]))
    def test_public_archive_normalizes_video_and_rejects_wrong_domain(self):
        rows=market.public_archive_rows([{"title":"Video","url":"https://b23.tv/BV13RCCzqEUX"},{"title":"Bad","url":"https://evil.com/BV13RCCzqEUX"}],"bilibili","2026-11-20")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["sourceUrl"],"https://www.bilibili.com/video/BV13RCCzqEUX")
        self.assertEqual(rows[0]["publishedAt"],"")
        self.assertNotIn("metricValue",rows[0])
    def test_day_rollover_archives_observation_and_does_not_invent_date(self):
        today=market.day();yesterday=(datetime.now(market.CST).date()-timedelta(days=1)).isoformat()
        row=mio_live.make("Public article","https://example.org/article","Example","summary")
        with patch.object(market,"day",return_value=yesterday):
            market.put(self.store,[market.observed(row,1,yesterday)])
        market.archive(self.store)
        data=market.serve(self.store,self.uid,"featured",1)
        self.assertEqual(data["items"][0]["archiveDay"],yesterday)
        self.assertEqual(data["items"][0]["publishedAt"],"")
    def test_search_returns_references_without_model(self):
        with patch.dict("os.environ",{"TAVILY_KEY":"fake"}),patch.object(mio_tavily,"call",return_value={"results":[{"title":"Real","url":"https://example.org/real","content":"Summary"}]}):
            data=mio_search.run(self.store,self.uid,"public question")
            self.assertEqual(data["total"],1)
            self.assertEqual(mio.get_article(self.store,self.uid,data["items"][0]["key"])["title"],"Real")
        with self.assertRaises(ValueError):mio_search.run(self.store,self.uid,"http://127.0.0.1/a")
    def test_discovery_market_no_model_or_network(self):
        with patch.dict("os.environ",{"MAY_MIO_MARKET":"1","MAY_MIO_PUBLIC_SOURCES":"1"}),patch.object(market,"schedule"),patch.object(mio,"personalized",side_effect=AssertionError("no model")):
            self.assertEqual(mio_delivery.load(self.store,self.uid,"discover",1)["empty_reason"],"no_interests")
            mio.set_preferences(self.store,self.uid,{"brief":"开源、AI模型、游戏"})
            a=mio_delivery.load(self.store,self.uid,"discover",1)
            self.assertEqual(a["selection"],"personal");self.assertLessEqual(a["total"],8)
            self.assertEqual(len(a["items"]),a["total"])

    def test_discover_includes_retained_daily_recommendations_without_duplicates(self):
        import_seed=market.import_seed
        import_seed(self.store)
        item=mio_live.make("Retained recommendation","https://example.org/retained","Example","summary")
        key=mio.item_key(item)
        item=market.observed(item,1,market.day(),"来源热榜")
        with self.store.db() as c:
            c.execute("INSERT INTO mio_market_daily VALUES(?,?,?,?)",(market.day(),key,json.dumps({**item,"key":key}),1.0))
        mio.set_preferences(self.store,self.uid,{"brief":"Retained recommendation"})
        first=market.serve(self.store,self.uid,"discover",1)
        self.assertIn(key,[x["key"] for x in first["items"]])
        market.put(self.store,[item])
        second=market.serve(self.store,self.uid,"discover",1)
        self.assertEqual(first["total"],second["total"])
        self.assertEqual([x["key"] for x in second["items"]].count(key),1)
