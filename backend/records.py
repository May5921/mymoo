"""Memo-inspired personal records, separate from chat history and work artifacts."""
import secrets, time, re
from datetime import date,timedelta
import calendar,json
from .storage import Conflict

FIELDS=("id","kind","title","body","date","time","end_time","done","origin","revision","updated")
SELECT="SELECT id,kind,title,body,day,start_time,end_time,done,origin,rev,updated FROM personal_records"
def row(r):
    result=dict(zip(FIELDS,r));result["done"]=bool(result["done"]);return result
def metadata_table(c):
    c.execute("CREATE TABLE IF NOT EXISTS record_repeat(uid TEXT NOT NULL,id TEXT NOT NULL,rule TEXT NOT NULL,anchor INTEGER NOT NULL,PRIMARY KEY(uid,id))")
    c.execute("CREATE TABLE IF NOT EXISTS record_completions(uid TEXT NOT NULL,id TEXT NOT NULL,due TEXT NOT NULL,completed TEXT NOT NULL,title TEXT NOT NULL,PRIMARY KEY(uid,id,due))")
    c.execute("CREATE TABLE IF NOT EXISTS record_versions(uid TEXT NOT NULL,id TEXT NOT NULL,rev INTEGER NOT NULL,body TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(uid,id,rev))")
    c.execute("CREATE INDEX IF NOT EXISTS record_versions_recent ON record_versions(uid,updated DESC)")
    c.execute("CREATE TABLE IF NOT EXISTS record_metadata(uid TEXT NOT NULL,id TEXT NOT NULL,pinned INTEGER NOT NULL DEFAULT 0,tags TEXT NOT NULL DEFAULT '[]',PRIMARY KEY(uid,id))")
    c.execute("CREATE TABLE IF NOT EXISTS record_authors(uid TEXT NOT NULL,id TEXT NOT NULL,author TEXT NOT NULL,PRIMARY KEY(uid,id))")
def metadata(c,uid):
    import json
    metadata_table(c)
    out={mid:{"pinned":bool(pin),"tags":json.loads(tags)} for mid,pin,tags in c.execute("SELECT id,pinned,tags FROM record_metadata WHERE uid=?",(uid,))}
    for mid,rule in c.execute("SELECT id,rule FROM record_repeat WHERE uid=?",(uid,)):out.setdefault(mid,{})["repeat"]=rule
    for mid,author in c.execute("SELECT id,author FROM record_authors WHERE uid=?",(uid,)):out.setdefault(mid,{})["author"]=author
    return out
def enrich(c,uid,result):
    return {**result,**metadata(c,uid).get(result["id"],{})}
def listing(store,uid):
    with store.db() as c:
        meta=metadata(c,uid)
        return [{**row(r),**meta.get(r[0],{})} for r in c.execute(SELECT+" WHERE uid=? ORDER BY updated DESC,id DESC",(uid,))]
def validate_metadata(p):
    pin=p.get("pinned",None);tags=p.get("tags",None)
    if "pinned" in p and type(pin) is not bool:raise ValueError("无效置顶状态")
    if "tags" in p:
        if not isinstance(tags,list) or len(tags)>8 or any(not isinstance(t,str) or not t.strip() or len(t.strip())>24 for t in tags):raise ValueError("最多8个标签，每个不超过24字")
        tags=list(dict.fromkeys(t.strip() for t in tags))
    return pin,tags
