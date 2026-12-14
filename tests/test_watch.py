import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import watch,confirmations

class WatchTest(unittest.TestCase):
    def test_lifecycle_dedup_and_isolation(self):
        with tempfile.TemporaryDirectory() as d,patch("backend.watch.search.search_ready",return_value=True),patch("backend.watch.enabled",return_value=True):
            s=Store(Path(d)/"db");a=s.create("alice","longpassword")["id"];b=s.create("other","longpassword")["id"]
            p={"title":"开源","query":"公开开源项目","interval":"daily"}
            call={"type":"system.tool","name":"watch.create","args":p}
            pending=confirmations.propose(s,a,"system",call)
            self.assertEqual(watch.listing(s,a)["tasks"],[])
            receipt=confirmations.resolve(s,a,pending["token"],"confirm",None,lambda:True)
            mid=receipt["id"]
            self.assertEqual(watch.create(s,a,p),mid)
            self.assertEqual(watch.listing(s,b)["tasks"],[])
            now=watch.listing(s,a)["tasks"][0]["next_due"]
            item={"title":"文章","url":"https://example.org/a","snippet":"摘要","date":"","provider":"test"}
            with patch("backend.watch.search.web_search",return_value=[item]):
                self.assertTrue(watch.tick(s,now))
                self.assertTrue(watch.tick(s,now+86400))
            x=watch.listing(s,a)
            self.assertEqual(len(x["events"]),1);self.assertEqual(x["unread"],1)
            self.assertEqual(x["tasks"][0]["status"],"unchanged")
            watch.change(s,a,{"action":"read_all"})
            self.assertEqual(watch.listing(s,a)["unread"],0)
            with self.assertRaises(ValueError):watch.change(s,b,{"action":"pause","id":mid})
            watch.change(s,a,{"action":"pause","id":mid})
            self.assertFalse(watch.tick(s,now+172800))
            watch.change(s,a,{"action":"resume","id":mid})
            with patch("backend.watch.search.web_search",return_value=[]):watch.tick(s,now+172800)
            self.assertEqual(watch.listing(s,a)["tasks"][0]["status"],"unavailable")
            watch.change(s,a,{"action":"delete","id":mid})
            self.assertEqual(watch.listing(s,a)["events"],[])

    def test_reminder_once_no_search_and_isolation(self):
        from datetime import datetime,timezone
        import time
        with tempfile.TemporaryDirectory() as d,patch("backend.watch.enabled",return_value=True),patch("backend.watch.search.search_ready",return_value=False):
            s=Store(Path(d)/"db");a=s.create("alice","longpassword")["id"];b=s.create("other","longpassword")["id"]
            due=int(time.time())+600
            args={"title":"交报告","due":datetime.fromtimestamp(due,timezone.utc).isoformat()}
            p=confirmations.propose(s,a,"system",{"type":"system.tool","name":"watch.remind","args":args})
            mid=confirmations.resolve(s,a,p["token"],"confirm",None,lambda:True)["id"]
            self.assertEqual(watch.deliver_reminders(s,due-1),0)
            self.assertEqual(watch.deliver_reminders(s,due),1)
            self.assertEqual(watch.deliver_reminders(s,due+1),0)
            self.assertEqual(watch.listing(s,a)["events"][0]["kind"],"reminder")
            self.assertEqual(watch.listing(s,b)["unread"],0)
            self.assertEqual(watch.listing(s,a)["tasks"][0]["id"],mid)
            self.assertEqual(watch.listing(s,a)["tasks"][0]["status"],"delivered")
    def test_condition_requires_evidence_and_stops_once(self):
        with tempfile.TemporaryDirectory() as d,patch("backend.watch.enabled",return_value=True),patch("backend.watch.search.search_ready",return_value=True):
            s=Store(Path(d)/"db");a=s.create("alice","longpassword")["id"]
            args={"title":"版本发布","query":"公开软件版本","criterion":"正式发布新版本","interval":"daily"}
            watch.create(s,a,args)
            now=watch.listing(s,a)["tasks"][0]["next_due"]
            item={"title":"发布文章","url":"https://example.org/a","snippet":"摘要","date":"2026-12-14","provider":"test"}
            with patch("backend.watch.search.web_search",return_value=[item]),patch("backend.watch.evaluate",return_value=[]):
                watch.tick(s,now,row={},charge=lambda _:True)
            self.assertEqual(watch.listing(s,a)["unread"],0)
            with patch("backend.watch.search.web_search",return_value=[item]),patch("backend.watch.evaluate",return_value=[("id",item)]):
                watch.tick(s,now+86400,row={},charge=lambda _:True)
            x=watch.listing(s,a)
            self.assertEqual(x["events"][0]["kind"],"matched")
            self.assertEqual(x["tasks"][0]["active"],0)
            self.assertFalse(watch.tick(s,now+172800))
