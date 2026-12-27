"""Local asset retrieval. FTS5 trigram when available, bounded substring fallback."""
import re

TABLES=(("record","personal_records","title","body"),("work","artifacts","title","body"),("file","documents","name","body"))
def initialize(c):
    try:
        c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS asset_fts USING fts5(uid UNINDEXED,kind UNINDEXED,mid UNINDEXED,title,body,tokenize='trigram')")
    except Exception as e:
        if "fts5" not in str(e).lower() and "tokenizer" not in str(e).lower():raise
        return
    for kind,table,title,body in TABLES:
        vals=f"new.uid,'{kind}',new.id,new.{title},substr(new.{body},1,80000)"
        delete=f"DELETE FROM asset_fts WHERE uid=old.uid AND kind='{kind}' AND mid=old.id;"
        for event,action in (("insert",f"INSERT INTO asset_fts VALUES({vals});"),("delete",delete),("update",delete+f"INSERT INTO asset_fts VALUES({vals});")):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS asset_{kind}_{event} AFTER {event.upper()} ON {table} BEGIN {action} END")
        c.execute(f"INSERT INTO asset_fts SELECT uid,'{kind}',id,{title},substr({body},1,80000) FROM {table} t WHERE NOT EXISTS(SELECT 1 FROM asset_fts f WHERE f.uid=t.uid AND f.kind='{kind}' AND f.mid=t.id)")
def search(store,uid,query,limit=15):
    if not isinstance(query,str) or not 1<=len(query.strip())<=300:raise ValueError("搜索词须为 1–300 字")
    query=query.strip();q=query.lower();parts=re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]+",q);hits={}
    def add(kind,mid,title,body):
        body=body or "";title=title or "";t=title.lower();b=body.lower()
        # Precision first: phrase or every explicit term must match. A single
        # common Chinese bigram is not evidence a long query matches this asset.
        exact_title=q in t;exact_body=q in b
        if not (exact_title or exact_body or (len(parts)>1 and all(part in t or part in b for part in parts))):return
        score=100*int(exact_title)+50*int(exact_body)+sum(2 if part in t else 1 for part in parts if part in t or part in b)
        i=b.find(q)
        if i<0:i=next((b.find(part) for part in parts if part in b),-1)
        i=max(0,i-60) if i>=0 else 0
        hits[(kind,mid)]={"kind":kind,"id":mid,"title":title,"excerpt":body[i:i+360],"score":score}
    with store.db() as c:
        has=c.execute("SELECT 1 FROM sqlite_master WHERE name='asset_fts'").fetchone()
        if has and len(q)>=3:
            for kind,mid,title,body in c.execute("SELECT kind,mid,title,body FROM asset_fts WHERE asset_fts MATCH ? AND uid=? LIMIT 60",('"'+q.replace('"','""')+'"',uid)):add(kind,mid,title,body)
        for kind,table,title,body in (() if hits else TABLES):
            for mid,t,b in c.execute(f"SELECT id,{title},substr({body},1,80000) FROM {table} WHERE uid=? LIMIT 300",(uid,)):add(kind,mid,t,b)
        for mid,name in c.execute("SELECT id,name FROM exported_files WHERE uid=? LIMIT 100",(uid,)):add("export",mid,name,"")
    for t in store.get(uid)["threads"]:
        add("chat",t["id"],t["title"],"\n".join(m["content"] for m in t["messages"])[:80000])
    return sorted(hits.values(),key=lambda x:-x["score"])[:max(1,min(limit,30))]