def validate(p):
    kind=p.get("kind")
    if kind not in ("note","task","event","diary"):raise ValueError("无效记录类型")
    title,body=p.get("title",""),p.get("body","")
    if not isinstance(title,str) or len(title)>160 or not isinstance(body,str) or len(body.encode())>512*1024:raise ValueError("标题或正文超出限制")
    if kind in ("note","diary"):
        if kind=="note" and not body.strip():raise ValueError("笔记不能为空")
        if kind=="diary":
            if not title.strip() and not body.strip():raise ValueError("日记不能为空")
            if not body.strip():body=title.strip()
            if not title.strip():title=body.strip().splitlines()[0]
        title=(title.strip() or body.strip().splitlines()[0])[:160]
    elif not title.strip():raise ValueError("请填写事项标题")
    day,start,end=p.get("date",""),p.get("time",""),p.get("end_time","")
    if not all(isinstance(x,str) for x in (day,start,end)):raise ValueError("无效日期或时间")
    if day:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day):raise ValueError("无效日期")
        date.fromisoformat(day)
    for t in (start,end):
        if t and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",t):raise ValueError("无效时间")
    if kind=="event" and not day:raise ValueError("日程需要日期")
    if kind=="diary" and not day:raise ValueError("日记需要日期")
    if kind=="diary" and (start or end):raise ValueError("日记不需要时间")
    if start and not day or end and (not start or end<=start):raise ValueError("时间范围无效")
    if kind=="note" and (day or start or end):raise ValueError("笔记不需要日期")
    done=p.get("done",False)
    if type(done) is not bool or (kind!="task" and done):raise ValueError("无效完成状态")
    origin=p.get("origin","手动")
    if origin not in ("手动","对话","导入","自动"):raise ValueError("无效来源")
    return kind,title.strip(),body,day,start,end,int(done),origin
def receipt(store,uid,token):
    if not isinstance(token,str) or not 1<=len(token)<=220:raise ValueError("无效操作编号")
    with store.db() as c:
        hit=c.execute("SELECT record_id FROM record_receipts WHERE uid=? AND token=?",(uid,token)).fetchone()
        return {"saved":bool(hit),"id":hit[0] if hit else None}
def archive_version(c,uid,old):
    if old["kind"]!="note":return
    metadata_table(c)
    c.execute("INSERT OR IGNORE INTO record_versions VALUES(?,?,?,?,?)",(uid,old["id"],old["revision"],json.dumps(old,ensure_ascii=False),old["updated"]))
    c.execute("DELETE FROM record_versions WHERE uid=? AND id=? AND rev NOT IN (SELECT rev FROM record_versions WHERE uid=? AND id=? ORDER BY rev DESC LIMIT 10)",(uid,old["id"],uid,old["id"]))
    # Bound total old note content to 2 MiB per account.
    total=0
    for mid,rev,size in c.execute("SELECT id,rev,length(CAST(body AS BLOB)) FROM record_versions WHERE uid=? ORDER BY updated DESC,rev DESC",(uid,)).fetchall():
        total+=size
        if total>2*1024*1024:c.execute("DELETE FROM record_versions WHERE uid=? AND id=? AND rev=?",(uid,mid,rev))
def versions(store,uid,mid):
    with store.db() as c:
        metadata_table(c)
        if not c.execute("SELECT 1 FROM personal_records WHERE uid=? AND id=? AND kind='note'",(uid,mid)).fetchone():raise ValueError("笔记不存在")
        rows=c.execute("SELECT body FROM record_versions WHERE uid=? AND id=? ORDER BY rev DESC",(uid,mid))
        return {"items":[json.loads(body) for body, in rows]}
def completions(store,uid):
    with store.db() as c:
        metadata_table(c)
        return {"items":[{"id":mid,"due":due,"date":day,"title":title} for mid,due,day,title in c.execute("SELECT id,due,completed,title FROM record_completions WHERE uid=? ORDER BY completed DESC,due DESC LIMIT 300",(uid,))]}
