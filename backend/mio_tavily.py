"""Bounded Tavily discovery; never sends personal notes or raw preference text."""
import json,os,re,time,logging,urllib.request
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit
from .core import NoRedirect
from . import mio_live,feed_sources,research
LOG=logging.getLogger("may.mio.search")
TOPICS=(
 ("AI","最新 AI 模型 人工智能 开源 工具",("ai","人工智能","模型","deepseek","chatgpt","gemini")),
 ("开源","new open source projects developer tools GitHub",("github","开源","编程","开发","代码")),
 ("设计","UI UX 产品设计 优秀案例 设计资源",("设计","ui","ux","审美","建筑")),
 ("生活","生活技巧 消费 实用工具 优质文章",("生活","穿搭","美食","消费","健身")),
 ("科学","latest science research discoveries technology",("科学","科研","论文","科普","学术")),
 ("文化","电影 动漫 书籍 历史 文化 有趣发现",("电影","动漫","历史","哲学","文化")),
 ("游戏","游戏 Steam 新作 免费游戏 更新",("游戏","steam","王者","电竞")),
 ("资源","免费资源 实用网站 学习工具 独立开发",("免费","资源","学习","英语","副业","考研")),
 ("社会","社会 民生 深度报道 新鲜资讯",("新闻","社会","地理","职场")),
 ("社交","interesting public posts site:x.com",("twitter","推特","社交","x.com","x ")),
 ("体育","体育 足球 篮球 热门赛事 资讯",("体育","足球","篮球")),
)
def enabled():
    return os.getenv("MAY_MIO_TAVILY","0")=="1" and bool(key())
def key():
    return os.getenv("TAVILY_KEY","") or os.getenv("TAVILY_API_KEY","")
def limit(name,default,maximum):
    try:return max(0,min(maximum,int(os.getenv(name,str(default)))))
    except ValueError:return default
def day():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()
def tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS mio_tavily_budget(day TEXT,kind TEXT,used INTEGER NOT NULL,PRIMARY KEY(day,kind))")
    c.execute("CREATE TABLE IF NOT EXISTS mio_tavily_cache(topic TEXT PRIMARY KEY,body TEXT NOT NULL,attempted INTEGER NOT NULL,updated INTEGER NOT NULL)")
def reserve(c,kind,cap):
    if cap is None:return True
    stamp=day()
    c.execute("DELETE FROM mio_tavily_budget WHERE day<?",(stamp,))
    c.execute("INSERT OR IGNORE INTO mio_tavily_budget VALUES(?,?,0)",(stamp,kind))
    return bool(c.execute("UPDATE mio_tavily_budget SET used=used+1 WHERE day=? AND kind=? AND used<?",(stamp,kind,cap)).rowcount)
def call(endpoint,payload):
    if endpoint not in ("search","extract"):raise ValueError("invalid Tavily endpoint")
    req=urllib.request.Request("https://api.tavily.com/"+endpoint,data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key(),"Content-Type":"application/json","Accept":"application/json"},method="POST")
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as r:
        raw=r.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError("oversized Tavily response")
    data=json.loads(raw)
    if not isinstance(data,dict):raise ValueError("invalid response")
    return data
