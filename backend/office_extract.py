"""Bounded Office text extraction in a subprocess, no macros or external links."""
import csv,io,json,sys,zipfile
MAX_TEXT=80000
MAX_UNCOMPRESSED=32*1024*1024
def inspect(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        if len(infos)>1000 or sum(x.file_size for x in infos)>MAX_UNCOMPRESSED:
            raise ValueError("Office 文件解压后过大")
        if any(x.flag_bits&1 for x in infos):raise ValueError("不支持加密文档")
class Collector:
    def __init__(self):self.parts=[];self.size=0;self.truncated=False
    def append(self,value):
        if self.size>=MAX_TEXT:self.truncated=True;return False
        value=str(value)+"\n";room=MAX_TEXT-self.size
        self.parts.append(value[:room]);self.size+=min(room,len(value))
        if len(value)>room:self.truncated=True;return False
        return True
    def result(self):
        text="".join(self.parts)
        if not text.strip():raise ValueError("文档没有可提取文本")
        return text,self.truncated
def extract(data,suffix):
    inspect(data);out=Collector()
    if suffix==".docx":
        from docx import Document
        doc=Document(io.BytesIO(data))
        for block in doc.iter_inner_content():
            if hasattr(block,"text"):
                if not out.append(block.text):break
            elif hasattr(block,"rows"):
                for row in block.rows:
                    if not out.append("\t".join(c.text for c in row.cells)):break
            if out.truncated:break
    elif suffix==".xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
        try:
            for sheet in wb.worksheets[:20]:
                if not out.append("[工作表："+sheet.title+"]"):break
                if (sheet.max_row or 0)>2000 or (sheet.max_column or 0)>80:out.truncated=True
                for row in sheet.iter_rows(max_row=min(sheet.max_row or 2000,2000),max_col=min(sheet.max_column or 80,80),values_only=True):
                    if not any(v is not None for v in row):continue
                    line=io.StringIO()
                    csv.writer(line,lineterminator="").writerow(["" if v is None else str(v)[:4000] for v in row])
                    if not out.append(line.getvalue()):break
                if out.size>=MAX_TEXT:break
            if len(wb.worksheets)>20:out.truncated=True
        finally:wb.close()
    else:raise ValueError("不支持文档类型")
    return out.result()
def main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(12,15))
    except ImportError:pass
    try:
        data=sys.stdin.buffer.read(4*1024*1024+1)
        if len(data)>4*1024*1024:raise ValueError("文件过大")
        text,truncated=extract(data,sys.argv[1])
        print(json.dumps({"text":text,"truncated":truncated},ensure_ascii=False))
    except ValueError as e:print(json.dumps({"error":str(e)[:200]},ensure_ascii=False))
    except Exception:print(json.dumps({"error":"Office 文件无法读取"},ensure_ascii=False))
if __name__=="__main__":main()