def next_due(due,completed,rule,anchor):
    # Completing an overdue task does not create a pile of missed occurrences.
    threshold=max(due,completed)
    if rule=="daily":return threshold+timedelta(days=1)
    if rule=="weekly":return due+timedelta(days=7*((threshold-due).days//7+1))
    year,month=threshold.year,threshold.month
    candidate=date(year,month,min(anchor,calendar.monthrange(year,month)[1]))
    if candidate<=threshold:
        year,month=(year+1,1) if month==12 else (year,month+1)
        candidate=date(year,month,min(anchor,calendar.monthrange(year,month)[1]))
    return candidate
def completion_eligible(record,done,completed):
    """One policy for the UI, confirmed tools and the canonical mutation."""
    if record["kind"]!="task":raise ValueError("日程和其他记录没有完成状态")
    if type(done) is not bool:raise ValueError("无效完成状态")
    if record.get("repeat"):
        if not done:raise ValueError("重复计划不能取消已记录的发生次数")
        if record["done"]:raise ValueError("不是待完成的计划")
        if date.fromisoformat(record["date"])>completed:raise ValueError("还未到计划日期")


def complete(store,uid,p):
    mid,rev,stamp=p.get("id"),p.get("revision"),p.get("date")
    done=p.get("done",True)
    if not isinstance(mid,str) or type(rev) is not int or type(done) is not bool:raise ValueError("无效完成请求")
    if not isinstance(stamp,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",stamp):raise ValueError("无效完成日期")
    completed=date.fromisoformat(stamp)
    if abs((completed-date.today()).days)>2:raise ValueError("完成日期与当前日期不符")
    with store.db() as c:
        metadata_table(c);c.execute("BEGIN IMMEDIATE")
        old=c.execute(SELECT+" WHERE uid=? AND id=?",(uid,mid)).fetchone()
        if not old:raise Conflict("记录不存在")
        old=enrich(c,uid,row(old))
        if old["revision"]!=rev:raise Conflict("记录已更改，请重新读取")
        completion_eligible(old,done,completed)
        schedule=c.execute("SELECT rule,anchor FROM record_repeat WHERE uid=? AND id=?",(uid,mid)).fetchone()
        if not schedule:
            # Never reconstruct the full record from a list or summary payload.
            # An already-correct state is idempotent and does not bump the revision.
            if old["done"]==done:return old
            c.execute("UPDATE personal_records SET done=?,rev=rev+1,updated=? WHERE uid=? AND id=?",(int(done),int(time.time()*1000),uid,mid))
        else:
            due=date.fromisoformat(old["date"]);nxt=next_due(due,completed,*schedule)
            c.execute("INSERT OR IGNORE INTO record_completions VALUES(?,?,?,?,?)",(uid,mid,due.isoformat(),stamp,old["title"]))
            c.execute("UPDATE personal_records SET day=?,rev=rev+1,updated=? WHERE uid=? AND id=?",(nxt.isoformat(),int(time.time()*1000),uid,mid))
            c.execute("DELETE FROM record_completions WHERE uid=? AND rowid NOT IN (SELECT rowid FROM record_completions WHERE uid=? ORDER BY completed DESC,due DESC LIMIT 300)",(uid,uid))
        return enrich(c,uid,row(c.execute(SELECT+" WHERE uid=? AND id=?",(uid,mid)).fetchone()))

def save(store,uid,p,*,with_created=False):
    import json
    values=validate(p);pin,tags=validate_metadata(p);mid=p.get("id");rev=p.get("revision");now=int(time.time()*1000)
    rule=p.get("repeat")
    if "repeat" in p and (rule not in ("","daily","weekly","monthly") or (rule and (values[0]!="task" or not values[3] or values[6]))):raise ValueError("重复待办需要日期且未完成")
    token=p.get("operation")
    if token is not None and (not isinstance(token,str) or not 1<=len(token)<=220):raise ValueError("无效操作编号")
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if token:
            hit=c.execute("SELECT record_id FROM record_receipts WHERE uid=? AND token=?",(uid,token)).fetchone()
            if hit:
                existing=c.execute(SELECT+" WHERE uid=? AND id=?",(uid,hit[0])).fetchone()
                if not existing:raise Conflict("此操作已经保存过，但对应记录已删除")
                result=enrich(c,uid,row(existing))
                return (result,False) if with_created else result
            if c.execute("SELECT count(*) FROM record_receipts WHERE uid=?",(uid,)).fetchone()[0]>=5000:raise ValueError("操作记录已达上限")
        created=mid is None
        if mid is None:
            if c.execute("SELECT count(*) FROM personal_records WHERE uid=?",(uid,)).fetchone()[0]>=300:raise ValueError("记录已达 300 项上限")
            mid=secrets.token_hex(16);rev=0;old_size=0
        else:
            if not isinstance(mid,str) or type(rev) is not int:raise ValueError("无效记录版本")
            old=c.execute("SELECT rev,kind,length(CAST(body AS BLOB)) FROM personal_records WHERE uid=? AND id=?",(uid,mid)).fetchone()
            if not old or old[0]!=rev:raise Conflict("记录已更改，请重新读取")
            if old[1]!=values[0]:raise ValueError("不能更改记录类型")
            old_size=old[2];rev+=1
            prior=enrich(c,uid,row(c.execute(SELECT+" WHERE uid=? AND id=?",(uid,mid)).fetchone()))
            if prior["kind"]=="note" and (prior["title"]!=values[1] or prior["body"]!=values[2]):archive_version(c,uid,prior)
            if prior.get("repeat") and rule is None and (not values[3] or values[6]):raise ValueError("请先关闭重复设置")
        total=c.execute("SELECT coalesce(sum(length(CAST(body AS BLOB))),0) FROM personal_records WHERE uid=?",(uid,)).fetchone()[0]
        if total-old_size+len(values[2].encode())>8*1024*1024:raise ValueError("记录存储空间已满")
        c.execute("INSERT INTO personal_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(uid,id) DO UPDATE SET title=excluded.title,body=excluded.body,day=excluded.day,start_time=excluded.start_time,end_time=excluded.end_time,done=excluded.done,origin=excluded.origin,rev=excluded.rev,updated=excluded.updated",(uid,mid,*values,rev,now))
        if token:c.execute("INSERT INTO record_receipts VALUES(?,?,?)",(uid,token,mid))
        if pin is not None or tags is not None:
            metadata_table(c)
            previous=c.execute("SELECT pinned,tags FROM record_metadata WHERE uid=? AND id=?",(uid,mid)).fetchone()
            c.execute("INSERT OR REPLACE INTO record_metadata VALUES(?,?,?,?)",(uid,mid,int(pin) if pin is not None else (previous[0] if previous else 0),json.dumps(tags,ensure_ascii=False) if tags is not None else (previous[1] if previous else "[]")))
        if rule is not None:
            metadata_table(c)
            if not rule:c.execute("DELETE FROM record_repeat WHERE uid=? AND id=?",(uid,mid))
            elif created or prior.get("repeat")!=rule or prior["date"]!=values[3]:c.execute("INSERT OR REPLACE INTO record_repeat VALUES(?,?,?,?)",(uid,mid,rule,date.fromisoformat(values[3]).day))
        result=enrich(c,uid,row(c.execute(SELECT+" WHERE uid=? AND id=?",(uid,mid)).fetchone()))
        return (result,created) if with_created else result
def delete(store,uid,p):
    mid,rev=p.get("id"),p.get("revision")
    if not isinstance(mid,str) or type(rev) is not int:raise ValueError("无效记录版本")
    with store.db() as c:
        if not c.execute("DELETE FROM personal_records WHERE uid=? AND id=? AND rev=?",(uid,mid,rev)).rowcount:raise Conflict("记录已更改或不存在")
        metadata_table(c);c.execute("DELETE FROM record_metadata WHERE uid=? AND id=?",(uid,mid))
        for table in ("record_repeat","record_versions","record_completions","record_authors"):c.execute("DELETE FROM "+table+" WHERE uid=? AND id=?",(uid,mid))

def get(store,uid,mid):
    with store.db() as c:
        hit=c.execute(SELECT+" WHERE uid=? AND id=?",(uid,mid)).fetchone()
        return enrich(c,uid,row(hit)) if hit else None
