"""Market-backed discovery and historical recommendations. No model calls."""
import json,os,time,threading,logging,math,re
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import quote,urlsplit
from . import mio,mio_live,mio_quality
LOG=logging.getLogger("may.mio.market")
LOCK=threading.Lock()
CST=timezone(timedelta(hours=8))
def enabled():return os.getenv("MAY_MIO_MARKET","1" if os.getenv("MAY_MIO_PUBLIC_SOURCES")=="1" else "0")=="1" and mio_live.enabled()
def day():return datetime.now(CST).date().isoformat()
def tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS mio_market(id TEXT PRIMARY KEY,body TEXT NOT NULL,source TEXT NOT NULL,score REAL NOT NULL,first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS mio_market_score ON mio_market(score DESC,last_seen DESC)")
    c.execute("CREATE TABLE IF NOT EXISTS mio_market_state(name TEXT PRIMARY KEY,tick INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS mio_market_observed(day TEXT,id TEXT,body TEXT NOT NULL,score REAL NOT NULL,PRIMARY KEY(day,id))")
    c.execute("CREATE TABLE IF NOT EXISTS mio_market_daily(day TEXT,id TEXT,body TEXT NOT NULL,score REAL NOT NULL,PRIMARY KEY(day,id))")
def eligible(x):
    if not isinstance(x,dict) or not x.get("title") or not mio.item_key(x):return False
    p=urlsplit(x["sourceUrl"])
    if p.scheme!="https" or p.username or p.password:return False
    return not re.search(r"抽奖|领红包|博彩|赌博|成人直播|成人视频|加微信|私信领取",x["title"])
def source_group(x):
    host=urlsplit(x["sourceUrl"]).hostname or ""
    for h,s in (("bilibili.com","B站"),("wikipedia.org","维基百科"),("zhihu.com","知乎"),("douban.com","豆瓣"),("weibo.com","微博"),("x.com","X"),("github.com","GitHub")):
        if host==h or host.endswith("."+h):return s
    return host.removeprefix("www.")
def metric(x,kind,value):
    if type(value) is int and value>=0:
        x.update(metric=str(value),metricKind=kind,metricValue=value)
    return x
def observed(x,rank,period="",kind="榜单排名"):
    # Source rank is evidence; never invent click counts or compare raw counts across platforms.
    y=dict(x,marketRank=rank,marketEvidence=kind,marketPeriod=period)
    return y
def bili_week(data):
    if data.get("code")!=0:raise ValueError("weekly source rejected")
    rows=data["data"]["list"];out=[]
    for i,x in enumerate(rows[:35]):
        b=x.get("bvid","")
        if not re.fullmatch(r"BV[0-9A-Za-z]{10}",b):continue
        y=mio_live.make(x.get("title"),"https://www.bilibili.com/video/"+b,"B站 · 每周必看",x.get("desc"),x.get("pubdate"),"视频",x.get("pic"))
        if y:
            metric(y,"播放", (x.get("stat") or {}).get("view"))
            out.append(observed(y,i+1,kind="每周必看入选"))
    # Weekly selection order is not an official rank. Sort measured views.
    out.sort(key=lambda x:x.get("metricValue",-1),reverse=True)
    for i,x in enumerate(out):
        if x.get("metricKind")=="播放":
            x["marketRank"]=i+1
            x["marketEvidence"]="每周必看 · 本期播放排序"
        else:
            x.pop("marketRank",None)
    return out
def wiki_month(data,period):
    rows=data["items"][0]["articles"];out=[]
    for x in rows[:100]:
        name=x.get("article","");rank=x.get("rank")
        if not isinstance(name,str) or not name or ":" in name or re.search(r"^(Main_Page|首页|首頁|Wikipedia|维基百科|維基百科|特殊|Special|[0-9]{4}年[0-9]+月)$",name,re.I):continue
        if type(rank) is not int or rank<1:continue
        y=mio_live.make(name.replace("_"," "),"https://zh.wikipedia.org/wiki/"+quote(name,safe=""),"中文维基百科","该条目曾进入中文维基百科月度阅读排行。","","知识")
        if y:
            metric(y,"月阅读",x.get("views"));out.append(observed(y,rank,period,"月度阅读排行"))
        if len(out)>=20:break
    return out
def score(x):
    # Rank and repeat appearances are comparable only after source normalization.
    r=x.get("marketRank")
    if type(r) is int and r>0:return 1/(1+math.log(max(1,r)))
    appearances=x.get("archiveCount",0)
    if type(appearances) is int and appearances>0:return .32+min(.22,.06*math.log2(appearances+1))
    return .22 if x.get("marketEvidence")=="每周必看入选" else .12
def put(store,rows):
    now=int(time.time())
    with store.db() as c:
        tables(c)
        for x in rows:
            if not eligible(x):continue
            key=mio.item_key(x);group=source_group(x)
            if x.get("marketPeriod")==day() and x.get("marketEvidence"):
                c.execute("INSERT INTO mio_market_observed VALUES(?,?,?,?) ON CONFLICT(day,id) DO UPDATE SET body=CASE WHEN excluded.score>=score THEN excluded.body ELSE body END,score=max(score,excluded.score)",(day(),key,json.dumps({**x,"key":key},ensure_ascii=False),score(x)))
            old=c.execute("SELECT body,score FROM mio_market WHERE id=?",(key,)).fetchone()
            if old:
                prev=json.loads(old[0])
                # Keep measured metrics and true publication date when a later feed omits them.
                # Never let a historical import or ordinary RSS replace fresher ranked evidence.
                if prev.get("marketEvidence") and (not x.get("marketEvidence") or (x.get("sourceArchive") and not prev.get("sourceArchive"))):
                    x={**x,**prev,**({"archiveDates":x["archiveDates"],"sourceArchive":x["sourceArchive"]} if x.get("archiveDates") else {})}
                if prev.get("marketPeriod","").startswith("第") or re.fullmatch(r"\d{4}-\d{2}",prev.get("marketPeriod","")):
                    x["historicalPeriod"]=prev["marketPeriod"]
                elif prev.get("historicalPeriod"):x["historicalPeriod"]=prev["historicalPeriod"]
                if prev.get("archiveDates") or x.get("archiveDates"):
                    dates=sorted(set(prev.get("archiveDates",[])+x.get("archiveDates",[])),reverse=True)
                    x.update(archiveDates=dates,archiveCount=len(dates),historicalPeriod=dates[0],sourceArchive=x.get("sourceArchive") or prev.get("sourceArchive"))
                if prev.get("metricKind") and not x.get("metricKind"):
                    x={**x,**{k:prev[k] for k in ("metric","metricKind","metricValue") if k in prev}}
                if not x.get("publishedAt") and prev.get("publishedAt"):x["publishedAt"]=prev["publishedAt"]
            c.execute("INSERT INTO mio_market VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,score=max(mio_market.score,excluded.score),last_seen=excluded.last_seen",(key,json.dumps({**x,"key":key},ensure_ascii=False),group,score(x),now,now))
        c.execute("DELETE FROM mio_market WHERE last_seen<? OR id NOT IN (SELECT id FROM mio_market ORDER BY last_seen DESC,score DESC LIMIT 2500)",(now-190*86400,))
def claim(store,name,seconds):
    with store.db() as c:
        tables(c);c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT tick FROM mio_market_state WHERE name=?",(name,)).fetchone()
        now=int(time.time())
        if row and now-row[0]<seconds:return False
        c.execute("INSERT OR REPLACE INTO mio_market_state VALUES(?,?)",(name,now));return True
def public_archive_rows(data,platform,stamp):
    specs={"sspai":("少数派","生活与实用",r"https://sspai\.com/post/\d+"),"36kr":("36氪","商业与社会",r"https://36kr\.com/p/\d+"),"bilibili":("B站","视频",r"https://b23\.tv/(BV[0-9A-Za-z]{10})"),"weread":("微信读书","阅读",r"https://weread\.qq\.com/web/bookDetail/[0-9a-zA-Z]+")}
    if platform not in specs or not isinstance(data,list):return []
    label,category,pattern=specs[platform];rows=[]
    for raw in data[:100]:
        if not isinstance(raw,dict):continue
        url=raw.get("url","")
        match=re.fullmatch(pattern,url) if isinstance(url,str) else None
        if not match:continue
        if platform=="bilibili":url="https://www.bilibili.com/video/"+match[1]
        y=mio_live.make(raw.get("title"),url,label,"","","", "")
        if not y or not eligible(y):continue
        if platform in ("sspai","36kr") and re.search(r"MCP|Harness|CUDA|LLM|GitHub|编译器|内核|量化模型|SDK|代码框架|芯片架构|硬氪首发",y["title"],re.I):continue
        y.update(category=category,marketEvidence="历史热门入选",marketPeriod=stamp,historicalPeriod=stamp,archiveCount=1,archiveDates=[stamp],sourceArchive="https://github.com/cxyfreedom/website-hot-hub/blob/main/raw/"+platform+"/"+stamp+".json")
        rows.append(y)
        if len(rows)>=24:break
    return rows

def backfill_public_archives(store):
    # Only fixed public archives. Each run samples up to three dates; keep a persisted cursor.
    if not claim(store,"public_archive_fetch",21600):return
    from concurrent.futures import ThreadPoolExecutor
    with store.db() as c:
        hit=c.execute("SELECT tick FROM mio_market_state WHERE name='public_archive_cursor'").fetchone()
    offset=(hit[0] if hit else 1)%30 or 1
    dates=[(datetime.now(CST).date()-timedelta(days=i)).isoformat() for i in range(offset,min(offset+3,31))]
    tasks=[(p,d) for p in ("sspai","36kr","bilibili","weread") for d in dates]
    def one(task):
        p,d=task
        try:
            raw=mio_live.fetch_json("https://raw.githubusercontent.com/cxyfreedom/website-hot-hub/main/raw/"+p+"/"+d+".json")
            return public_archive_rows(raw,p,d)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):return []
    with ThreadPoolExecutor(max_workers=3) as pool:rows=[x for group in pool.map(one,tasks) for x in group]
    if rows:
        put(store,rows)
        with store.db() as c:c.execute("INSERT OR REPLACE INTO mio_market_state VALUES('public_archive_cursor',?)",((offset+3)%30 or 1,))
        LOG.warning("MIO public archives: %d candidates from %d dates",len(rows),len(dates))

