"""Personal work products, independent of chat history, with optimistic versions."""
import secrets,time
from .storage import Conflict

MAX_BODY=100000
MAX_ITEMS=100
MAX_BYTES=8*1024*1024

def validate(p):
    title,body,language=(p.get(k) for k in ("title","body","language"))
    if not isinstance(title,str) or not 1<=len(title.strip())<=150:raise ValueError("标题须为 1–150 字符")
    if not isinstance(body,str) or len(body)>MAX_BODY:raise ValueError("内容超过 100000 字符")
    if language not in ("markdown","text","python","javascript","typescript","html","css","json","sql","shell"):raise ValueError("不支持的文档类型")
    return title.strip(),body,language

def listing(store,uid):
    with store.db() as c:
        rows=c.execute("SELECT id,title,language,rev,updated FROM artifacts WHERE uid=? ORDER BY updated DESC,id DESC",(uid,)).fetchall()
    return [{"id":r[0],"title":r[1],"language":r[2],"revision":r[3],"updated":r[4]} for r in rows]

def get(store,uid,mid):
    if not isinstance(mid,str) or len(mid)>80:return None
    with store.db() as c:
        row=c.execute("SELECT id,title,body,language,rev,updated FROM artifacts WHERE uid=? AND id=?",(uid,mid)).fetchone()
    return dict(zip(("id","title","body","language","revision","updated"),row)) if row else None

def save(store,uid,p):
    title,body,language=validate(p)
    mid=p.get("id");revision=p.get("revision");now=int(time.time()*1000)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        count,total=c.execute("SELECT count(*),coalesce(sum(length(CAST(body AS BLOB))),0) FROM artifacts WHERE uid=?",(uid,)).fetchone()
        if mid is None:
            if count>=MAX_ITEMS:raise ValueError("工作区最多保存 100 项")
            if total+len(body.encode())>MAX_BYTES:raise ValueError("工作区存储已满")
            mid=secrets.token_hex(16);rev=0
            c.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)",(uid,mid,title,body,language,rev,now))
        else:
            if not isinstance(mid,str) or type(revision) is not int:raise ValueError("无效文档版本")
            row=c.execute("SELECT rev,length(CAST(body AS BLOB)) FROM artifacts WHERE uid=? AND id=?",(uid,mid)).fetchone()
            if not row:raise ValueError("文档不存在")
            if row[0]!=revision:raise Conflict("文档已在其他设备更新，先复制或下载本地修改，再重新打开")
            if total-row[1]+len(body.encode())>MAX_BYTES:raise ValueError("工作区存储已满")
            rev=revision+1
            c.execute("UPDATE artifacts SET title=?,body=?,language=?,rev=?,updated=? WHERE uid=? AND id=?",(title,body,language,rev,now,uid,mid))
    return {"id":mid,"title":title,"body":body,"language":language,"revision":rev,"updated":now}

def delete(store,uid,p):
    mid,rev=p.get("id"),p.get("revision")
    if not isinstance(mid,str) or type(rev) is not int:raise ValueError("无效文档版本")
    with store.db() as c:
        if not c.execute("DELETE FROM artifacts WHERE uid=? AND id=? AND rev=?",(uid,mid,rev)).rowcount:raise Conflict("文档已更改或不存在，请重新加载")
