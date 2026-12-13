import unittest
from unittest.mock import patch, MagicMock
from backend import mio

class MioTest(unittest.TestCase):
    def test_unconfigured_and_validation(self):
        with patch.dict("os.environ",{"MAY_MIO_URL":""}):
            with self.assertRaises(mio.Unavailable):mio.feed("today",1)
        with self.assertRaises(ValueError):mio.feed("bad",1)
    def test_real_contract(self):
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'{"total":1,"items":[{"id":1,"title":"News","summary":"Text","source_url":"https://example.org","published_at":"2026-12-14"}]}'
        with patch.dict("os.environ",{"MAY_MIO_URL":"http://127.0.0.1:8000"}), patch("backend.mio.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value=response
            data=mio.feed("today",1)
            self.assertEqual(data["items"][0]["title"],"News")
            self.assertEqual(data["total"],1)
            self.assertIn("/api/feed?",opener.return_value.open.call_args.args[0].full_url)
        self.assertEqual(mio.safe_url("javascript:alert(1)"),"")
