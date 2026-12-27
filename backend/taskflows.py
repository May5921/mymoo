"""Account-bound, persistent agent tasks; no automatic replay of side effects."""
import hashlib,json,logging,os,re,secrets,threading,time
from .storage import Conflict

TTL=7*86400
LEASE=600
MAX_RUNS=6
MAX_TASKS=100
TERMINAL={"completed","cancelled","expired","blocked"}
BG_SLOTS=threading.BoundedSemaphore(2)


def background_enabled():
    return os.getenv("MAY_BACKGROUND_WORKER","1")=="1"


def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS agent_tasks(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, tid TEXT NOT NULL, origin_mid TEXT NOT NULL, mid TEXT NOT NULL, question TEXT NOT NULL, status TEXT NOT NULL, lease TEXT NOT NULL, lease_until INTEGER NOT NULL, runs INTEGER NOT NULL, updated INTEGER NOT NULL, expires INTEGER NOT NULL, result TEXT NOT NULL DEFAULT '', PRIMARY KEY(uid,id), UNIQUE(uid,tid,origin_mid))""")
    c.execute("""CREATE TABLE IF NOT EXISTS agent_task_steps(uid TEXT NOT NULL, task_id TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL, status TEXT NOT NULL, receipt TEXT NOT NULL DEFAULT '', fingerprint TEXT NOT NULL DEFAULT '', approval TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL, PRIMARY KEY(uid,task_id,id), FOREIGN KEY(uid,task_id) REFERENCES agent_tasks(uid,id) ON DELETE CASCADE)""")
    c.execute("""CREATE TABLE IF NOT EXISTS agent_task_reports(uid TEXT NOT NULL, task_id TEXT NOT NULL, tid TEXT NOT NULL, mid TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, summary TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL, PRIMARY KEY(uid,task_id), FOREIGN KEY(uid,task_id) REFERENCES agent_tasks(uid,id) ON DELETE CASCADE)""")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS task_action_fingerprint ON agent_task_steps(uid,task_id,fingerprint) WHERE fingerprint!=''")
    c.execute("CREATE INDEX IF NOT EXISTS task_by_account ON agent_tasks(uid,updated DESC)")
    c.execute("CREATE INDEX IF NOT EXISTS task_approval ON agent_task_steps(uid,approval) WHERE approval!=''")
    c.execute("CREATE INDEX IF NOT EXISTS task_reports_unseen ON agent_task_reports(uid,seen,created DESC)")


def fingerprint(kind,payload):
    # Revision is a concurrency guard, not a new user intent. Re-reading an
    # already changed preference must not authorize repeating the same write.
    if kind=="system" and payload.get("name")=="mio.preferences.set":
        payload={**payload,"args":{"brief":payload["args"]["brief"].strip()}}
    return hashlib.sha256(json.dumps([kind,payload],sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def _refresh(c,uid,task_id,now):
    row=c.execute("SELECT status,lease_until,expires FROM agent_tasks WHERE uid=? AND id=?",(uid,task_id)).fetchone()
    if not row:return None
    status,lease_until,expires=row
    if status in TERMINAL:return status
    # Expired/in-flight decisions never auto-replay; an unknown side effect blocks resumption.
    c.execute("UPDATE agent_task_steps SET status='expired' WHERE uid=? AND task_id=? AND status='pending' AND NOT EXISTS (SELECT 1 FROM agent_approvals a WHERE a.uid=agent_task_steps.uid AND a.token=agent_task_steps.approval AND a.expires>?)",(uid,task_id,now))
    c.execute("UPDATE agent_task_steps SET status='unknown' WHERE uid=? AND task_id=? AND status='executing' AND NOT EXISTS (SELECT 1 FROM agent_approvals a WHERE a.uid=agent_task_steps.uid AND a.token=agent_task_steps.approval AND a.expires>?)",(uid,task_id,now))
    states={r[0] for r in c.execute("SELECT status FROM agent_task_steps WHERE uid=? AND task_id=? AND approval!=''",(uid,task_id))}
    if status=="running" and lease_until<=now:
        c.execute("UPDATE agent_task_steps SET status=CASE WHEN status='auto_executing' THEN 'unknown' ELSE 'interrupted' END WHERE uid=? AND task_id=? AND status IN ('running','auto_executing')",(uid,task_id))
    if c.execute("SELECT 1 FROM agent_task_steps WHERE uid=? AND task_id=? AND status='unknown'",(uid,task_id)).fetchone():states.add("unknown")
    if expires<=now:new="expired"
    elif "unknown" in states:new="blocked"
    elif status=="running" and lease_until>now:new="running"
    elif states & {"pending","executing"}:new="waiting_approval"
    elif status=="running":new="interrupted"
    elif status=="waiting_approval":new="ready"
    else:new=status
    if new!=status:c.execute("UPDATE agent_tasks SET status=?,updated=? WHERE uid=? AND id=?",(new,now,uid,task_id))
    return new


def _cleanup(c,uid,now):
    # Keep task receipts separate from chat history but bounded; never erase live pending/executing proofs.
    c.execute("DELETE FROM agent_tasks WHERE uid=? AND expires<=? AND status IN ('completed','cancelled','expired','blocked')",(uid,now))
    c.execute("DELETE FROM agent_tasks WHERE uid=? AND status IN ('completed','cancelled','expired') AND id NOT IN (SELECT id FROM agent_tasks WHERE uid=? ORDER BY updated DESC LIMIT ?)",(uid,uid,MAX_TASKS))


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{32}",value):raise ValueError("无效任务 ID")
    return value


def listing(store,uid):
    now=int(time.time())
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        rows=c.execute("SELECT id FROM agent_tasks WHERE uid=? ORDER BY updated DESC LIMIT ?",(uid,MAX_TASKS)).fetchall()
        for (tid,) in rows:_refresh(c,uid,tid,now)
        tasks=[]
        for tid,thread,mid,question,status,runs,updated,result in c.execute("SELECT id,tid,mid,question,status,runs,updated,result FROM agent_tasks WHERE uid=? ORDER BY updated DESC LIMIT ?",(uid,MAX_TASKS)):
            steps=[]
            for name,state,receipt,approval in c.execute("SELECT name,status,receipt,approval FROM agent_task_steps WHERE uid=? AND task_id=? ORDER BY rowid LIMIT 80",(uid,tid)):
                step={"name":name,"status":state}
                if receipt:step["receipt"]=json.loads(receipt)
                if approval and state=="pending":step["approval"]=approval
                steps.append(step)
            tasks.append({"id":tid,"threadId":thread,"messageId":mid,"title":question[:160],"status":status,"runs":runs,"updated":updated,"result":result,"steps":steps,"canResume":status in ("ready","interrupted","failed") and runs<MAX_RUNS})
        _cleanup(c,uid,now)
    return tasks


def cancel(store,uid,task_id):
    task_id=_id(task_id);now=int(time.time())
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        state=_refresh(c,uid,task_id,now)
        if not state:raise ValueError("任务不存在")
        if state in TERMINAL:return {"status":state}
        if c.execute("SELECT 1 FROM agent_task_steps WHERE uid=? AND task_id=? AND status IN ('executing','auto_executing')",(uid,task_id)).fetchone():raise Conflict("正在执行已确认操作，请等待真实回执")
        c.execute("UPDATE agent_approvals SET state='denied',body='{}' WHERE uid=? AND state='pending' AND token IN (SELECT approval FROM agent_task_steps WHERE uid=? AND task_id=?)",(uid,uid,task_id))
        c.execute("UPDATE agent_task_steps SET status='cancelled' WHERE uid=? AND task_id=? AND status='pending'",(uid,task_id))
        c.execute("UPDATE agent_tasks SET status='cancelled',lease='',lease_until=0,updated=? WHERE uid=? AND id=?",(now,uid,task_id))
    return {"status":"cancelled"}


class TaskRun:
    def __init__(self,store,uid,tid,mid,question):
        self.store=store;self.uid=uid;self.tid=tid;self.mid=mid;self.question=question
        self.id=None;self.lease=secrets.token_hex(16);self.result="";self.finished=False;self.receipts=[]
        self.last_probe=0.;self.stop=False

    def start(self):
        if self.id:return self.id
        if not self.tid or not self.mid:return None
        now=int(time.time());task_id=secrets.token_hex(16)
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            for (existing,) in c.execute("SELECT id FROM agent_tasks WHERE uid=?",(self.uid,)).fetchall():_refresh(c,self.uid,existing,now)
            _cleanup(c,self.uid,now)
            if c.execute("SELECT 1 FROM agent_tasks WHERE uid=? AND tid=? AND origin_mid=?",(self.uid,self.tid,self.mid)).fetchone():raise Conflict("同一任务已存在，请从任务列表继续")
            if c.execute("SELECT count(*) FROM agent_tasks WHERE uid=?",(self.uid,)).fetchone()[0]>=MAX_TASKS:
                c.execute("DELETE FROM agent_tasks WHERE uid=? AND id=(SELECT id FROM agent_tasks WHERE uid=? AND status IN ('completed','cancelled','expired') ORDER BY updated LIMIT 1)",(self.uid,self.uid))
                if c.execute("SELECT count(*) FROM agent_tasks WHERE uid=?",(self.uid,)).fetchone()[0]>=MAX_TASKS:raise ValueError("任务过多，请先结束未完成任务")
            c.execute("INSERT INTO agent_tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(self.uid,task_id,self.tid,self.mid,self.mid,self.question,"running",self.lease,now+LEASE,1,now,now+TTL,""))
        self.id=task_id;return self.id

    @classmethod
    def resume(cls,store,uid,task_id,tid,mid):
        task_id=_id(task_id);now=int(time.time());run=cls(store,uid,tid,mid,"")
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            status=_refresh(c,uid,task_id,now)
            row=c.execute("SELECT tid,question,runs FROM agent_tasks WHERE uid=? AND id=?",(uid,task_id)).fetchone()
            if not row or row[0]!=tid:raise ValueError("任务与当前对话不匹配")
            if status not in ("ready","interrupted","failed") or row[2]>=MAX_RUNS:raise Conflict("任务当前不可继续（等待审批、正在运行、已结束或次数达上限）")
            run.question=row[1]
            run.receipts=[{"name":name,"status":state,**({"receipt":json.loads(receipt)} if receipt else {})} for name,state,receipt in c.execute("SELECT name,status,receipt FROM agent_task_steps WHERE uid=? AND task_id=? AND approval!='' ORDER BY rowid",(uid,task_id))]
            c.execute("UPDATE agent_tasks SET status='running',mid=?,lease=?,lease_until=?,runs=runs+1,updated=? WHERE uid=? AND id=?",(mid,run.lease,now+LEASE,now,uid,task_id))
        run.id=task_id;return run

    def assert_running(self,c):
        row=c.execute("SELECT status,lease,lease_until FROM agent_tasks WHERE uid=? AND id=?",(self.uid,self.id)).fetchone()
        if not row or row[0]!="running" or row[1]!=self.lease or row[2]<=int(time.time()):raise Conflict("任务已停止或执行权已失效")

    def cancelled(self):
        if not self.id:return False
        now=time.monotonic()
        if now-self.last_probe<.5:return self.stop
        with self.store.db() as c:
            row=c.execute("SELECT status,lease,lease_until FROM agent_tasks WHERE uid=? AND id=?",(self.uid,self.id)).fetchone()
        self.last_probe=now
        self.stop=not row or row[0]!="running" or row[1]!=self.lease or row[2]<=int(time.time())
        return self.stop

    def approval(self,c,token,name,kind,data):
        self.assert_running(c)
        if c.execute("SELECT count(*) FROM agent_task_steps WHERE uid=? AND task_id=?",(self.uid,self.id)).fetchone()[0]>=80:raise ValueError("任务步骤超过上限")
        fp=fingerprint(kind,data)
        if c.execute("SELECT 1 FROM agent_task_steps WHERE uid=? AND task_id=? AND fingerprint=?",(self.uid,self.id,fp)).fetchone():raise ValueError("此任务已经处理过相同操作；不会重复执行")
        c.execute("INSERT INTO agent_task_steps VALUES(?,?,?,?,?,?,?,?,?)",(self.uid,self.id,secrets.token_hex(8),name,"pending","",fp,token,int(time.time())))

    def begin_step(self,name,automatic=False):
        if not self.start():return None
        step_id=secrets.token_hex(8)
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE");self.assert_running(c)
            if c.execute("SELECT count(*) FROM agent_task_steps WHERE uid=? AND task_id=?",(self.uid,self.id)).fetchone()[0]>=80:raise ValueError("任务步骤超过上限")
            c.execute("INSERT INTO agent_task_steps VALUES(?,?,?,?,?,?,?,?,?)",(self.uid,self.id,step_id,name,"auto_executing" if automatic else "running","","","",int(time.time())))
        return step_id

    def finish_step(self,step_id,state,receipt=None):
        if not step_id:return
        with self.store.db() as c:
            c.execute("UPDATE agent_task_steps SET status=?,receipt=? WHERE uid=? AND task_id=? AND id=? AND status IN ('running','auto_executing','interrupted','unknown')",(state,json.dumps(receipt,ensure_ascii=False) if receipt else "",self.uid,self.id,step_id))

    def observe(self,event):
        if event.get("type")=="delta":self.result=(self.result+event.get("text",""))[:4000]
        elif event.get("type")=="done":self.finish(event.get("reason","completed"))
        elif event.get("type")=="error":self.finish("failed")

    def finish(self,reason):
        if self.finished:return
        if not self.id:self.finished=True;return
        now=int(time.time())
        status={"awaiting_approval":"waiting_approval","completed":"completed","cancelled":"cancelled","failed":"failed"}.get(reason,"interrupted")
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("UPDATE agent_tasks SET status=?,lease='',lease_until=0,updated=?,result=? WHERE uid=? AND id=? AND lease=? AND status='running'",(status,now,self.result,self.uid,self.id,self.lease))
            _refresh(c,self.uid,self.id,now)
        self.finished=True


def assert_approval(c,uid,token):
    row=c.execute("SELECT task_id FROM agent_task_steps WHERE uid=? AND approval=?",(uid,token)).fetchone()
    if row and _refresh(c,uid,row[0],int(time.time())) not in ("running","waiting_approval"):
        raise Conflict("任务已结束，不能执行此审批")


def discard_thread(c,uid,tid):
    # Removing the original conversation removes associated task data and rejects pending writes.
    # A confirmed operation already executing is not undone or replayed.
    c.execute("UPDATE agent_approvals SET state='denied',body='{}' WHERE uid=? AND state='pending' AND token IN (SELECT s.approval FROM agent_task_steps s JOIN agent_tasks t ON s.uid=t.uid AND s.task_id=t.id WHERE t.uid=? AND t.tid=?)",(uid,uid,tid))
    c.execute("DELETE FROM agent_task_reports WHERE uid=? AND tid=?",(uid,tid))
    c.execute("DELETE FROM agent_tasks WHERE uid=? AND tid=?",(uid,tid))


def approval_transition(c,uid,token,state,receipt=None):
    c.execute("UPDATE agent_task_steps SET status=?,receipt=? WHERE uid=? AND approval=?",(state,json.dumps(receipt,ensure_ascii=False) if receipt else "",uid,token))
    row=c.execute("SELECT task_id FROM agent_task_steps WHERE uid=? AND approval=?",(uid,token)).fetchone()
    if row:_refresh(c,uid,row[0],int(time.time()))


def save_report(store,uid,task_id,tid,mid,title,status,summary):
    now=int(time.time())
    with store.db() as c:
        initialize(c)
        if not c.execute("SELECT 1 FROM agent_tasks WHERE uid=? AND id=?",(uid,task_id)).fetchone():return
        c.execute("INSERT OR REPLACE INTO agent_task_reports VALUES(?,?,?,?,?,?,?,0,?)",(uid,task_id,tid,mid,(title or "")[:120],status,(summary or "")[:4000],now))
        c.execute("DELETE FROM agent_task_reports WHERE uid=? AND task_id NOT IN (SELECT task_id FROM agent_task_reports WHERE uid=? ORDER BY created DESC LIMIT 40)",(uid,uid))


def unseen_reports(store,uid,limit=20):
    with store.db() as c:
        initialize(c)
        rows=c.execute("SELECT task_id,tid,mid,title,status,summary,created FROM agent_task_reports WHERE uid=? AND seen=0 ORDER BY created DESC LIMIT ?",(uid,limit)).fetchall()
    return [{"taskId":r[0],"threadId":r[1],"messageId":r[2],"title":r[3],"status":r[4],"summary":r[5],"created":r[6]} for r in rows]


def mark_report_seen(store,uid,task_id=None):
    with store.db() as c:
        initialize(c)
        if task_id:
            task_id=_id(task_id)
            c.execute("UPDATE agent_task_reports SET seen=1 WHERE uid=? AND task_id=?",(uid,task_id))
        else:
            c.execute("UPDATE agent_task_reports SET seen=1 WHERE uid=?",(uid,))


def spawn_background(store,uid,task_run,worker):
    """Run a delegated turn on an independent bounded daemon thread."""
    if not background_enabled():raise ValueError("后台执行尚未开启")
    if not BG_SLOTS.acquire(blocking=False):raise Conflict("后台任务已满，请稍后再试")
    try:
        tid=task_run.start()
        if not tid:raise ValueError("后台执行需要有效的对话与消息编号")
    except Exception:
        BG_SLOTS.release()
        raise
    def _run():
        try:
            worker(task_run)
        except Exception:
            logging.exception("Background task failed")
            try:task_run.finish("failed")
            except Exception:pass
            save_report(store,uid,task_run.id,task_run.tid,task_run.mid,task_run.question,"failed",task_run.result or "后台任务执行异常，请重试。")
        finally:
            try:task_run.finish("interrupted")
            except Exception:pass
            BG_SLOTS.release()
    threading.Thread(target=_run,daemon=True,name="may-bg-"+tid[:8]).start()
    return tid
