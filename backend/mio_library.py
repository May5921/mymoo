"""Private MIO reading shelf. No Memo writes, model calls or network requests."""
import json,re,time
from . import mio

SAVE_LIMIT=200
HISTORY_LIMIT=100
HISTORY_AGE=30*86400*1000
def tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS mio_shelf(uid TEXT NOT NULL,id TEXT NOT NULL,body TEXT NOT NULL,saved INTEGER NOT NULL DEFAULT 0,opened INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(uid,id))")
    c.execute("CREATE INDEX IF NOT EXISTS mio_shelf_saved ON mio_shelf(uid,saved DESC)")
    c.execute("CREATE INDEX IF NOT EXISTS mio_shelf_opened ON mio_shelf(uid,opened DESC)")
    c.execute("CREATE TABLE IF NOT EXISTS mio_follows(uid TEXT NOT NULL,source TEXT NOT NULL,label TEXT NOT NULL,added INTEGER NOT NULL,PRIMARY KEY(uid,source))")
    c.execute("CREATE TABLE IF NOT EXISTS mio_shelf_settings(uid TEXT PRIMARY KEY,history INTEGER NOT NULL)")
def enabled(c,uid):
    row=c.execute("SELECT history FROM mio_shelf_settings WHERE uid=?",(uid,)).fetchone()
    return bool(row[0]) if row else True
def prune(c,uid,now):
    c.execute("UPDATE mio_shelf SET opened=0 WHERE uid=? AND opened>0 AND opened<?",(uid,now-HISTORY_AGE))
    c.execute("UPDATE mio_shelf SET opened=0 WHERE uid=? AND opened>0 AND id NOT IN (SELECT id FROM mio_shelf WHERE uid=? AND opened>0 ORDER BY opened DESC,id LIMIT ?)",(uid,uid,HISTORY_LIMIT))
    c.execute("DELETE FROM mio_shelf WHERE uid=? AND saved=0 AND opened=0",(uid,))
def snapshot(x,key):
    out={}
    for name,limit in (("id",100),("title",300),("summary",600),("source",150),("publishedAt",50),("category",100),("topic",100),("metric",60),("metricKind",30),("marketEvidence",80),("marketPeriod",40),("historicalPeriod",40),("evidenceKind",40)):
        v=x.get(name)
        if isinstance(v,str):out[name]=v[:limit]
    for name in ("sourceUrl","cover","sourceArchive"):
        out[name]=mio.safe_url(x.get(name))
    for name in ("marketRank","archiveCount"):
        if type(x.get(name)) is int and x[name]>=0:out[name]=x[name]
    out.update(key=key,id=out.get("id") or key,title=out.get("title") or "未命名内容",summary=out.get("summary",""),source=out.get("source",""),publishedAt=out.get("publishedAt",""),category=out.get("category",""))
    return out
def follows(c,uid):
    return [{"source":source,"label":label} for source,label in c.execute("SELECT source,label FROM mio_follows WHERE uid=? ORDER BY added DESC,source",(uid,))]
def following(store,uid,source=""):
    from . import mio_market,mio_quality
    from datetime import datetime,timezone
    with store.db() as c:
        tables(c);mio_market.tables(c)
        groups=follows(c,uid);allowed={x["source"] for x in groups}
        if source and source not in allowed:raise ValueError("未关注该来源")
        chosen={source} if source else allowed
        rows=[]
        for group in chosen:
            rows.extend(json.loads(body) for body, in c.execute("SELECT body FROM mio_market WHERE source=? ORDER BY last_seen DESC,score DESC LIMIT 80",(group,)))
        hidden={key for key, in c.execute("SELECT item_id FROM mio_feedback WHERE uid=? AND vote='hide'",(uid,))}
        rows=[x for x in rows if x["key"] not in hidden]
        rows=mio_quality.dedup(sorted(rows,key=lambda x:(x.get("publishedAt") or x.get("historicalPeriod") or x.get("marketPeriod") or "",mio_quality.rank(x,datetime.now(timezone.utc))),reverse=True))[:100]
        now=int(time.time()*1000)
        c.executemany("INSERT OR IGNORE INTO mio_articles VALUES(?,?,?,?)",[(uid,x["key"],json.dumps(x,ensure_ascii=False),now) for x in rows])
        return {"items":rows,"sources":groups}
