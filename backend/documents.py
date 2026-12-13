"""Extracted text attachments, scoped by account. Raw uploads are not retained."""
import base64,binascii,hashlib,json,re,subprocess,sys
from pathlib import PurePath
from .context import terms

MAX_FILE=4*1024*1024
MAX_TEXT=80000
MAX_TOTAL=8*1024*1024
ALLOWED={".txt",".md",".markdown",".csv",".json",".log",".pdf",".docx",".xlsx"}

def metadata(row):
    return {"id":row[0],"name":row[1],"size":row[2],"chars":len(row[3]),"truncated":bool(row[4])}

def extract(name,data):
    suffix=PurePath(name).suffix.lower()
    if suffix not in ALLOWED:raise ValueError("不支持此文件类型")
    if suffix in (".pdf",".docx",".xlsx"):
        if suffix==".pdf" and not data.startswith(b"%PDF-"):raise ValueError("无效 PDF")
        if suffix!=".pdf" and not data.startswith(b"PK\x03\x04"):raise ValueError("无效 Office 文件")
        try:
            result=subprocess.run([sys.executable,"-m","backend.pdf_extract"] if suffix==".pdf" else [sys.executable,"-m","backend.office_extract",suffix],input=data,capture_output=True,timeout=20)
            if result.returncode!=0:raise ValueError("文档无法读取或超过处理限制")
            value=json.loads(result.stdout)
            if "error" in value:raise ValueError(value["error"])
            return value["text"],value["truncated"]
        except subprocess.TimeoutExpired:raise ValueError("文档提取超时") from None
    try:text=data.decode("utf-8-sig")
    except UnicodeError:
        try:text=data.decode("gb18030")
        except UnicodeError:raise ValueError("不支持的文本编码") from None
    if "\x00" in text or not text.strip():raise ValueError("文件不是有效文本")
    return text[:MAX_TEXT],len(text)>MAX_TEXT

def save(store,uid,p):
    name=p.get("name");value=p.get("data")
    if not isinstance(name,str) or not 1<=len(name)<=150 or any(ord(c)<32 for c in name) or "/" in name or "\\" in name:raise ValueError("无效文件名")
    if not isinstance(value,str) or len(value)>MAX_FILE*4//3+8:raise ValueError("文件超过 4 MB")
    try:data=base64.b64decode(value,validate=True)
    except binascii.Error:raise ValueError("无效文件") from None
    if not data or len(data)>MAX_FILE:raise ValueError("文件超过 4 MB 或为空")
    mid=hashlib.sha256(name.encode()+b"\0"+data).hexdigest()
    row=get(store,uid,mid)
    if row:return metadata(row)
    text,truncated=extract(name,data)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT id,name,size,body,truncated FROM documents WHERE uid=? AND id=?",(uid,mid)).fetchone()
        if row:return metadata(row)
        count,total=c.execute("SELECT count(*),coalesce(sum(length(CAST(body AS BLOB))),0) FROM documents WHERE uid=?",(uid,)).fetchone()
        if count>=100 or total+len(text.encode())>MAX_TOTAL:raise ValueError("文件库已达容量上限")
        c.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)",(uid,mid,name,len(data),text,int(truncated)))
    return metadata((mid,name,len(data),text,int(truncated)))

def get(store,uid,mid):
    if not isinstance(mid,str) or not re.fullmatch(r"[a-f0-9]{64}",mid):return None
    with store.db() as c:return c.execute("SELECT id,name,size,body,truncated FROM documents WHERE uid=? AND id=?",(uid,mid)).fetchone()

def select(store,uid,messages,question):
    ids=list(dict.fromkeys(mid for m in reversed(messages) for mid in m.get("files",[])))
    # Always validate ownership of references before selecting content.
    rows=[]
    for mid in ids:
        row=get(store,uid,mid)
        if not row:raise ValueError("文件不存在或无权访问")
        rows.append(row)
    q=terms(question[:4000])
    chosen=rows[:4];result=[]
    budget=24000
    for i,row in enumerate(chosen):
        body=row[3];limit=budget//(len(chosen)-i)
        if len(body)<=limit:excerpt=body
        else:
            chunks=[(j,body[j:j+1800]) for j in range(0,len(body),1600)]
            ranked=sorted(chunks,key=lambda t:len(terms(t[1])&q),reverse=True)
            selected=sorted(ranked[:max(1,limit//1850)])
            excerpt="\n[…]\n".join(x[1] for x in selected)[:limit]
        budget-=len(excerpt)
        result.append({"name":row[1],"text":excerpt,"partial":bool(row[4]) or len(excerpt)<len(body)})
    return result,len(rows)-len(chosen)