def backfill(store):
    # Backfill five weekly selections at a time, across six months.
    if not claim(store,"history",21600):return
    try:
        data=mio_live.fetch_json("https://api.bilibili.com/x/web-interface/popular/series/list")
        if data.get("code")!=0:raise ValueError("weekly list rejected")
        with store.db() as c:
            hit=c.execute("SELECT tick FROM mio_market_state WHERE name='weekly_cursor'").fetchone()
        offset=(hit[0] if hit else 0)%26
        ordered=sorted(data["data"]["list"],key=lambda x:x.get("number",0),reverse=True)
        done=False
        for row in ordered[offset:min(26,offset+5)]:
            n=row.get("number")
            if type(n) is not int or n<1:continue
            try:
                rows=bili_week(mio_live.fetch_json("https://api.bilibili.com/x/web-interface/popular/series/one?number="+str(n)))
                for x in rows:x["marketPeriod"]="第"+str(n)+"期"
                put(store,rows);done=done or bool(rows)
            except (OSError,ValueError,KeyError,TypeError,AttributeError):continue
        if done:
            with store.db() as c:c.execute("INSERT OR REPLACE INTO mio_market_state VALUES('weekly_cursor',?)",((offset+5)%26,))
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:LOG.warning("weekly history: %s",type(e).__name__)
    if not claim(store,"wiki_history",86400):return
    month=datetime.now(CST).date().replace(day=1)
    for _ in range(6):
        month=(month-timedelta(days=1)).replace(day=1)
        period=month.strftime("%Y-%m")
        try:put(store,wiki_month(mio_live.fetch_json("https://wikimedia.org/api/rest_v1/metrics/pageviews/top/zh.wikipedia/all-access/"+month.strftime("%Y/%m")+"/all-days"),period))
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:LOG.warning("wiki history %s: %s",period,type(e).__name__)
SEED_LOCK=threading.Lock()
def import_seed(store):
    # Bundled metadata only: no fabricated dates, popularity counts or copied article bodies.
    with SEED_LOCK:
        with store.db() as c:
            tables(c)
            if c.execute("SELECT 1 FROM mio_market_state WHERE name='seed_20261214_v2'").fetchone():return
        rows=[]
        for name in ("mio_seed_recent.json","mio_seed_older.json","mio_seed_broad.json"):
            data=json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))
            for raw in data["items"]:
                row=mio_live.make(raw["title"],raw["sourceUrl"],raw["source"],raw["summary"],"",raw["category"],raw["cover"])
                if row:
                    row.update({k:raw[k] for k in ("marketEvidence","marketPeriod","historicalPeriod","archiveCount","archiveDates","sourceArchive")})
                    rows.append(row)
        put(store,rows)
        with store.db() as c:c.execute("INSERT OR REPLACE INTO mio_market_state VALUES('seed_20261214_v2',?)",(int(time.time()),))
        LOG.warning("MIO historical seed imported: %d unique links",len({x["sourceUrl"] for x in rows}))

