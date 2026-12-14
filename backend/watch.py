"""Account-scoped scheduled public-source monitoring. Never executes source instructions."""
import hashlib,json,logging,os,re,secrets,threading,time
from urllib.parse import urlsplit
from . import search

INTERVALS={"6h":21600,"daily":86400,"weekly":604800}
MAX_ACTIVE=20
LOCK=threading.Lock()

def enabled():
    return os.getenv("MAY_WATCH_WORKER","1")=="1"

def validate(p):
    title,query,interval=(p.get(k) for k in ("title","query","interval"))
    if not isinstance(title,str) or not 1<=len(title.strip())<=100:raise ValueError("关注名称无效")
    if not isinstance(query,str) or not 1<=len(query.strip())<=200 or re.search(r"@|https?://|\\d{7,}|(?:密码|密钥|身份证|手机号|password|api.key)",query,re.I):raise ValueError("检索词只能包含公开主题，不含私人资料")
    if interval not in INTERVALS:raise ValueError("无效检查频率")
    return {"title":title.strip(),"query":query.strip(),"interval":interval}

def create(store,uid,p):
    p=validate(p)
    if not enabled() or not search.search_ready():raise ValueError("持续关注尚未配置搜索服务")
    now=int(time.time())
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT id FROM watch_tasks WHERE uid=? AND query=? AND interval=? AND active=1",(uid,p["query"],p["interval"])).fetchone()
        if old:return old[0]
        if c.execute("SELECT count(*) FROM watch_tasks WHERE uid=? AND active=1",(uid,)).fetchone()[0]>=MAX_ACTIVE:raise ValueError("最多同时运行20个持续关注，可暂停旧任务")
        mid=secrets.token_hex(16)
        c.execute("INSERT INTO watch_tasks(uid,id,title,query,interval,active,next_due) VALUES(?,?,?,?,?,1,?)",(uid,mid,p["title"],p["query"],p["interval"],now))
        return mid

def listing(store,uid):
    with store.db() as c:
        tasks=[dict(zip(("id","title","query","interval","active","next_due","last_checked","status","revision"),r)) for r in c.execute("SELECT id,title,query,interval,active,next_due,last_checked,status,rev FROM watch_tasks WHERE uid=? ORDER BY active DESC,next_due,id",(uid,))]
        events=[{"id":i,"task_id":tid,"created":created,"kind":kind,"items":json.loads(body),"read":bool(read)} for i,tid,created,kind,body,read in c.execute("SELECT id,task_id,created,kind,body,read FROM watch_events WHERE uid=? ORDER BY created DESC,rowid DESC LIMIT 100",(uid,))]
        unread=c.execute("SELECT count(*) FROM watch_events WHERE uid=? AND read=0",(uid,)).fetchone()[0]
    return {"tasks":tasks,"events":events,"unread":unread,"available":enabled() and search.search_ready()}

def change(store,uid,p):
    mid,action=p.get("id"),p.get("action")
    if action not in ("pause","resume","delete","read","read_all"):raise ValueError("无效操作")
    if action!="read_all" and (not isinstance(mid,str) or not re.fullmatch(r"[a-f0-9]{32}",mid)):raise ValueError("无效编号")
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if action=="read_all":c.execute("UPDATE watch_events SET read=1 WHERE uid=?",(uid,))
        elif action=="read":c.execute("UPDATE watch_events SET read=1 WHERE uid=? AND id=?",(uid,mid))
        else:
            task=c.execute("SELECT active FROM watch_tasks WHERE uid=? AND id=?",(uid,mid)).fetchone()
            if not task:raise ValueError("关注不存在")
            if action=="delete":
                for table,col in (("watch_events","task_id"),("watch_seen","task_id"),("watch_tasks","id")):
                    c.execute("DELETE FROM "+table+" WHERE uid=? AND "+col+"=?",(uid,mid))
            else:
                if action=="resume" and not task[0] and c.execute("SELECT count(*) FROM watch_tasks WHERE uid=? AND active=1",(uid,)).fetchone()[0]>=MAX_ACTIVE:raise ValueError("运行中的关注已达上限")
                c.execute("UPDATE watch_tasks SET active=?,next_due=?,rev=rev+1,status=? WHERE uid=? AND id=?",(int(action=="resume"),int(time.time()),"waiting" if action=="resume" else "paused",uid,mid))
    return listing(store,uid)

def tick(store,now=None):
    """One task per tick; reserve before networking, discard results after pause/delete."""
    now=int(time.time()) if now is None else now
    if not enabled() or not LOCK.acquire(blocking=False):return False
    try:
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            task=c.execute("SELECT uid,id,query,interval,rev,last_checked FROM watch_tasks WHERE active=1 AND next_due<=? ORDER BY next_due LIMIT 1",(now,)).fetchone()
            if not task:return False
            uid,mid,query,interval,rev,last=task
            c.execute("UPDATE watch_tasks SET next_due=?,status='checking' WHERE uid=? AND id=?",(now+INTERVALS[interval],uid,mid))
        try:
            rows=search.web_search(query) if search.search_ready() else []
        except Exception:
            logging.exception("Watch search failed");rows=[]
        # Empty and failed searches are indistinguishable in the current adapter.
        # Do not claim no change when no usable evidence was returned.
        cleaned=[]
        for r in rows:
            url=r.get("url","");title=r.get("title","")
            try:
                u=urlsplit(url)
                if u.scheme not in ("http","https") or not u.hostname or u.username or u.password or not title:continue
            except (ValueError,TypeError):continue
            key=hashlib.sha256(url.rstrip("/").encode()).hexdigest()
            cleaned.append((key,{"title":title[:200],"url":url[:2000],"snippet":r.get("snippet","")[:500],"date":r.get("date","")[:80],"provider":r.get("provider","")[:80]}))
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            current=c.execute("SELECT active,rev FROM watch_tasks WHERE uid=? AND id=?",(uid,mid)).fetchone()
            if current!=(1,rev):return True
            if not cleaned:
                c.execute("UPDATE watch_tasks SET status='unavailable',next_due=? WHERE uid=? AND id=?",(now+3600,uid,mid))
                return True
            fresh=[]
            for key,item in cleaned:
                if c.execute("INSERT OR IGNORE INTO watch_seen VALUES(?,?,?)",(uid,mid,key)).rowcount:fresh.append(item)
            if fresh:
                c.execute("INSERT INTO watch_events VALUES(?,?,?,?,?,?,0)",(uid,secrets.token_hex(16),mid,now,"initial" if not last else "new",json.dumps(fresh,ensure_ascii=False)))
                c.execute("DELETE FROM watch_events WHERE uid=? AND id NOT IN (SELECT id FROM watch_events WHERE uid=? ORDER BY created DESC,rowid DESC LIMIT 300)",(uid,uid))
            c.execute("UPDATE watch_tasks SET last_checked=?,status=? WHERE uid=? AND id=?",(now,"new" if fresh else "unchanged",uid,mid))
        return True
    finally:LOCK.release()

def run_worker(store):
    while True:
        try:tick(store)
        except Exception:logging.exception("Watch worker failed")
        time.sleep(30)
