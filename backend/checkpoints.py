"""Bounded account-local partial reply recovery; never replays model calls or writes."""
import time,logging

TTL=86400
MAX_TURNS=20

class ReplyCheckpoint:
    def __init__(self,store,uid,tid,mid):
        self.store=store;self.uid=uid;self.tid=tid;self.mid=mid
        self.text="";self.status="partial";self.last=0;self.dirty=False

    def observe(self,event):
        kind=event.get("type")
        if kind=="delta" and isinstance(event.get("text"),str):
            self.text=(self.text+event["text"])[:200000];self.dirty=True
        elif kind=="done":
            self.status="completed" if event.get("reason","completed") in ("completed","awaiting_approval") else "partial";self.dirty=True
        elif kind=="error":
            self.status="partial";self.dirty=True
        if self.dirty and (kind in ("done","error") or time.monotonic()-self.last>=1):
            self.flush()

    def flush(self):
        if not self.dirty or not self.tid or not self.mid or not self.text:return
        now=int(time.time())
        try:
            with self.store.db() as c:
                c.execute("DELETE FROM chat_checkpoints WHERE expires<=?",(now,))
                c.execute("INSERT INTO chat_checkpoints VALUES(?,?,?,?,?,?,?) ON CONFLICT(uid,tid,mid) DO UPDATE SET text=excluded.text,status=excluded.status,updated=excluded.updated,expires=excluded.expires",(self.uid,self.tid,self.mid,self.text,self.status,now,now+TTL))
                c.execute("DELETE FROM chat_checkpoints WHERE uid=? AND rowid NOT IN (SELECT rowid FROM chat_checkpoints WHERE uid=? ORDER BY updated DESC,rowid DESC LIMIT ?)",(self.uid,self.uid,MAX_TURNS))
            self.last=time.monotonic();self.dirty=False
        except Exception:
            logging.exception("Could not save reply checkpoint")

def recover(store,uid,snapshot):
    """Only extend an existing assistant message with a matching saved prefix."""
    with store.db() as c:
        rows=c.execute("SELECT tid,mid,text,status FROM chat_checkpoints WHERE uid=? AND expires>?",(uid,int(time.time()))).fetchall()
    saved={(tid,mid):(text,status) for tid,mid,text,status in rows}
    for thread in snapshot["threads"]:
        for message in thread["messages"]:
            hit=saved.get((thread["id"],message["id"]))
            if message["role"]!="assistant" or not hit:continue
            text,status=hit
            if len(text)>len(message["content"]) and text.startswith(message["content"]):
                snapshot["recovered"]=True
                message["content"]=text
                message.pop("error",None)
                message["stopped"]=status!="completed"
                message.pop("processingSince",None)
    return snapshot

def discard_saved(c, uid, threads, thread_ids=None):
    """Do not resurrect deleted threads or messages; remove already synced copies."""
    current = {(t["id"], m["id"]): m["content"] for t in threads for m in t["messages"] if m["role"] == "assistant"}
    if thread_ids is not None:
        scope = set(thread_ids)
        if not scope:
            return
        rows = [
            row for row in c.execute("SELECT tid,mid,text FROM chat_checkpoints WHERE uid=?", (uid,)).fetchall()
            if row[0] in scope
        ]
    else:
        rows = c.execute("SELECT tid,mid,text FROM chat_checkpoints WHERE uid=?", (uid,)).fetchall()
    for tid, mid, text in rows:
        body = current.get((tid, mid))
        if body is None or body.startswith(text) or not text.startswith(body):
            c.execute("DELETE FROM chat_checkpoints WHERE uid=? AND tid=? AND mid=?", (uid, tid, mid))