def collect(store):
    from . import mio_public,feed_sources,mio_tavily
    if not enabled() or not LOCK.acquire(blocking=False):return
    try:
        import_seed(store)
        if not claim(store,"live",600):return
        archive(store)
        boards,_=mio_public.board_state(store)
        for b in boards.values():
            if not b.get("items") or b.get("status")!="live":continue
            if time.time()-b.get("updated",0)>10800:continue
            if b["id"] not in ("bilibili","zhihu","douban-group","chinanews","guokr","sspai","ithome","toutiao"):continue
            rows=[]
            for i,x in enumerate(b["items"][:25]):
                observed_day=datetime.fromtimestamp(b["updated"],CST).date().isoformat()
                y=observed(x,i+1,observed_day,"来源热榜")
                if b["id"]=="bilibili" and b.get("provider") in ("direct","bilibili-public") and str(x.get("metric","")).isdigit():metric(y,"播放",int(x["metric"]))
                rows.append(y)
            put(store,rows)
        # Native popularity feeds have actual source order. Ordinary RSS/search is supplementary.
        native=[];ranks={}
        for x in mio_live.collect():
            y=dict(x)
            if y.get("source")=="B站" and str(y.get("metric","")).isdigit():metric(y,"播放",int(y["metric"]))
            if y.get("metricKind")=="播放" and 0<=time.time()-y.get("sourceFetchedAt",0)<7200:
                g=source_group(y);ranks[g]=ranks.get(g,0)+1
                y=observed(y,ranks[g],datetime.fromtimestamp(y["sourceFetchedAt"],CST).date().isoformat(),"热门视频")
            native.append(y)
        put(store,native)
        try:
            for page in range(1,5):
                data=feed_sources.feed("discover",page,mio_tavily.cached(store))
                put(store,data["items"])
                if page*20>=data["total"]:break
        except (OSError,ValueError,mio.Unavailable):pass
        backfill_public_archives(store)
        backfill(store)
        archive(store)
    except Exception:LOG.exception("market collection failed")
    finally:LOCK.release()