def listing(store,uid):
    now=int(time.time()*1000)
    with store.db() as c:
        tables(c);prune(c,uid,now)
        rows=c.execute("SELECT id,body,saved,opened FROM mio_shelf WHERE uid=?",(uid,)).fetchall()
        entries=[{**json.loads(body),"key":key,"later":bool(saved),"savedAt":saved,"openedAt":opened} for key,body,saved,opened in rows]
        later=sorted((x for x in entries if x["later"]),key=lambda x:(x["savedAt"],x["key"]),reverse=True)
        history=sorted((x for x in entries if x["openedAt"]),key=lambda x:(x["openedAt"],x["key"]),reverse=True)
        # Restore only trusted snapshots that are no longer in the bounded feed cache.
        c.executemany("INSERT OR IGNORE INTO mio_articles VALUES(?,?,?,?)",[(uid,x["key"],json.dumps(snapshot(x,x["key"]),ensure_ascii=False),now) for x in entries])
        return {"later":later,"history":history,"historyEnabled":enabled(c,uid),"saveLimit":SAVE_LIMIT,"sources":follows(c,uid)}
def change(store,uid,p):
    if not isinstance(p,dict):raise ValueError("无效阅读操作")
    action=p.get("action");now=int(time.time()*1000)
    with store.db() as c:
        tables(c);c.execute("BEGIN IMMEDIATE");prune(c,uid,now)
        if action=="settings":
            val=p.get("historyEnabled")
            if type(val) is not bool:raise ValueError("无效历史设置")
            c.execute("INSERT OR REPLACE INTO mio_shelf_settings VALUES(?,?)",(uid,int(val)))
            return {"historyEnabled":val}
        if action=="clear_history":
            c.execute("UPDATE mio_shelf SET opened=0 WHERE uid=?",(uid,))
            prune(c,uid,now);return {"ok":True}
        if action=="unfollow":
            source=p.get("source")
            if not isinstance(source,str) or not 1<=len(source)<=200:raise ValueError("无效来源")
            c.execute("DELETE FROM mio_follows WHERE uid=? AND source=?",(uid,source))
            return {"sources":follows(c,uid)}
        if action=="follow":
            from . import mio_market
            key=p.get("key")
            if not isinstance(key,str) or not re.fullmatch(r"[0-9a-f]{64}",key):raise ValueError("无效文章编号")
            row=c.execute("SELECT body FROM mio_articles WHERE uid=? AND id=?",(uid,key)).fetchone()
            if not row:raise ValueError("文章不存在")
            item=json.loads(row[0]);source=mio_market.source_group(item)
            if not source or len(source)>200:raise ValueError("无效来源")
            if not c.execute("SELECT 1 FROM mio_follows WHERE uid=? AND source=?",(uid,source)).fetchone() and c.execute("SELECT count(*) FROM mio_follows WHERE uid=?",(uid,)).fetchone()[0]>=30:raise ValueError("最多关注30个来源")
            c.execute("INSERT OR IGNORE INTO mio_follows VALUES(?,?,?,?)",(uid,source,source,now))
            return {"sources":follows(c,uid)}
        if action not in ("open","save","remove","forget"):raise ValueError("无效阅读操作")
        key=p.get("key")
        if not isinstance(key,str) or not re.fullmatch(r"[0-9a-f]{64}",key):raise ValueError("无效文章编号")
        old=c.execute("SELECT body,saved,opened FROM mio_shelf WHERE uid=? AND id=?",(uid,key)).fetchone()
        saved,opened=(old[1],old[2]) if old else (0,0)
        tracking=enabled(c,uid)
        if action=="remove":
            c.execute("UPDATE mio_shelf SET saved=0 WHERE uid=? AND id=?",(uid,key));prune(c,uid,now)
            return {"later":False,"historyEnabled":tracking}
        if action=="forget":
            c.execute("UPDATE mio_shelf SET opened=0 WHERE uid=? AND id=?",(uid,key));prune(c,uid,now)
            return {"later":bool(saved),"historyEnabled":tracking}
        if action=="open" and not tracking:return {"later":bool(saved),"historyEnabled":False}
        row=c.execute("SELECT body FROM mio_articles WHERE uid=? AND id=?",(uid,key)).fetchone()
        if not row and not old:raise ValueError("文章不存在或已过期，请刷新信息流")
        x=snapshot(json.loads(row[0] if row else old[0]),key)
        if not x["sourceUrl"]:raise ValueError("文章来源不可用")
        if action=="save":
            if not saved and c.execute("SELECT count(*) FROM mio_shelf WHERE uid=? AND saved>0",(uid,)).fetchone()[0]>=SAVE_LIMIT:raise ValueError("稍后阅读已达200条，请先移除一些内容")
            saved=saved or now
        else:opened=now
        c.execute("INSERT INTO mio_shelf VALUES(?,?,?,?,?) ON CONFLICT(uid,id) DO UPDATE SET body=excluded.body,saved=excluded.saved,opened=excluded.opened",(uid,key,json.dumps(x,ensure_ascii=False),saved,opened))
        prune(c,uid,now)
        return {"later":bool(saved),"historyEnabled":tracking}
