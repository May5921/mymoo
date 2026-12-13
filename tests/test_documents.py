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

    def test_office_documents(self):
        from docx import Document
        from openpyxl import Workbook
        import zipfile
        doc=Document();doc.add_heading("测试标题",1);doc.add_paragraph("文本正文")
        table=doc.add_table(rows=1,cols=2);table.cell(0,0).text="甲";table.cell(0,1).text="乙"
        out=io.BytesIO();doc.save(out)
        body,truncated=d.extract("test.docx",out.getvalue())
        self.assertIn("文本正文",body);self.assertIn("甲\t乙",body);self.assertFalse(truncated)
        wb=Workbook();wb.active.title="成绩";wb.active.append(["姓名","分数"]);wb.active.append(["小明",90])
        out=io.BytesIO();wb.save(out)
        body,truncated=d.extract("test.xlsx",out.getvalue())
        self.assertIn("成绩",body);self.assertIn("小明,90",body);self.assertFalse(truncated)
        with self.assertRaises(ValueError):d.extract("bad.docx",b"garbage")
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:z.writestr("bomb",b"x"*(33*1024*1024))
        with self.assertRaises(ValueError):d.extract("bomb.xlsx",out.getvalue())
