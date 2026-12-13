"""Account-scoped inventory and generated file archive."""
import hashlib,re,time

MAX_EXPORT_BYTES=24*1024*1024
MAX_EXPORTS=100

def listing(store,uid):
    with store.db() as c:
        files=c.execute("SELECT id,name,size,length(body),truncated FROM documents WHERE uid=? ORDER BY rowid DESC",(uid,)).fetchall()
        images=c.execute("SELECT id FROM images WHERE uid=? ORDER BY rowid DESC",(uid,)).fetchall()
        exports=c.execute("SELECT id,name,length(body),updated FROM exported_files WHERE uid=? ORDER BY updated DESC",(uid,)).fetchall()
    return {"files":[{"id":r[0],"name":r[1],"size":r[2],"chars":r[3],"truncated":bool(r[4])} for r in files],"images":[{"id":r[0]} for r in images],"exports":[dict(zip(("id","name","size","updated"),r)) for r in exports]}

def archive(store,uid,title,kind,mime,body):
    name=(re.sub(r'[\\/:*?"<>|\x00-\x1f]',"_",title.strip())[:140] or "may")+"."+kind
    mid=hashlib.sha256(name.encode()+b"\0"+body).hexdigest()
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM exported_files WHERE uid=? AND id=?",(uid,mid)).fetchone():return mid
        count,total=c.execute("SELECT count(*),coalesce(sum(length(body)),0) FROM exported_files WHERE uid=?",(uid,)).fetchone()
        if count>=MAX_EXPORTS or total+len(body)>MAX_EXPORT_BYTES:raise ValueError("生成文件库已满，未保存本次文件")
        c.execute("INSERT INTO exported_files VALUES(?,?,?,?,?,?)",(uid,mid,name,mime,body,int(time.time()*1000)))
    return mid

def get_export(store,uid,mid):
    if not isinstance(mid,str) or not re.fullmatch(r"[a-f0-9]{64}",mid):return None
    with store.db() as c:return c.execute("SELECT name,mime,body FROM exported_files WHERE uid=? AND id=?",(uid,mid)).fetchone()

def delete_export(store,uid,mid):
    if not isinstance(mid,str) or not re.fullmatch(r"[a-f0-9]{64}",mid):raise ValueError("无效文件 ID")
    with store.db() as c:
        if not c.execute("DELETE FROM exported_files WHERE uid=? AND id=?",(uid,mid)).rowcount:raise ValueError("文件不存在")
