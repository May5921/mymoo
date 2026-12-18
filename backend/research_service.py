"""Shared public research service; no account data or separate persistence."""
import json, os, subprocess, sys, tempfile, time, logging
from pathlib import Path

LOG=logging.getLogger("may.research.service")
def tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS research_snapshots(provider TEXT PRIMARY KEY,body TEXT NOT NULL,updated INTEGER NOT NULL,attempted INTEGER NOT NULL)")

def snapshot(store):
    with store.db() as c:
        tables(c)
        hit=c.execute("SELECT body FROM research_snapshots WHERE provider='last30days'").fetchone()
    return json.loads(hit[0]) if hit else None

def refresh(store):
    engine=os.getenv("MAY_LAST30DAYS_ENGINE","").strip()
    if not engine:return
    now=int(time.time())
    with store.db() as c:
        tables(c)
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT OR IGNORE INTO research_snapshots VALUES('last30days','null',0,0)")
        if not c.execute("UPDATE research_snapshots SET attempted=? WHERE provider='last30days' AND attempted<=?",(now,now-21600)).rowcount:return
    try:
        env={k:v for k,v in os.environ.items() if k in ("PATH","HOME","LANG","LC_ALL","SSL_CERT_FILE","SSL_CERT_DIR")}
        with tempfile.TemporaryFile() as raw:
            subprocess.run([sys.executable,str(Path(engine).resolve()),"--discover",os.getenv("MAY_LAST30DAYS_DOMAIN","AI agents"),"--discover-shallow","--emit=json"],env=env,stdout=raw,timeout=240,check=True)
            raw.seek(0);body=raw.read(1048577)
        if len(body)>1048576:raise ValueError("oversized snapshot")
        data=json.loads(body)
        if not isinstance(data,dict) or data.get("kind")!="discovery" or data.get("schema_version")!="1.1" or data.get("outcome") not in ("ok","nothing-solid") or not isinstance(data.get("results"),list):raise ValueError("invalid snapshot")
        with store.db() as c:
            c.execute("UPDATE research_snapshots SET body=?,updated=? WHERE provider='last30days' AND (updated=0 OR ?)",(json.dumps(data,ensure_ascii=False),now,int(bool(data["results"]))))
    except (OSError,ValueError,subprocess.SubprocessError):
        LOG.exception("Public research refresh failed")


def lookup(store,query):
    from . import mio_public,mio
    board=mio_public.last30days_board(store)
    words=mio.terms(query)
    matches=[x for x in (board or {}).get("items",[]) if words & mio.terms(x["title"]+" "+x["summary"])]
    return {"status":(board or {}).get("status","unavailable"),"updated":(board or {}).get("updated",0),"items":[{**x,"key":mio.item_key(x)} for x in matches[:15]],"说明":"共享公共研究快照，非实时联网检索"}
