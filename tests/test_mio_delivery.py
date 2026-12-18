import tempfile,unittest,threading,time,json
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import mio_public as p,mio_delivery as d,mio

class DeliveryTest(unittest.TestCase):
    def test_boards_return_without_waiting_and_publish_independently(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(Path(folder)/"db")
            slow=threading.Event();started=threading.Event()
            def read(spec):
                key,title,_=spec
                if key=="slow":started.set();slow.wait(5)
                return {"id":key,"title":title,"items":[p.item(title,"https://example.org/"+key,title)],"updated":int(time.time()),"status":"live"}
            with patch.object(p,"BOARD_SPECS",[("fast","Fast",""),("slow","Slow","")]),patch.object(p,"read_board",side_effect=read):
                try:
                    before=time.monotonic();p.boards(store,nonblocking=True)
                    self.assertLess(time.monotonic()-before,1)
                    self.assertTrue(started.wait(2))
                    deadline=time.monotonic()+2
                    while time.monotonic()<deadline:
                        rows=p.boards(store,nonblocking=True)
                        if rows[0]["items"]:break
                        time.sleep(.02)
                    self.assertTrue(rows[0]["items"]);self.assertEqual(rows[1]["status"],"loading")
                finally:
                    slow.set()
                    deadline=time.monotonic()+5
                    while p.LOCK.locked() and time.monotonic()<deadline:time.sleep(.02)
                self.assertTrue(p.boards(store,nonblocking=True)[1]["items"])
    def test_discovery_cache_scope_and_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(Path(folder)/"db");uid=store.bootstrap_personal()["id"]
            release=threading.Event();started=threading.Event()
            mio.set_preferences(store,uid,{"brief":"Python"})
            item={"id":"a","key":"a"*64,"title":"Python A","summary":"text","sourceUrl":"https://example.org/a","category":"AI"}
            def result(*args,**kwargs):
                started.set();release.wait(5)
                return {"items":[item],"total":1,"selection":"source"}
            with patch.dict("os.environ",{"MAY_MIO_MARKET":"0"}),patch.object(mio,"personalized",side_effect=result):
                try:
                    before=time.monotonic();first=d.load(store,uid,"discover",1)
                    self.assertLess(time.monotonic()-before,1)
                    self.assertTrue(first["updating"]);self.assertTrue(started.wait(2))
                finally:
                    release.set()
                    deadline=time.monotonic()+5
                    while d.ACTIVE and time.monotonic()<deadline:time.sleep(.02)
                self.assertEqual(d.load(store,uid,"discover",1)["items"][0]["title"],"Python A")
                with self.assertRaises(ValueError):d.load(store,uid,"today",0)
