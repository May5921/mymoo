import base64,io,tempfile,unittest
from pathlib import Path
from pypdf import PdfWriter
from backend.storage import Store
from backend import documents as d

class DocumentTest(unittest.TestCase):
    def test_scope_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"test.db")
            a=store.create("alice","longpassword")["id"]
            b=store.create("bob","otherpassword")["id"]
            p={"name":"test.md","data":base64.b64encode("重要内容".encode()).decode()}
            m=d.save(store,a,p)
            self.assertEqual(d.save(store,a,p),m)
            self.assertIsNone(d.get(store,b,m["id"]))
            with self.assertRaises(ValueError):d.select(store,b,[{"files":[m["id"]]}],"内容")
            results,omitted=d.select(store,a,[{"files":[m["id"]]}],"内容")
            self.assertEqual(results[0]["text"],"重要内容")
            self.assertFalse(omitted)
            with self.assertRaises(ValueError):d.save(store,a,dict(p,name="bad.exe"))
    def test_pdf_blank(self):
        w=PdfWriter();w.add_blank_page(width=200,height=200);out=io.BytesIO();w.write(out)
        with self.assertRaises(ValueError):d.extract("blank.pdf",out.getvalue())
