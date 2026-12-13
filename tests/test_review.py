import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import review

class ReviewTest(unittest.TestCase):
    def test_cache_scope_and_invalidation(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db");u=s.bootstrap_personal()["id"];other=s.create("other","longpassword")["id"]
            t={"id":"session","title":"设计","updated":1000,"messages":[{"id":"a","role":"user","content":"简化设计"},{"id":"b","role":"assistant","content":"合并导航"}]}
            s.save(u,0,[t]);p={"sessions":[{"id":"session","updated":1000,"count":2}]}
            def fake(*args):
                yield {"type":"delta","text":'{"items":[{"id":0,"summary":"讨论简化设计，建议合并导航。"}]}'}
            with patch("backend.review.stream",side_effect=fake) as model:
                first=review.summaries(s,u,p,{"key":"x"},lambda:True)
                self.assertEqual(len(first["items"]),1)
                self.assertEqual(review.summaries(s,u,p,{"key":"x"},lambda:True),first)
                self.assertEqual(model.call_count,1)
                self.assertEqual(review.summaries(s,other,p,{"key":"x"},lambda:True),{"items":[]})
                t["messages"][1]["content"]="保留导航";s.save(u,1,[t])
                review.summaries(s,u,p,{"key":"x"},lambda:True);self.assertEqual(model.call_count,2)
                s.save(u,2,[])
                with s.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM review_summaries WHERE uid=?",(u,)).fetchone()[0],0)
