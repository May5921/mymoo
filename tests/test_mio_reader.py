import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from backend import mio,mio_reader
from backend.storage import Store

class ReaderTests(unittest.TestCase):
    def test_restricted_and_private_hosts(self):
        with patch.dict("os.environ",{"MAY_MIO_READER_HOSTS":"[]"}):
            self.assertIsNone(mio_reader.allowed_url("https://www.chinanews.com.cn/a",False))
            self.assertIsNotNone(mio_reader.allowed_url("https://www.chinanews.com.cn/a",True))
            self.assertIsNone(mio_reader.allowed_url("https://127.0.0.1/a",True))
            self.assertIsNone(mio_reader.allowed_url("https://www.chinanews.com.cn@evil.org/a",True))
    def test_scoped_cache(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db");u=store.bootstrap_personal()["id"];v=store.create("other","longpassword")["id"]
            article={"id":"x","title":"Article","summary":"Preview","sourceUrl":"https://www.chinanews.com.cn/a"}
            with patch.object(mio,"feed",return_value={"items":[article],"total":1}):
                key=mio.personalized(store,u,"discover",1)["items"][0]["key"]
            data={"mode":"extracted","body":"正文"}
            with patch.object(mio_reader,"extract_page",return_value=data) as extract:
                self.assertEqual(mio_reader.read(store,u,key,True),data)
                self.assertEqual(mio_reader.read(store,u,key,True),data)
                self.assertEqual(extract.call_count,1)
                self.assertIsNone(mio_reader.read(store,v,key,True))
    def test_robots_and_paywall(self):
        with patch.object(mio_reader,"permitted",return_value=False),patch.object(mio_reader,"download") as download:
            self.assertEqual(mio_reader.extract_page("https://www.chinanews.com.cn/a")["mode"],"unavailable")
            download.assert_not_called()
        with patch.object(mio_reader,"permitted",return_value=True),patch.object(mio_reader,"download",return_value=(b'<script>{"isAccessibleForFree":false}</script>',"text/html")):
            self.assertEqual(mio_reader.extract_page("https://www.chinanews.com.cn/a")["mode"],"unavailable")

    def test_may_supplement_calls_real_stream_binding_and_reports_fallback(self):
        from backend.core import stream,ModelError
        self.assertIs(mio_reader.model_stream,stream)
        article={"title":"测试文章","summary":"已有真实摘要","source":"示例"}
        def fake(row,messages):
            self.assertIn("已有真实摘要",messages[-1]["content"])
            yield {"type":"delta","text":"站内补充结果"}
        with patch("backend.search.search_ready",return_value=False),patch.object(mio_reader,"model_stream",side_effect=fake):
            result=mio_reader.may_supplement(article,{"model":"test"})
            self.assertEqual(result["mode"],"may_supplement")
            self.assertEqual(result["body"],"站内补充结果")
        with patch("backend.search.search_ready",return_value=False),patch.object(mio_reader,"model_stream",side_effect=ModelError("test")):
            self.assertEqual(mio_reader.may_supplement(article,{"model":"test"})["body"],"已有真实摘要")