def diverse(rows):
    groups={}
    for x in rows:groups.setdefault(source_group(x),[]).append(x)
    return [g[i] for i in range(max((len(g) for g in groups.values()),default=0)) for g in groups.values() if i<len(g)]
def archive(store):
    # Recover all completed observed days after downtime, not only yesterday.
    today=day();now=datetime.now(timezone.utc)
    with store.db() as c:
        tables(c)
        dates=[d for d, in c.execute("SELECT DISTINCT day FROM mio_market_observed WHERE day<? ORDER BY day",(today,))]
        for stamp in dates:
            if c.execute("SELECT 1 FROM mio_market_daily WHERE day=?",(stamp,)).fetchone():continue
            candidates=[json.loads(body) for body, in c.execute("SELECT body FROM mio_market_observed WHERE day=? ORDER BY score DESC LIMIT 600",(stamp,))]
            candidates=[x for x in candidates if mio_quality.evidence(x)!="unverified"]
            selected=mio_quality.select(candidates,source_group,now,mode="featured",size=12)[:12]
            for x in selected:
                c.execute("INSERT OR IGNORE INTO mio_market_daily VALUES(?,?,?,?)",(stamp,x["key"],json.dumps(x,ensure_ascii=False),score(x)))
        c.execute("DELETE FROM mio_market_observed WHERE day<?",((datetime.now(CST).date()-timedelta(days=7)).isoformat(),))
