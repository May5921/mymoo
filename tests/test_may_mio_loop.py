import unittest,tempfile,json,time
from pathlib import Path
from backend.storage import Store
from backend import mio,records
from unittest.mock import patch
from backend import system_tools

class MayMioLoop(unittest.TestCase):
    def test_read_and_save(self):
        key="a"*64
        article={"key":key,"title":"Research","summary":"Summary","source":"Last30days","sourceUrl":"https://example.org/a","evidenceUrls":["https://example.org/b"],"readerMode":"may_research","readerBody":"Full analysis"}
        read={"type":"system.tool","name":"mio.article","args":{"key":key}}
        save={"type":"system.tool","name":"mio.save","args":{"key":key}}
        with patch.object(system_tools.mio,"get_article",return_value=article) as get, patch.object(system_tools.records,"save",return_value=({"id":"note1","title":"Research"},True)) as write:
            data,_=system_tools.execute(None,"user1",read,"UTC",None,None,{})
            self.assertEqual(data["researchBody"],"Full analysis")
            get.assert_called_with(None,"user1",key)
            with self.assertRaises(ValueError):
                system_tools.execute(None,"user1",save,"UTC",None,None,{})
            write.assert_not_called()
            data,_=system_tools.execute(None,"user1",save,"UTC",None,None,{},allow_write=True)
            self.assertEqual(data["id"],"note1")
            self.assertIn("Full analysis",write.call_args.args[2]["body"])
            self.assertIn("https://example.org/b",write.call_args.args[2]["body"])

    def test_direct_and_agent_save_share_one_record_and_full_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"test.sqlite");uid=store.create("alice","longpassword")["id"];other=store.create("bob","otherpassword")["id"]
            key="a"*64;article={"key":key,"title":"Research","summary":"Summary","source":"Last30days","sourceUrl":"https://example.org/a","evidenceUrls":["https://example.org/b"],"readerMode":"may_research","readerBody":"Full analysis"}
            with store.db() as c:c.execute("INSERT INTO mio_articles VALUES(?,?,?,?)",(uid,key,json.dumps(article),int(time.time()*1000)))
            direct,created=mio.save_to_memo(store,uid,key);self.assertTrue(created)
            data,_=system_tools.execute(store,uid,{"type":"system.tool","name":"mio.save","args":{"key":key}},"UTC",None,None,{},allow_write=True)
            self.assertEqual(data["id"],direct["id"]);self.assertFalse(data["created"])
            self.assertEqual(len(records.listing(store,uid)),1)
            self.assertIn("Full analysis",direct["body"]);self.assertIn("https://example.org/b",direct["body"])
            with self.assertRaises(ValueError):mio.save_to_memo(store,other,key)

    def test_plan(self):
        key="b"*64
        call={"type":"system.tool","name":"mio.plan","args":{"key":key,"title":"Evaluate research"}}
        article={"title":"Research","sourceUrl":"https://example.org/a"}
        with patch.object(system_tools.mio,"get_article",return_value=article), patch.object(system_tools.records,"save",return_value=({"id":"task1","title":"Evaluate research"},True)) as write:
            with self.assertRaises(ValueError):
                system_tools.execute(None,"user1",call,"UTC",None,None,{})
            write.assert_not_called()
            data,_=system_tools.execute(None,"user1",call,"UTC",None,None,{},allow_write=True)
            self.assertEqual(data["id"],"task1")
            self.assertEqual(write.call_args.args[2]["kind"],"task")
            self.assertIn(article["sourceUrl"],write.call_args.args[2]["body"])

if __name__=="__main__":
    unittest.main()