def normalize(data,topic):
    out=[];seen=set()
    for x in data.get("results",[])[:8]:
        if not isinstance(x,dict):continue
        # Strip tracking parameters, retain meaningful query parameters only for ordinary links.
        from urllib.parse import parse_qsl,urlencode,urlunsplit
        url=mio_live.safe(x.get("url"))
        if not url:continue
        try:
            p=urlsplit(url)
            if p.scheme!="https" or p.port not in (None,443):continue
            query=urlencode([(k,v) for k,v in parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid","gclid")])
            url=urlunsplit(("https",p.hostname,p.path or "/",query,""))
        except ValueError:continue
        if not research.public_url(url.split("?")[0]) or url in seen:continue
        if topic=="社交" and not (mio_live.embed(url) or {}).get("embedProvider")=="x":continue
        published=feed_sources.parse_date(x.get("published_date") or "")
        if published and published>datetime.now(timezone.utc).isoformat():published=""
        y=mio_live.make(x.get("title"),url,p.hostname,x.get("content"),published,topic,searchProvider="Tavily")
        if y:seen.add(url);out.append(y)
    return out
def topic_rows(store,topic):
    if not enabled():return []
    query=next((q for t,q,_ in TOPICS if t==topic),None)
    if not query:return []
    now=int(time.time());cap=limit("MAY_MIO_TAVILY_SEARCH_DAILY",0,1000000) if os.getenv("MAY_MIO_TAVILY_SEARCH_DAILY") else None
    with store.db() as c:
        tables(c);c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT body,attempted,updated FROM mio_tavily_cache WHERE topic=?",(topic,)).fetchone()
        prior=json.loads(old[0]) if old and now-old[2]<172800 else []
        if old and now-old[1]<21600:return prior
        if not reserve(c,"search",cap):return prior
        c.execute("INSERT INTO mio_tavily_cache VALUES(?,?,?,?) ON CONFLICT(topic) DO UPDATE SET attempted=excluded.attempted",(topic,json.dumps(prior,ensure_ascii=False),now,old[2] if old else 0))
    try:
        data=call("search",{"query":query,"search_depth":"basic","max_results":8,"time_range":"week","include_answer":False,"include_raw_content":False,"auto_parameters":False})
        rows=normalize(data,topic)
    except (OSError,ValueError,TypeError,AttributeError,KeyError) as e:
        LOG.warning("Tavily discovery %s: %s",topic,type(e).__name__);return prior
    if not rows:return prior
    with store.db() as c:
        c.execute("UPDATE mio_tavily_cache SET body=?,updated=? WHERE topic=?",(json.dumps(rows,ensure_ascii=False),int(time.time()),topic))
    return rows
def cached(store,topics=None):
    if not enabled():return []
    with store.db() as c:
        tables(c)
        groups={t:json.loads(body) for t,body in c.execute("SELECT topic,body FROM mio_tavily_cache WHERE updated>=?",(int(time.time())-172800,))}
    ordered=[groups[t] for t in (topics or [x[0] for x in TOPICS]) if t in groups]
    return [g[i] for i in range(8) for g in ordered if len(g)>i]
def warm(store):
    if not enabled():return
    # Six-hour slots rotate two public topics; cached and budget-limited across restarts.
    slot=int(time.time())//21600
    for i in (0,1):topic_rows(store,TOPICS[(slot*2+i)%len(TOPICS)][0])
def matching(brief):
    # No raw preference, conversation, identifiers or personal information sent to Tavily.
    b=brief.lower()
    return [t for t,_,aliases in TOPICS if any(a in b for a in aliases)][:3]
def personal(store,brief):
    topics=matching(brief)
    if not topics:return []
    # One query per discovery refresh at most; other topic results are cached.
    if enabled():topic_rows(store,topics[int(time.time())//21600%len(topics)])
    return cached(store,topics)
def extract(store,url):
    if not enabled() or research.public_url(url)!=url:return None
    with store.db() as c:
        tables(c);c.execute("BEGIN IMMEDIATE")
        if not reserve(c,"extract",limit("MAY_MIO_TAVILY_EXTRACT_DAILY",0,1000000) if os.getenv("MAY_MIO_TAVILY_EXTRACT_DAILY") else None):return None
    try:
        data=call("extract",{"urls":[url],"extract_depth":"basic","include_images":False})
        for x in data.get("results",[]):
            if not isinstance(x,dict) or research.public_url(x.get("url"))!=url:continue
            body=x.get("raw_content")
            if isinstance(body,str) and len(body.strip())>=100:
                return {"mode":"tavily_extract","body":body.strip()[:20000],"truncated":len(body.strip())>20000}
    except (OSError,ValueError,TypeError,AttributeError):pass
    return None