def serve(store,uid,kind,page):
    import_seed(store)
    state=mio.preferences(store,uid);votes=state["votes"]
    with store.db() as c:
        tables(c)
        now=datetime.now(timezone.utc)
        if kind=="featured":
            historical=[json.loads(b) for b, in c.execute("SELECT body FROM mio_market WHERE score>.12 ORDER BY score DESC,last_seen DESC LIMIT 2500")]
            historical=[x for x in historical if x.get("marketEvidence") and (x.get("historicalPeriod") or x.get("marketPeriod","").startswith("第") or re.fullmatch(r"\d{4}-\d{2}",x.get("marketPeriod","")))]
            historical=[x for x in historical if votes.get(x["key"])!="hide"]
            daily=[{**json.loads(b),"archiveDay":d} for d,b in c.execute("SELECT day,body FROM mio_market_daily ORDER BY day DESC,score DESC LIMIT 500")]
            rows=daily+[{**x,"archiveDay":"历史精选"} for x in mio_quality.select(historical,source_group,now,mode="featured")]
        else:
            rows=[json.loads(b) for b, in c.execute("SELECT body FROM mio_market ORDER BY score DESC,last_seen DESC LIMIT 2500")]
            # Discover is also the recommendation feed. Include retained daily
            # selections even after their live candidates have aged out.
            present={x["key"]:x for x in rows}
            for stamp,body in c.execute("SELECT day,body FROM mio_market_daily ORDER BY day DESC,score DESC LIMIT 500"):
                archived=json.loads(body)
                key=archived["key"]
                if key in present:
                    present[key].setdefault("archiveDay",stamp)
                else:
                    archived["archiveDay"]=stamp
                    present[key]=archived
                    rows.append(archived)
            from .context import terms
            interest=terms(state["brief"])
            liked=terms(" ".join(t+" "+cat for t,cat in c.execute("SELECT title,category FROM mio_feedback WHERE uid=? AND vote='like' ORDER BY updated DESC LIMIT 20",(uid,))))
            rows=[x for x in rows if votes.get(x["key"])!="hide"]
            rows=mio_quality.select(rows,source_group,now,interest,liked)
        seen=set();out=[]
        for x in mio_quality.dedup([x for x in rows if votes.get(x["key"])!="hide"]):
            k=x["key"]
            if k in seen:continue
            seen.add(k);out.append({**x,"vote":votes.get(k,""),"topic":mio_quality.topic(x),"evidenceKind":mio_quality.evidence(x)})
        shown=out[(page-1)*20:page*20]
        c.executemany("INSERT INTO mio_articles VALUES(?,?,?,?) ON CONFLICT(uid,id) DO UPDATE SET body=excluded.body,updated=excluded.updated",[(uid,x["key"],json.dumps(x,ensure_ascii=False),int(time.time()*1000)) for x in shown])
        c.execute("DELETE FROM mio_articles WHERE uid=? AND id NOT IN (SELECT id FROM mio_articles WHERE uid=? ORDER BY updated DESC LIMIT 1000)",(uid,uid))
    return {"items":shown,"total":len(out),"evidenceTotal":sum(mio_quality.evidence(x)!="unverified" for x in out),"selection":"editorial" if kind=="featured" else "market","updating":not out and LOCK.locked()}
def schedule(store):
    if not enabled() or LOCK.locked():return
    with store.db() as c:
        tables(c);tick=c.execute("SELECT tick FROM mio_market_state WHERE name='live'").fetchone()
    if tick and time.time()-tick[0]<600:return
    threading.Thread(target=collect,args=(store,),daemon=True,name="mio-market").start()
