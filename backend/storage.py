"""SQLite persistence. Account-scoped state and optimistic revisions."""
import hashlib, hmac, json, re, secrets, sqlite3, time
from pathlib import Path
from contextlib import contextmanager
from .ui import validate_many

class Conflict(Exception): pass

def hash_password(password,salt):
    return hashlib.pbkdf2_hmac("sha256",password.encode(),salt,600000)

def credentials(username,password):
    if not isinstance(username,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,32}",username):
        raise ValueError("用户名须为 3–32 位字母、数字或 ._-")
    if not isinstance(password,str) or not 8<=len(password)<=128:
        raise ValueError("密码须为 8–128 位")
    return username.lower(),password

def validate_threads(threads):
    if not isinstance(threads,list) or len(threads)>200:
        raise ValueError("对话数量超过限制")
    ids=set()
    for t in threads:
        if not isinstance(t,dict) or not isinstance(t.get("id"),str) or not 1<=len(t["id"])<=100 or t["id"] in ids:
            raise ValueError("无效的对话 ID")
        ids.add(t["id"])
        if not isinstance(t.get("title"),str) or len(t["title"])>300 or not isinstance(t.get("updated"),(int,float)):
            raise ValueError("无效的对话信息")
        if not isinstance(t.get("messages"),list) or len(t["messages"])>300:
            raise ValueError("无效的消息列表")
        mids=set()
        for m in t["messages"]:
            if not isinstance(m,dict) or m.get("role") not in ("user","assistant") or not isinstance(m.get("content"),str) or len(m["content"])>200000:
                raise ValueError("无效的消息")
            if not isinstance(m.get("id"),str) or not 1<=len(m["id"])<=100 or m["id"] in mids:
                raise ValueError("无效的消息 ID")
            mids.add(m["id"])
            if "sentAt" in m and (type(m["sentAt"]) not in (int,float) or not 0<m["sentAt"]<=8640000000000000):raise ValueError("无效消息时间")
            for k in ("model","error"):
                if k in m and (not isinstance(m[k],str) or len(m[k])>300): raise ValueError("无效的消息属性")
            if "steps" in m and (not isinstance(m["steps"],list) or len(m["steps"])>16 or any(not isinstance(x,str) or len(x)>150 for x in m["steps"])):raise ValueError("无效处理过程")
            if "versions" in m:
                versions=m["versions"]
                if m["role"]!="assistant" or not isinstance(versions,list) or len(versions)>4 or type(m.get("version")) is not int or not 0<=m["version"]<=len(versions):raise ValueError("无效回复版本")
                for v in versions:
                    if not isinstance(v,dict) or not isinstance(v.get("content"),str) or len(v["content"])>200000:raise ValueError("无效回复版本内容")
                    if "components" in v:v["components"]=validate_many(v["components"])
            if "components" in m:
                if m["role"]!="assistant":raise ValueError("无效交互组件")
                m["components"]=validate_many(m["components"])
            if "systemActions" in m:
                xs=m["systemActions"]
                if m["role"]!="assistant" or not isinstance(xs,list) or len(xs)>6:raise ValueError("无效操作回执")
                for x in xs:
                    if not isinstance(x,dict) or x.get("target") not in ("mio","record","watch") or not isinstance(x.get("label"),str) or not 1<=len(x["label"])<=200 or (x["target"]=="record" and (not isinstance(x.get("id"),str) or not re.fullmatch(r"[a-f0-9]{32}",x["id"]))):raise ValueError("无效操作回执")
            if "memoSaved" in m:
                x=m["memoSaved"]
                if m["role"]!="assistant" or not isinstance(x,dict) or not isinstance(x.get("id"),str) or not re.fullmatch(r"[a-f0-9]{32}",x["id"]) or not isinstance(x.get("title"),str) or len(x["title"])>160 or type(x.get("revision")) is not int or x["revision"]<0:raise ValueError("无效笔记引用")
            if "refs" in m:
                from .tools import validate_refs
                if m["role"]!="user":raise ValueError("无效引用角色")
                m["refs"]=validate_refs(m["refs"])
            if "files" in m:
                fs=m["files"]
                if m["role"]!="user" or not isinstance(fs,list) or len(fs)>4:raise ValueError("无效文件")
                for f in fs:
                    if not isinstance(f,dict) or not isinstance(f.get("id"),str) or not re.fullmatch(r"[a-f0-9]{64}",f["id"]) or not isinstance(f.get("name"),str) or len(f["name"])>150:raise ValueError("无效文件")
            if "generatedImages" in m:
                g=m["generatedImages"]
                if m["role"]!="assistant" or not isinstance(g,list) or len(g)>4 or any(not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{64}",x) for x in g):raise ValueError("无效生成图片")
            if "images" in m:
                if not isinstance(m["images"],list) or len(m["images"])>4 or any(not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{64}",x) for x in m["images"]):raise ValueError("无效图片")
            if "sources" in m:
                if not isinstance(m["sources"],list) or len(m["sources"])>10: raise ValueError("无效的来源")
                for s in m["sources"]:
                    if not isinstance(s,dict) or any(not isinstance(s.get(k),str) for k in ("id","title","url","snippet")): raise ValueError("无效的来源")
    blob=json.dumps(threads,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    if len(blob.encode())>4*1024*1024: raise ValueError("历史记录超过 4 MB，请导出并清理")
    return blob

class Store:
    def __init__(self,path):
        self.path=str(path)
        Path(path).parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, digest BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES accounts(id), expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS review_summaries(uid TEXT NOT NULL REFERENCES accounts(id), thread_id TEXT NOT NULL, fingerprint TEXT NOT NULL, summary TEXT NOT NULL, PRIMARY KEY(uid,thread_id));
            CREATE TABLE IF NOT EXISTS chat_checkpoints(uid TEXT NOT NULL REFERENCES accounts(id), tid TEXT NOT NULL, mid TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL, updated INTEGER NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(uid,tid,mid));
            CREATE TABLE IF NOT EXISTS history(uid TEXT PRIMARY KEY REFERENCES accounts(id), rev INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS custom_models(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, name TEXT NOT NULL, endpoint TEXT NOT NULL, model TEXT NOT NULL, secret BLOB NOT NULL, vision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS images(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS exported_files(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, name TEXT NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS documents(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL, body TEXT NOT NULL, truncated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS artifacts(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, language TEXT NOT NULL, rev INTEGER NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS personal_records(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, day TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, done INTEGER NOT NULL, origin TEXT NOT NULL, rev INTEGER NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS records_recent ON personal_records(uid,updated DESC);
            CREATE TABLE IF NOT EXISTS record_receipts(uid TEXT NOT NULL REFERENCES accounts(id), token TEXT NOT NULL, record_id TEXT NOT NULL, PRIMARY KEY(uid,token));
            CREATE TABLE IF NOT EXISTS agent_approvals(uid TEXT NOT NULL REFERENCES accounts(id), token TEXT NOT NULL, state TEXT NOT NULL, expires INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(uid,token));
            CREATE INDEX IF NOT EXISTS agent_approvals_expiry ON agent_approvals(expires);
            CREATE TABLE IF NOT EXISTS memory(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS mio_articles(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, body TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS mio_articles_recent ON mio_articles(uid,updated DESC);
            CREATE TABLE IF NOT EXISTS mio_preferences(uid TEXT PRIMARY KEY REFERENCES accounts(id), brief TEXT NOT NULL, rev INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS mio_focus(uid TEXT NOT NULL REFERENCES accounts(id), topic TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,topic));
            CREATE TABLE IF NOT EXISTS mio_feedback(uid TEXT NOT NULL REFERENCES accounts(id), item_id TEXT NOT NULL, title TEXT NOT NULL, category TEXT NOT NULL, vote TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,item_id));
            CREATE INDEX IF NOT EXISTS mio_feedback_recent ON mio_feedback(uid,updated DESC);
            CREATE TABLE IF NOT EXISTS mio_digest(uid TEXT NOT NULL REFERENCES accounts(id), stream TEXT NOT NULL, day TEXT NOT NULL, rev INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(uid,stream));
            CREATE TABLE IF NOT EXISTS preferences(uid TEXT PRIMARY KEY REFERENCES accounts(id), memory_enabled INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS quota(uid TEXT NOT NULL REFERENCES accounts(id), day INTEGER NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(uid,day));
            CREATE TABLE IF NOT EXISTS watch_tasks(uid TEXT NOT NULL REFERENCES accounts(id),id TEXT NOT NULL,title TEXT NOT NULL,query TEXT NOT NULL,interval TEXT NOT NULL,active INTEGER NOT NULL,next_due INTEGER NOT NULL,last_checked INTEGER NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT 'waiting',rev INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS watch_due ON watch_tasks(active,next_due);
            CREATE TABLE IF NOT EXISTS watch_rules(uid TEXT NOT NULL,task_id TEXT NOT NULL,criterion TEXT NOT NULL,PRIMARY KEY(uid,task_id));
            CREATE TABLE IF NOT EXISTS watch_seen(uid TEXT NOT NULL,task_id TEXT NOT NULL,key TEXT NOT NULL,PRIMARY KEY(uid,task_id,key));
            CREATE TABLE IF NOT EXISTS watch_events(uid TEXT NOT NULL,id TEXT NOT NULL,task_id TEXT NOT NULL,created INTEGER NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL,read INTEGER NOT NULL,PRIMARY KEY(uid,id));
            """)
            from .asset_search import initialize
            initialize(c)
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=15)
        try:
            c.execute("PRAGMA foreign_keys=ON")
            with c: yield c
        finally: c.close()
    def create(self,username,password):
        username,password=credentials(username,password)
        uid=secrets.token_hex(16);salt=secrets.token_bytes(16);digest=hash_password(password,salt)
        try:
            with self.db() as c:
                c.execute("INSERT INTO accounts VALUES(?,?,?,?)",(uid,username,salt,digest))
                c.execute("INSERT INTO history VALUES(?,0,'[]')",(uid,))
        except sqlite3.IntegrityError: raise ValueError("用户名已存在") from None
        return {"id":uid,"username":username}
    def bootstrap(self,password):
        with self.db() as c:
            exists=c.execute("SELECT 1 FROM accounts WHERE username='may'").fetchone()
        if not exists:
            if not password: raise RuntimeError("首次启动必须配置 MAY_PASSWORD")
            self.create("may",password)
    def owner(self):
        with self.db() as c:
            row=c.execute("SELECT id,username FROM accounts WHERE username='may'").fetchone()
        return {"id":row[0],"username":row[1]} if row else None
    def bootstrap_personal(self,password=""):
        self.bootstrap(password or secrets.token_urlsafe(32))
        return self.owner()
    def reset_password(self,uid,password,current=None):
        # Operator reset uses current=None; HTTP callers must supply the current password.
        if not isinstance(password,str) or not 8<=len(password)<=128:raise ValueError("新密码须为 8–128 位")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT salt,digest FROM accounts WHERE id=?",(uid,)).fetchone()
            if not row:raise ValueError("账号不存在")
            if current is not None:
                if not isinstance(current,str) or not 8<=len(current)<=128 or not hmac.compare_digest(hash_password(current,row[0]),row[1]):raise ValueError("当前密码错误")
            salt=secrets.token_bytes(16)
            c.execute("UPDATE accounts SET salt=?,digest=? WHERE id=?",(salt,hash_password(password,salt),uid))
            c.execute("DELETE FROM sessions WHERE uid=?",(uid,))
    def login(self,username,password):
        try: username,password=credentials(username,password)
        except ValueError: return None
        with self.db() as c:
            row=c.execute("SELECT id,salt,digest FROM accounts WHERE username=?",(username,)).fetchone()
        salt=row[1] if row else b"\0"*16
        digest=hash_password(password,salt)
        if not row or not hmac.compare_digest(digest,row[2]): return None
        return {"id":row[0],"username":username}
    def issue(self,user):
        token=secrets.token_urlsafe(32); digest=self.token_hash(token)
        with self.db() as c:
            c.execute("DELETE FROM sessions WHERE expires<=?",(int(time.time()),))
            c.execute("INSERT INTO sessions VALUES(?,?,?)",(digest,user["id"],int(time.time())+30*86400))
        return token
    @staticmethod
    def token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()
    def session(self,token):
        if not token or len(token)>100:return None
        with self.db() as c:
            row=c.execute("SELECT a.id,a.username FROM sessions s JOIN accounts a ON a.id=s.uid WHERE s.digest=? AND s.expires>?",(self.token_hash(token),int(time.time()))).fetchone()
        return {"id":row[0],"username":row[1]} if row else None
    def revoke(self,token):
        with self.db() as c:c.execute("DELETE FROM sessions WHERE digest=?",(self.token_hash(token),))
    def get(self,uid):
        with self.db() as c:row=c.execute("SELECT rev,body FROM history WHERE uid=?",(uid,)).fetchone()
        if not row:raise ValueError("无效账号")
        return {"revision":row[0],"threads":json.loads(row[1])}
    def save(self,uid,revision,threads):
        if type(revision) is not int or revision<0:raise ValueError("无效版本")
        body=validate_threads(threads)
        with self.db() as c:
            r=c.execute("UPDATE history SET rev=rev+1,body=? WHERE uid=? AND rev=?",(body,uid,revision))
            if r.rowcount!=1:raise Conflict("历史已被其他设备更新，请先导出本机记录再重新加载")
            from .checkpoints import discard_saved
            discard_saved(c,uid,threads)
            keep={t["id"] for t in threads}
            for (mid,) in c.execute("SELECT thread_id FROM review_summaries WHERE uid=?",(uid,)).fetchall():
                if mid not in keep:c.execute("DELETE FROM review_summaries WHERE uid=? AND thread_id=?",(uid,mid))
        return revision+1
    def charge(self,uid,limit):
        day=int(time.time())//86400
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM quota WHERE day<?",(day-2,))
            row=c.execute("SELECT count FROM quota WHERE uid=? AND day=?",(uid,day)).fetchone()
            if row and row[0]>=limit:return False
            c.execute("INSERT INTO quota VALUES(?,?,1) ON CONFLICT(uid,day) DO UPDATE SET count=count+1",(uid,day))
        return True
