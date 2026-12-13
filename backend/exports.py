"""Generate conventional documents from explicit user content; no code execution."""
import io,csv,re,textwrap
from xml.sax.saxutils import escape

def generate(p):
    title,body,kind=(p.get(k) for k in ("title","body","kind"))
    if not isinstance(title,str) or not 1<=len(title.strip())<=150 or not isinstance(body,str) or len(body)>100000:raise ValueError("无效文档或内容过长")
    out=io.BytesIO()
    if kind=="docx":
        from docx import Document
        doc=Document();doc.add_heading(title,0)
        for line in body.splitlines()[:5000]:
            m=re.match(r"^(#{1,6})\s+(.+)",line)
            if m:doc.add_heading(m[2],min(6,len(m[1])))
            else:doc.add_paragraph(line)
        doc.save(out);mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif kind=="xlsx":
        from openpyxl import Workbook
        wb=Workbook();ws=wb.active;ws.title="数据"
        for i,row in enumerate(csv.reader(io.StringIO(body))):
            if i>=5000 or len(row)>100:raise ValueError("CSV 最大 5000 行、100 列")
            for j,val in enumerate(row):
                cell=ws.cell(i+1,j+1)
                # Explicit text prevents Excel formula execution.
                cell.value=val[:32767];cell.data_type="s"
        wb.save(out);mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif kind=="pdf":
        from reportlab.pdfgen import canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.lib.pagesizes import A4
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        c=canvas.Canvas(out,pagesize=A4);c.setTitle(title);w,h=A4;y=h-50
        c.setFont("STSong-Light",16);c.drawString(42,y,title[:34]);y-=30
        c.setFont("STSong-Light",11)
        for raw in body.splitlines():
            for line in textwrap.wrap(raw,width=42,replace_whitespace=False,drop_whitespace=False) or [""]:
                if y<45:c.showPage();c.setFont("STSong-Light",11);y=h-45
                c.drawString(42,y,line);y-=17
        c.save();mime="application/pdf"
    else:raise ValueError("未知导出格式")
    return mime,out.getvalue()
