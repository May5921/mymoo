"""Explicit account-scoped memory. Disabled until the user opts in."""
import secrets,time

def view(store,uid):
    with store.db() as c:
        setting=c.execute("SELECT memory_enabled FROM preferences WHERE uid=?",(uid,)).fetchone()
        rows=c.execute("SELECT id,body,created FROM memory WHERE uid=? ORDER BY created DESC,id DESC",(uid,)).fetchall()
    return {"enabled":bool(setting and setting[0]),"items":[{"id":r[0],"body":r[1],"created":r[2]} for r in rows]}

def change(store,uid,p):
    action=p.get("action")
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if action=="toggle":
            if type(p.get("enabled")) is not bool:raise ValueError("无效设置")
            c.execute("INSERT INTO preferences VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET memory_enabled=excluded.memory_enabled",(uid,int(p["enabled"])))
        elif action=="clear":
            c.execute("DELETE FROM memory WHERE uid=?",(uid,))
        elif action=="delete":
            if not isinstance(p.get("id"),str):raise ValueError("无效记忆 ID")
            if not c.execute("DELETE FROM memory WHERE uid=? AND id=?",(uid,p["id"])).rowcount:raise ValueError("记忆不存在")
        elif action=="save":
            body=p.get("body")
            if not isinstance(body,str) or not 1<=len(body.strip())<=500:raise ValueError("记忆长度须为 1–500 字符")
            mid=p.get("id")
            if mid:
                if not isinstance(mid,str) or not c.execute("UPDATE memory SET body=? WHERE uid=? AND id=?",(body.strip(),uid,mid)).rowcount:raise ValueError("记忆不存在")
            else:
                if c.execute("SELECT 1 FROM memory WHERE uid=? AND body=?",(uid,body.strip())).fetchone():
                    pass
                elif c.execute("SELECT count(*) FROM memory WHERE uid=?",(uid,)).fetchone()[0]>=50:raise ValueError("最多保存 50 条记忆")
                else:c.execute("INSERT INTO memory VALUES(?,?,?,?)",(uid,secrets.token_hex(16),body.strip(),int(time.time())))
        else:raise ValueError("无效操作")
    return view(store,uid)

def context(store,uid,question=None):
    """Return the whole bounded, account-scoped memory, without relevance ranking."""
    state=view(store,uid)
    if not state["enabled"]:return []
    # change() already bounds this store to 50 entries of 500 characters.
    return [m["body"] for m in state["items"]]

def markdown(items):
    """A readable snapshot; each saved entry stays a single list item."""
    return "\n".join("- "+"\n  ".join(body.splitlines()) for body in items)
