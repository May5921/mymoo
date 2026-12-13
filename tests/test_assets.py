import tempfile,unittest
from pathlib import Path
from backend.storage import Store
from backend import assets

class AssetTests(unittest.TestCase):
    def test_inventory_and_export_scope(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db")
            u=s.create("alice","longpassword")["id"]
            v=s.create("bob","otherpassword")["id"]
            with s.db() as c:
                c.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)",(u,"a"*64,"note.txt",5,"hello",0))
                c.execute("INSERT INTO images VALUES(?,?,?,?)",(u,"b"*64,"image/jpeg",b"image"))
            mid=assets.archive(s,u,"报告","pdf","application/pdf",b"pdf")
            self.assertEqual(assets.archive(s,u,"报告","pdf","application/pdf",b"pdf"),mid)
            a=assets.listing(s,u)
            self.assertEqual(a["files"][0]["name"],"note.txt")
            self.assertEqual(a["images"][0]["id"],"b"*64)
            self.assertEqual(a["exports"][0]["name"],"报告.pdf")
            self.assertEqual(len(a["exports"]),1)
            self.assertEqual(assets.get_export(s,u,mid)[2],b"pdf")
            self.assertIsNone(assets.get_export(s,v,mid))
            self.assertEqual(assets.listing(s,v),{"files":[],"images":[],"exports":[]})
            with self.assertRaises(ValueError):assets.delete_export(s,v,mid)
            assets.delete_export(s,u,mid)
            self.assertIsNone(assets.get_export(s,u,mid))
