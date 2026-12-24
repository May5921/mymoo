"""Shared public rankings and durable editorial archive. No per-user ranking."""
import json, os, re, time, threading, hashlib, urllib.request
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlencode
from . import mio, feed_sources, mio_live
from .core import NoRedirect

LOCK=threading.Lock()
EDITOR_LOCK=threading.Lock()
BOARD_SPECS=[
 ("chinanews","中新热榜","https://www.chinanews.com.cn/"),
 ("baidu","百度热搜","https://top.baidu.com/board?tab=realtime"),
 ("weibo","微博热搜","https://weibo.com/ajax/side/hotSearch"),
 ("zhihu","知乎热榜","https://www.zhihu.com/api/v3/feed/topstory/hot-lists/total?limit=20"),
 ("bilibili","B站热门视频","https://api.bilibili.com/x/web-interface/popular?ps=30&pn=1"),
 ("appstore","App Store 免费榜","https://rss.marketingtools.apple.com/api/v2/cn/apps/top-free/25/apps.json"),
 ("steam","Steam 热销","https://store.steampowered.com/api/featuredcategories?cc=cn&l=schinese"),
 ("douyin","抖音热搜",""),
 ("toutiao","今日头条热榜",""),
 ("douban-group","豆瓣小组热帖",""),
 ("guokr","果壳热门",""),
 ("kuaishou","快手热榜",""),
 ("sspai","少数派",""),
 ("ithome","IT之家",""),
 ("douban","豆瓣电影热门榜","https://movie.douban.com/chart"),
]
AGG_IDS={"baidu":"baidu","weibo":"weibo","zhihu":"zhihu","douyin":"douyin","bilibili":"bilibili-ranking"}
DAILY_IDS={"baidu":"baidu","weibo":"weibo","zhihu":"zhihu","douyin":"douyin","bilibili":"bilibili","douban":"douban-movie"}
import logging
LOG=logging.getLogger("may.mio")
def fetch(url,referer=""):
    headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36","Accept":"application/json,text/html,*/*","Accept-Language":"zh-CN,zh;q=0.9,en;q=0.7"}
    if referer:headers["Referer"]=referer
    with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(url,headers=headers),timeout=5) as r:
        body=r.read(2*1024*1024+1)
    if len(body)>2*1024*1024:raise ValueError("oversized source")
    return body.decode("utf-8","replace")

def item(title,url,source,summary="",cover="",metric=""):
    if not isinstance(title,str) or not title.strip() or not mio.safe_url(url):return None
    title=feed_sources.plain(title)[:300]
    if not title:return None
    return {"id":hashlib.sha256(url.encode()).hexdigest(),"title":title,"sourceUrl":url,
        "source":source,"summary":feed_sources.plain(str(summary or ""))[:600],"publishedAt":"",
        "category":"趋势","cover":mio.safe_url(cover),"metric":str(metric or "")[:60]}

def parse_chinanews(raw,label):
    """Extract only the publisher's own visible hot-list section, never arbitrary links."""
    from html.parser import HTMLParser
    from urllib.parse import urljoin,urlsplit
    start=re.search(r">\s*中新热榜\s*<",raw)
    if not start:raise ValueError("chinanews hot-list heading missing")
    rest=raw[start.end():]
    end=re.search(r">\s*热门图片\s*<",rest)
    if not end or end.start()>100000:raise ValueError("chinanews hot-list boundary missing")
    class HotLinks(HTMLParser):
        def __init__(self):super().__init__();self.rows=[];self.link=None
        def handle_starttag(self,tag,attrs):
            if tag!="a":return
            attrs=dict(attrs);url=urljoin("https://www.chinanews.com.cn/",attrs.get("href") or "")
            try:p=urlsplit(url)
            except ValueError:return
            if p.hostname not in ("www.chinanews.com.cn","www.chinanews.com","chinanews.com.cn","chinanews.com"):return
            if not re.search(r"/20\d{2}/\d{2}-\d{2}/\d+\.shtml$",p.path):return
            self.link=(url,attrs.get("title") or "",[])
        def handle_data(self,data):
            if self.link:self.link[2].append(data)
        def handle_endtag(self,tag):
            if tag=="a" and self.link:
                url,title,parts=self.link;self.link=None
                title=title or "".join(parts)
                if len(title.strip())>=5:self.rows.append(item(title,url,label))
    parser=HotLinks();parser.feed(rest[:end.start()])
    return parser.rows[:10]

def parse_direct(key,raw,label):
    if key=="chinanews":return parse_chinanews(raw,label)
    if key=="appstore":
        data=json.loads(raw)
        return [item(x.get("name"),x.get("url"),label,x.get("artistName"),x.get("artworkUrl100")) for x in data["feed"]["results"] if isinstance(x,dict)]
    if key=="baidu":
        m=re.search(r"<!--s-data:(.*?)-->",raw,re.S)
        if not m:raise ValueError("baidu format")
        data=json.loads(m.group(1))
        rows=data["data"]["cards"][0]["content"]
        return [item(x.get("word"),x.get("url") or "https://www.baidu.com/s?"+urlencode({"wd":x.get("word","")}),label,x.get("desc"),x.get("img"),x.get("hotScore")) for x in rows if not x.get("isTop")]
    if key=="douban":
        from html.parser import HTMLParser
        class Chart(HTMLParser):
            def __init__(self):super().__init__();self.rows=[]
            def handle_starttag(self,tag,attrs):
                a=dict(attrs)
                if tag=="a" and "nbg" in a.get("class","").split() and a.get("title") and re.match(r"^https://movie\.douban\.com/subject/\d+/?",a.get("href","")):
                    self.rows.append(item(a["title"],a["href"],label))
        p=Chart();p.feed(raw);return p.rows
    data=json.loads(raw)
    if key=="weibo":
        return [item(x.get("word"),"https://s.weibo.com/weibo?"+urlencode({"q":"#"+x.get("word","")+"#"}),label,metric=x.get("raw_hot") or x.get("num")) for x in data["data"]["realtime"] if x.get("word") and not x.get("is_ad")]
    if key=="zhihu":
        return [item(t.get("title"),"https://www.zhihu.com/question/"+str(t["id"]),label,t.get("excerpt")) for x in data["data"] for t in [x.get("target",{})] if t.get("id")]
    if key=="bilibili":
        return [item(x.get("title"),"https://www.bilibili.com/video/"+x["bvid"],label,x.get("desc"),x.get("pic"),(x.get("stat") or {}).get("view")) for x in data["data"]["list"] if x.get("bvid")]
    if key=="steam":
        return [item(x.get("name"),"https://store.steampowered.com/app/"+str(x["id"])+"/",label,cover=x.get("large_capsule_image") or x.get("small_capsule_image")) for x in data["top_sellers"]["items"] if x.get("id")]
    raise ValueError("unsupported")

def aggregate(key,label,provider="newsnow"):
    from urllib.parse import urlsplit
    if provider=="newsnow":
        base=os.getenv("MAY_MIO_NEWSNOW_URL","").strip().rstrip("/")
        source=AGG_IDS.get(key)
        suffix="/api/s?"+urlencode({"id":source}) if source else ""
    else:
        base=os.getenv("MAY_MIO_DAILYHOT_URL","").strip().rstrip("/")
        source=DAILY_IDS.get(key)
        suffix="/"+source if source else ""
    if not base or not mio.safe_url(base) or not suffix:return []
    if urlsplit(base).query or urlsplit(base).fragment:return []
    data=json.loads(fetch(base+suffix))
    if not isinstance(data,dict):raise ValueError("invalid aggregator response")
    if provider=="newsnow":
        if data.get("status") not in (None,"success","cache"):raise ValueError("aggregator unavailable")
        rows=data.get("items",[])
    else:
        if data.get("code") not in (None,200):raise ValueError("aggregator unavailable")
        rows=data.get("data",[])
    if not isinstance(rows,list):raise ValueError("invalid aggregator rows")
    return [item(x.get("title"),x.get("url") or x.get("mobileUrl"),label,x.get("desc") or (x.get("extra") or {}).get("info",""),x.get("cover"),x.get("hot")) for x in rows if isinstance(x,dict)]

def read_board(spec):
    key,label,url=spec
    referers={"bilibili":"https://www.bilibili.com/","weibo":"https://weibo.com/","zhihu":"https://www.zhihu.com/","baidu":"https://top.baidu.com/"}
    # Prefer maintained operator-configured collectors; direct endpoints remain a fallback.
    attempts=[]
    if os.getenv("MAY_MIO_NEWSNOW_URL") and key in AGG_IDS:attempts.append(("newsnow",lambda:aggregate(key,label,"newsnow")))
    if os.getenv("MAY_MIO_DAILYHOT_URL") and key in DAILY_IDS:attempts.append(("dailyhot",lambda:aggregate(key,label,"dailyhot")))
    if url:attempts.append(("direct",lambda:parse_direct(key,fetch(url,referers.get(key,"")),label)))
    if key=="zhihu":attempts.append(("direct-alternate",lambda:parse_direct(key,fetch("https://www.zhihu.com/api/v3/feed/topstory/hot-list-web?limit=20&desktop=true",referers[key]),label)))
    if mio_live.enabled() and key in mio_live.HOT:
        # Independently tested aggregate, reject an old upstream timestamp.
        attempts.append(("uapis",lambda:mio_live.hotboard(key)))
    if key=="bilibili" and mio_live.enabled():
        pos=next((i for i,(provider,_) in enumerate(attempts) if provider=="direct"),len(attempts))
        attempts.insert(pos,("bilibili-public",lambda:mio_live.read("bilibili")))
    failures=[]
    for provider,reader in attempts:
        try:
            result=reader();rows,updated=result if provider=="uapis" else (result,int(time.time()));seen=set();out=[]
            for x in rows:
                if not x or x["id"] in seen:continue
                seen.add(x["id"]);out.append({**x,"rank":len(out)+1})
                if len(out)>=30:break
            if out:
                LOG.info("board=%s provider=%s count=%d",key,provider,len(out))
                return {"id":key,"title":label,"items":out,"updated":updated,"status":"live","provider":provider}
            failures.append(provider+":empty")
        except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
            # Log status/type only, never response bodies or credentials.
            failures.append(provider+":"+str(getattr(exc,"code",type(exc).__name__)))
    LOG.warning("board=%s unavailable attempts=%s",key,",".join(failures) or "no configured collector")
    return {"id":key,"title":label,"items":[],"updated":0,"status":"unavailable"}

def tables(store):
    with store.db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS mio_public_boards(id TEXT PRIMARY KEY,body TEXT NOT NULL,updated INTEGER NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS mio_editorial(day TEXT NOT NULL,id TEXT NOT NULL,body TEXT NOT NULL,position INTEGER NOT NULL,PRIMARY KEY(day,id))")
        c.execute("CREATE TABLE IF NOT EXISTS mio_public_state(name TEXT PRIMARY KEY,updated INTEGER NOT NULL)")

def board_state(store):
    tables(store)
    with store.db() as c:
        old={k:json.loads(v) for k,v in c.execute("SELECT id,body FROM mio_public_boards")}
        tick=c.execute("SELECT updated FROM mio_public_state WHERE name='boards'").fetchone()
    return old,tick[0] if tick else 0

def board_due(old,tick,refresh=False):
    return not all(k in old for k,_,_ in BOARD_SPECS) or time.time()-tick >= (60 if refresh or any(not v.get("items") for v in old.values()) else 900)

def board_view(old,pending=False):
    now=int(time.time())
    values=[]
    for key,label,_ in BOARD_SPECS:
        b=old.get(key)
        if b and b.get("items") and now-b.get("updated",0)<86400:
            values.append({**b,"status":"stale" if now-b["updated"]>=900 else b["status"]})
        elif b and not pending:values.append({**b,"items":[],"status":"unavailable"})
        else:values.append({"id":key,"title":label,"items":[],"updated":0,"status":"loading" if pending else "unavailable"})
    return values

def refresh_boards(store,old):
    """LOCK is held by caller; commit each result immediately, not after the slowest source."""
    try:
        with ThreadPoolExecutor(max_workers=7) as pool:
            futures={pool.submit(read_board,spec):spec for spec in BOARD_SPECS}
            for f in as_completed(futures):
                key,label,_=futures[f]
                try:b=f.result()
                except Exception:
                    LOG.exception("MIO board refresh failed: %s",key)
                    b={"id":key,"title":label,"items":[],"updated":0,"status":"unavailable"}
                previous=old.get(key,{})
                now=int(time.time())
                if not b["items"] and previous.get("items") and now-previous["updated"]<86400:
                    b={**previous,"status":"stale"}
                with store.db() as c:
                    c.execute("INSERT OR REPLACE INTO mio_public_boards VALUES(?,?,?)",(key,json.dumps(b,ensure_ascii=False),now))
        with store.db() as c:c.execute("INSERT OR REPLACE INTO mio_public_state VALUES('boards',?)",(int(time.time()),))
    finally:LOCK.release()

def boards(store,refresh=False,nonblocking=False):
    old,tick=board_state(store)
    if board_due(old,tick,refresh) and LOCK.acquire(blocking=False):
        try:old,tick=board_state(store)
        except Exception:LOCK.release();raise
        if not board_due(old,tick,refresh):LOCK.release()
        elif nonblocking:
            try:threading.Thread(target=refresh_boards,args=(store,old),daemon=True,name="mio-boards-refresh").start()
            except Exception:LOCK.release();raise
        else:refresh_boards(store,old)
    # Reading the snapshot never waits on upstream requests.
    old,_=board_state(store)
    return board_view(old,LOCK.locked())

def editorial_day():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()

def collect_editorial(store,row=None):
    tables(store);day=editorial_day()
    if not EDITOR_LOCK.acquire(blocking=False):return
    try:
        with store.db() as c:
            if c.execute("SELECT 1 FROM mio_editorial WHERE day=? LIMIT 1",(day,)).fetchone():return
            tick=c.execute("SELECT updated FROM mio_public_state WHERE name='editorial_attempt'").fetchone()
            if tick and time.time()-tick[0]<1800:return
            c.execute("INSERT OR REPLACE INTO mio_public_state VALUES('editorial_attempt',?)",(int(time.time()),))
            seen={k for k, in c.execute("SELECT DISTINCT id FROM mio_editorial")}
        # Actual dated RSS previews; no paywall bypass or arbitrary URL fetching.
        from . import mio_tavily
        extra=mio_tavily.cached(store)
        first=feed_sources.feed("today",1,extra) if extra else feed_sources.feed("today",1)
        rows=list(first["items"])
        if first["total"]>20:rows+=(feed_sources.feed("today",2,extra) if extra else feed_sources.feed("today",2))["items"]
        candidates=[];keys=set()
        for x in rows:
            key=mio.item_key(x)
            if not key or key in seen or key in keys or len(x.get("summary",""))<60:continue
            keys.add(key);candidates.append({**x,"summary":x["summary"][:600],"archiveDay":day,"key":key})
        if not candidates:return
        chosen=mio.rank(row,"公共精选杂志：面向普通读者，优先深度人文、生活、科学、社会观察和实用知识。排除营销、标题党、短新闻、重复事件。选择值得长期阅读的文章，最多5篇。",candidates,[],[])
        if chosen is None:
            # No AI result: transparent source-based fallback, diversify publishers.
            chosen=[];sources=set()
            for x in sorted(candidates,key=lambda x:len(x["summary"]),reverse=True):
                if x["source"] in sources:continue
                sources.add(x["source"]);chosen.append({**x,"editorialMode":"source"})
                if len(chosen)>=5:break
        with store.db() as c:
            c.executemany("INSERT OR IGNORE INTO mio_editorial VALUES(?,?,?,?)",[(day,x["key"],json.dumps({**x,"editorialMode":x.get("editorialMode","ai")},ensure_ascii=False),i) for i,x in enumerate(chosen[:5])])
    except (OSError,ValueError,mio.Unavailable):return
    finally:EDITOR_LOCK.release()

EDITOR_SCHEDULE=threading.Lock()
def schedule_editorial(store,row):
    with store.db() as c:
        tick=c.execute("SELECT updated FROM mio_public_state WHERE name='editorial_attempt'").fetchone()
    if EDITOR_LOCK.locked() or EDITOR_SCHEDULE.locked():return True
    if tick and time.time()-tick[0]<1800:return False
    if not EDITOR_SCHEDULE.acquire(blocking=False):return True
    def run():
        try:collect_editorial(store,row)
        finally:EDITOR_SCHEDULE.release()
    try:threading.Thread(target=run,daemon=True,name="mio-editorial-refresh").start()
    except Exception:EDITOR_SCHEDULE.release();raise
    return True

def editorial(store,page,row=None,nonblocking=False):
    tables(store)
    if page==1 and not nonblocking:collect_editorial(store,row)
    with store.db() as c:
        total=c.execute("SELECT count(*) FROM mio_editorial").fetchone()[0]
        rows=c.execute("SELECT body FROM mio_editorial ORDER BY day DESC,position LIMIT 20 OFFSET ?",((page-1)*20,)).fetchall()
    return {"contract":"mio-public-v1","items":[json.loads(x[0]) for x in rows],"total":total,"selection":"editorial"}

def _parse_discovery_snapshot(data, domain=""):
    if not isinstance(data, dict) or data.get("kind") != "discovery" or data.get("schema_version") != "1.1":
        return 0, []
    stamp = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        return 0, []
    updated = int(stamp.timestamp())
    if updated > time.time() + 300:
        return 0, []
    if data.get("outcome") != "ok" or not isinstance(data.get("results"), list):
        return updated, []
    seen = set()
    items = []
    effective_domain = (domain or (data.get("domain") if isinstance(data.get("domain"), str) else "")).strip()[:80]
    for topic in data["results"][:30]:
        if not isinstance(topic, dict):
            continue
        rank = topic.get("rank")
        name = topic.get("name")
        urls = topic.get("evidence_urls")
        if type(rank) is not int or rank < 1 or rank in seen or not isinstance(name, str) or not name.strip() or not isinstance(urls, list):
            continue
        url = next((mio.safe_url(u) for u in urls if mio.safe_url(u)), "")
        if not url:
            continue
        summary = topic.get("why_spiking", "")
        if not isinstance(summary, str):
            summary = ""
        seen.add(rank)
        entry = {
            "id": hashlib.sha256(("last30days:" + name + ":" + url).encode()).hexdigest(),
            "title": name[:300],
            "summary": summary[:3000],
            "sourceUrl": url,
            "source": "Last30days",
            "publishedAt": "",
            "category": "趋势",
            "cover": "",
            "rank": rank,
            "evidenceUrls": list(dict.fromkeys(mio.safe_url(u) for u in urls if mio.safe_url(u)))[:12],
        }
        if effective_domain:
            entry["domain"] = effective_domain
        items.append(entry)
    items.sort(key=lambda x: x["rank"])
    return updated, items


def last30days_board(store=None):
    """Read operator-produced discovery snapshot(s); never run research in a request."""
    import os
    from . import research_service

    path = os.getenv("MAY_LAST30DAYS_SNAPSHOT", "").strip()
    db_snapshots = research_service.snapshots(store) if store is not None else []
    if not db_snapshots and not path and not os.getenv("MAY_LAST30DAYS_ENGINE"):
        return None
    board = {"id": "last30days", "title": "综合趋势 · Last30days", "items": [], "updated": 0, "status": "unavailable"}
    try:
        merged = []
        domains = []
        latest_updated = 0
        seen_ids = set()
        if db_snapshots:
            for snap in db_snapshots:
                updated, items = _parse_discovery_snapshot(snap["data"], snap["domain"])
                if updated > latest_updated:
                    latest_updated = updated
                if snap["domain"] and snap["domain"] not in domains:
                    domains.append(snap["domain"])
                for x in items:
                    if x["id"] in seen_ids:
                        continue
                    seen_ids.add(x["id"])
                    merged.append(x)
            # Re-rank deterministically only when merging multiple domain snapshots.
            if len(db_snapshots) > 1:
                merged.sort(key=lambda x: x["rank"])
                for idx, x in enumerate(merged[:40], 1):
                    x["rank"] = idx
                merged = merged[:40]
        elif path:
            with open(path, "rb") as f:
                raw = f.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                return board
            latest_updated, merged = _parse_discovery_snapshot(json.loads(raw))
        else:
            return board
        board["updated"] = latest_updated
        if domains:
            board["domains"] = domains
        board["items"] = merged
        if merged:
            board["status"] = "stale" if time.time() - latest_updated > 86400 else "live"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        pass
    return board


def public_feed(store,uid,kind,page,row=None,refresh=False,nonblocking=False):
    if kind=="today":
        values=boards(store,refresh,nonblocking)
        trend=last30days_board(store)
        if trend is not None:values=[*values,trend]
        data={"contract":"mio-public-v1","boards":values,"items":[x for b in values for x in b["items"]],"selection":"public","total":sum(len(b["items"]) for b in values),"updating":LOCK.locked()}
    else:
        data=editorial(store,page,row,nonblocking)
        if nonblocking and page==1:
            with store.db() as c:
                exists=c.execute("SELECT 1 FROM mio_editorial WHERE day=? LIMIT 1",(editorial_day(),)).fetchone()
            if not exists:
                data["updating"]=schedule_editorial(store,row)
    items=[]
    for x in data["items"]:
        key=mio.item_key(x)
        if key:items.append({**x,"key":key})
    with store.db() as c:
        c.executemany("INSERT INTO mio_articles VALUES(?,?,?,?) ON CONFLICT(uid,id) DO UPDATE SET body=excluded.body,updated=excluded.updated",[(uid,x["key"],json.dumps(x,ensure_ascii=False),int(time.time()*1000)) for x in items])
    with store.db() as c:
        c.execute("DELETE FROM mio_articles WHERE uid=? AND id NOT IN (SELECT id FROM mio_articles WHERE uid=? ORDER BY updated DESC LIMIT 1000)",(uid,uid))
    data["items"]=items
    if kind=="today":
        data["boards"]=[{**b,"items":[{**x,"key":mio.item_key(x)} for x in b["items"]]} for b in data["boards"]]
    return data

def run_worker(store,row):
    """One shared refresh loop; no per-account model calls."""
    while True:
        try:
            boards(store,nonblocking=True)
            mio_live.collect()
            from . import mio_tavily
            mio_tavily.warm(store)
            from . import research_service
            research_service.refresh(store)
            from . import mio_market
            if mio_market.enabled():mio_market.collect(store)
            else:collect_editorial(store,row)
        except Exception:
            import logging
            logging.exception("MIO background collection failed")
        time.sleep(900)
