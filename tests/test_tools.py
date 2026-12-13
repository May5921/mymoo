import unittest,io
from unittest.mock import patch
from backend import research,analytics,exports
class ToolsTest(unittest.TestCase):
    def test_urls(self):
        self.assertIsNone(research.public_url("http://127.0.0.1/admin"))
        self.assertIsNone(research.public_url("http://my-server.ts.net/"))
        self.assertIsNone(research.public_url("https://example.com/?token=abc"))
        self.assertEqual(research.links("Read https://example.com/hello."),["https://example.com/hello"])
        self.assertEqual(research.run({},"不要联网 https://example.com/","research",lambda:True,lambda e:None),[])
    def test_merge_and_stats(self):
        a={"url":"https://example.com/","title":"Example","snippet":"x"}
        self.assertEqual(research.merge([a],[dict(a,text="full",provider="extract")])[0]["text"],"full")
        p=analytics.profile("x,y\n1,2\n3,\n")
        self.assertEqual(p["columns"][0]["mean"],2)
        self.assertEqual(p["columns"][1]["missing"],1)
    def test_exports(self):
        from openpyxl import load_workbook
        from docx import Document
        mime,data=exports.generate({"title":"Test","body":"# Hello\n中文","kind":"docx"})
        self.assertEqual(Document(io.BytesIO(data)).paragraphs[1].text,"Hello")
        mime,data=exports.generate({"title":"Test","body":"name,value\n=1+1,2","kind":"xlsx"})
        ws=load_workbook(io.BytesIO(data)).active
        self.assertEqual(ws["A2"].data_type,"s")
        mime,data=exports.generate({"title":"Test","body":"中文","kind":"pdf"})
        self.assertTrue(data.startswith(b"%PDF"))
