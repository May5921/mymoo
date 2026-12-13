import unittest
from backend import feed_sources as f
class FeedSourceTest(unittest.TestCase):
    def test_rss_atom_and_no_invented_date(self):
        rss=b'<rss><channel><title>Test</title><item><title>A</title><link>https://example.org/a</link><description>hello</description><pubDate>Mon, 14 Dec 2026 00:00:00 GMT</pubDate></item><item><title>B</title><link>https://example.org/b</link></item></channel></rss>'
        items=f.parse(rss,"https://example.org/rss")
        self.assertEqual(len(items),2);self.assertEqual(items[0]["source"],"Test");self.assertEqual(items[1]["publishedAt"],"")
        self.assertEqual(f.parse(b'<feed xmlns="http://www.w3.org/2005/Atom"><title>T</title><entry><title>C</title><link href="https://example.org/c"/><published>2026-12-14T00:00:00Z</published></entry></feed>',"https://example.org/feed")[0]["title"],"C")
        with self.assertRaises(ValueError):f.parse(b'<!DOCTYPE x><x/>',"https://example.org")
