"""Cache-first HTTP delivery for MIO discovery. Account and preference scoped."""
import json,threading,time,logging
from . import mio
LOG=logging.getLogger("may.mio.delivery")
LOCK=threading.Lock()
ACTIVE=set()
SLOTS=threading.BoundedSemaphore(2)
def tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS mio_delivery(uid TEXT,rev INTEGER,page INTEGER,body TEXT NOT NULL,updated INTEGER NOT NULL,attempted INTEGER NOT NULL,PRIMARY KEY(uid,rev,page))")
def load(store,uid,kind,page,row=None,refresh=False,charge=None):
    if kind not in ("today","featured","discover") or not 1<=page<=100:raise ValueError("无效信息流")
    from . import mio_market
    if kind in ("discover","featured") and mio_market.enabled():
        mio_market.schedule(store)
        return mio_market.serve(store,uid,kind,page)
    if kind in ("today","featured"):
        from . import mio_public
        return mio_public.public_feed(store,uid,kind,page,row,refresh,nonblocking=True)
    from . import mio_interests
    state=mio.preferences(store,uid);rev=state["revision"];key=(uid,rev,page)
    if page>1 or not any(mio_interests.profile(state)[i] for i in (0,1,3)):
        return mio_interests.curate({"items":[]},state)
    now=int(time.time())
    with store.db() as c:
        tables(c)
        hit=c.execute("SELECT body,updated,attempted FROM mio_delivery WHERE uid=? AND rev=? AND page=?",key).fetchone()
    data=json.loads(hit[0]) if hit and now-hit[1]<86400 else {"items":[],"total":0,"selection":"source"}
    interval=60 if refresh or not data["items"] else 600
    due=not hit or now-hit[2]>=interval
    with LOCK:
        if due and key not in ACTIVE and SLOTS.acquire(blocking=False):
            ACTIVE.add(key)
            def run():
                try:
                    with store.db() as c:
                        tables(c)
                        c.execute("INSERT INTO mio_delivery VALUES(?,?,?,?,?,?) ON CONFLICT(uid,rev,page) DO UPDATE SET attempted=excluded.attempted",(*key,json.dumps(data,ensure_ascii=False),hit[1] if hit else 0,now))
                    result=mio.personalized(store,uid,kind,page,None,refresh,charge)
                    if mio.preferences(store,uid)["revision"]!=rev:return
                    with store.db() as c:
                        c.execute("UPDATE mio_delivery SET body=?,updated=? WHERE uid=? AND rev=? AND page=?",(json.dumps(result,ensure_ascii=False),int(time.time()),*key))
                        c.execute("DELETE FROM mio_delivery WHERE uid=? AND (rev!=? OR updated<?)",(uid,rev,int(time.time())-86400))
                except Exception:LOG.exception("MIO discovery refresh failed")
                finally:
                    with LOCK:ACTIVE.discard(key);SLOTS.release()
            try:threading.Thread(target=run,daemon=True,name="mio-discover-refresh").start()
            except Exception:ACTIVE.discard(key);SLOTS.release();raise
        pending=key in ACTIVE or due
    # Apply current feedback even while the cached ranking is being refreshed.
    votes=state["votes"]
    items=[{**x,"vote":votes.get(x.get("key"),"")} for x in data.get("items",[]) if votes.get(x.get("key"))!="hide"]
    return mio_interests.curate({**data,"items":items,"updating":pending,"stale":bool(items and (pending or now-(hit[1] if hit else 0)>=600))},state)
