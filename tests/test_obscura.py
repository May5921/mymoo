import os
import io
import types
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import research, obscura, mio_reader

URL = "https://example.org/story"


class BrowserTest(unittest.TestCase):
    def test_worker_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = tmp + "/worker.sock"

            cli = Path(tmp, "obscura")
            cli.write_text("""#!/usr/bin/python3
import sys
assert sys.argv[1:] == ['fetch','https://example.org/story','--dump','html','--timeout','10','--quiet']
print('<html><body><article><p>' + '动态文章内容测试，核验阅读链路。' * 50 + '</p></article></body></html>')
""")
            cli.chmod(0o700)
            worker = Path("scripts/obscura_worker.py").read_text().replace("/usr/local/bin/obscura", str(cli))
            with patch.object(obscura,"ready",return_value=True), patch("socket.socket") as transport, patch.dict(os.environ, MAY_OBSCURA_SOCKET=path), patch.object(research.search, "TAVILY_KEY", ""):
                client = transport.return_value.__enter__.return_value
                def response(mode):
                    raw = subprocess.check_output([sys.executable,"-c",worker],input=client.sendall.call_args.args[0],timeout=5)
                    return io.BytesIO(raw)
                client.makefile.side_effect = response
                self.assertTrue(research.read_ready())
                pages = research.extract([URL, URL, "http://127.0.0.1/", URL+"?secret=1"])
            self.assertEqual([p["provider"] for p in pages], ["Obscura"])
            self.assertIn("动态文章", pages[0]["text"])

    def test_partial(self):
        second, blocked = URL+"2", URL+"3"
        with patch.object(obscura,"batch",return_value={second:{"body":"B"},blocked:{"mode":"unavailable"}}), patch.object(research,"tavily_extract",return_value=[{"url":URL}]) as fallback:
            pages = research.extract([URL,second,blocked])
            fallback.assert_called_once_with([URL])
            self.assertEqual([x["url"] for x in pages],[URL,second])

    def test_restricted(self):
        self.assertEqual(mio_reader.parse_article(URL,b'{"isAccessibleForFree": false}')["mode"],"unavailable")
        with patch.object(mio_reader,"permitted",return_value=False), patch.object(obscura,"read") as reader:
            self.assertEqual(mio_reader.extract_page(URL)["mode"],"unavailable")
            reader.assert_not_called()

    def test_mio(self):
        live = types.SimpleNamespace(embed=lambda url: None)
        tavily = types.SimpleNamespace(extract=lambda *_: self.fail("unexpected fallback"))
        with patch.dict(sys.modules, {"backend.mio_live":live,"backend.mio_tavily":tavily}), \
             patch.object(mio_reader.mio,"get_article",return_value={"sourceUrl":URL}), \
             patch.object(mio_reader,"allowed_url",return_value=URL), \
             patch.object(mio_reader,"_cache_get",return_value=None), \
             patch.object(mio_reader,"_cache_put"), \
             patch.object(mio_reader,"extract_page") as local, \
             patch.object(obscura,"read",return_value={"mode":"extracted","body":"rendered"}) as reader:
            local.return_value={"mode":"unavailable","reason":"原文包含访问限制"}
            mio_reader.read(None,"uid","a"*64)
            reader.assert_not_called()
            local.return_value={"mode":"unavailable","reason":"未能识别有效文章正文"}
            self.assertEqual(mio_reader.read(None,"uid","a"*64)["body"],"rendered")
            reader.assert_called_once_with(URL)

    def test_disabled(self):
        with patch.dict(os.environ,MAY_OBSCURA_SOCKET="/missing.sock"), patch.object(research.search,"TAVILY_KEY",""):
            self.assertFalse(research.read_ready())
            self.assertEqual(research.extract([URL]),[])
