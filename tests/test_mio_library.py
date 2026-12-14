import unittest,tempfile,json,time
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import mio_library as shelf,mio

class MioShelfTest(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.store=Store(Path(self.folder.name)/"db");self.uid=self.store.bootstrap_personal()["id"]
        self.item={"id":"test","title":"阅读测试","sourceUrl":"https://example.org/article","source":"Example","summary":"测试摘要","category":"生活","publishedAt":"","cover":"","readerBody":"not copied into shelf"}
        self.key=mio.item_key(self.item)
        with self.store.db() as c:c.execute("INSERT INTO mio_articles VALUES(?,?,?,?)",(self.uid,self.key,json.dumps(self.item),int(time.time()*1000)))
    def action(self,action,**kw):return shelf.change(self.store,self.uid,{"action":action,"key":self.key,**kw})
    def test_save_read_history_separation_and_restore(self):
        self.assertTrue(self.action("save")["later"])
        self.action("open")
        data=shelf.listing(self.store,self.uid)
        self.assertEqual(len(data["later"]),1);self.assertEqual(len(data["history"]),1)
        self.assertNotIn("readerBody",data["later"][0])
        self.action("clear_history")
        data=shelf.listing(self.store,self.uid)
        self.assertEqual(len(data["history"]),0);self.assertEqual(len(data["later"]),1)
        with self.store.db() as c:c.execute("DELETE FROM mio_articles WHERE uid=?",(self.uid,))
        shelf.listing(self.store,self.uid)
        self.assertEqual(mio.get_article(self.store,self.uid,self.key)["title"],self.item["title"])
        self.action("remove")
        self.assertEqual(shelf.listing(self.store,self.uid)["later"],[])
    def test_tracking_setting_and_account_isolation(self):
        self.action("settings",historyEnabled=False);self.action("open")
        self.assertFalse(shelf.listing(self.store,self.uid)["historyEnabled"])
        self.assertEqual(shelf.listing(self.store,self.uid)["history"],[])
        self.action("save");self.action("settings",historyEnabled=True);self.action("open")
        self.assertEqual(len(shelf.listing(self.store,self.uid)["history"]),1)
        self.assertEqual(shelf.listing(self.store,"other-user")["later"],[])
        with self.assertRaises(ValueError):shelf.change(self.store,"other-user",{"action":"save","key":self.key})
    def test_expiry_and_limits(self):
        self.action("save");self.action("open")
        with self.store.db() as c:c.execute("UPDATE mio_shelf SET opened=? WHERE uid=?",(int(time.time()*1000)-shelf.HISTORY_AGE-1,self.uid))
        data=shelf.listing(self.store,self.uid)
        self.assertEqual(data["history"],[]);self.assertEqual(len(data["later"]),1)
        with patch.object(shelf,"SAVE_LIMIT",0):
            self.action("remove")
            with self.assertRaises(ValueError):self.action("save")
    def test_invalid_requests_cannot_add_arbitrary_content(self):
        with self.assertRaises(ValueError):self.action("settings",historyEnabled="yes")
        with self.assertRaises(ValueError):shelf.change(self.store,self.uid,{"action":"save","key":"f"*64,"title":"fake","sourceUrl":"https://example.org"})

    def test_follow_source_uses_shared_cache_and_is_private(self):
        from backend import mio_market
        with self.store.db() as c:
            mio_market.tables(c)
            c.execute("INSERT INTO mio_market VALUES(?,?,?,?,?,?)",(self.key,json.dumps({**self.item,"key":self.key}),mio_market.source_group(self.item),0.5,100,100))
        result=self.action("follow")
        self.assertEqual(result["sources"][0]["source"],mio_market.source_group(self.item))
        self.assertEqual(len(shelf.following(self.store,self.uid)["items"]),1)
        self.assertEqual(shelf.following(self.store,"other-user")["items"],[])
        self.action("unfollow",source=result["sources"][0]["source"])
        self.assertEqual(shelf.following(self.store,self.uid)["items"],[])
