import unittest
from datetime import datetime,timezone,timedelta
from collections import Counter
from backend import mio_quality as q

NOW=datetime(2026,12,14,tzinfo=timezone.utc)
def row(i,source="A",title=None,**extra):
    return {"key":str(i),"title":title or "生活故事 "+str(i),"source":source,"sourceUrl":"https://example.org/"+str(i),"category":"","publishedAt":"","summary":"",**extra}

class QualityTest(unittest.TestCase):
    def test_real_popularity_outranks_search_without_made_up_counts(self):
        a=row(1,marketRank=3,marketEvidence="来源热榜",marketPeriod="2026-12-14")
        b=row(2,searchProvider="Tavily",publishedAt="2026-12-14")
        self.assertEqual(q.evidence(a),"ranked")
        self.assertEqual(q.evidence(b),"unverified")
        self.assertGreater(q.rank(a,NOW),q.rank(b,NOW))
        self.assertNotIn("metricValue",a)
    def test_old_breaking_news_deprioritized_not_evergreen(self):
        extra={"sourceArchive":"https://example.org/archive","archiveCount":2,"marketPeriod":"2026-07-15"}
        old=row(1,title="刚刚：突发新闻",**extra)
        evergreen=row(2,title="生活中的科学原理",**extra)
        self.assertGreater(q.rank(evergreen,NOW),q.rank(old,NOW))
    def test_canonical_dedup(self):
        a=row(1,sourceUrl="https://www.bilibili.com/video/BV13RCCzqEUX?spm_id_from=foo")
        b=row(2,sourceUrl="https://m.bilibili.com/video/BV13RCCzqEUX")
        c=row(3,title="同一篇值得阅读的文章内容完整标题")
        d=row(4,title="同一篇值得阅读的文章内容完整标题！")
        self.assertEqual(len(q.dedup([a,b,c,d])),2)
    def test_diversity_with_available_alternatives(self):
        topics=["生活","美食","旅行","知识","文娱"]
        rows=[row(i,source=str(i%5),title="内容 "+str(i),category=topics[(i//5)%5],marketRank=i+1,marketEvidence="榜单") for i in range(50)]
        first=q.select(rows,lambda x:x["source"],NOW)[:20]
        self.assertEqual(len(first),20)
        self.assertLessEqual(max(Counter(x["source"] for x in first).values()),5)
        self.assertLessEqual(max(Counter(q.topic(x) for x in first).values()),5)
    def test_topic_book_and_specialist(self):
        self.assertEqual(q.topic(row(1,source="微信读书",title="一本书")),"阅读")
        self.assertLess(q.rank(row(2,source="GitHub",title="MCP SDK"),NOW),q.rank(row(3,title="生活技巧"),NOW))
