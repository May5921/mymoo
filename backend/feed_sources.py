"""Optional operator-configured RSS/Atom sources. Bounded, cached, no generated facts."""
import json,os,urllib.request,xml.etree.ElementTree as ET,hashlib,re,threading,time
from datetime import datetime,timezone,timedelta
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit,urljoin
from html import unescape
from .core import NoRedirect

LOCK=threading.Lock()
DEFAULT_SOURCES=(
    "https://www.nasa.gov/feed/",
    "https://simonwillison.net/atom/everything/",
    "https://news.ycombinator.com/rss",
    "https://feeds.bbci.co.uk/news/rss.xml",
    "https://www.theguardian.com/lifeandstyle/rss",
    "https://sspai.com/feed",
    "https://www.solidot.org/index.rss",
    "https://www.theverge.com/rss/index.xml",
)
CACHE={"time":0,"config":"","items":[],"groups":{}}
def configured_urls():
    raw=os.getenv("MAY_MIO_RSS","").strip()
    if not raw:return list(DEFAULT_SOURCES)
    try:urls=json.loads(raw)
    except ValueError:raise ValueError("MAY_MIO_RSS 配置无效")
    if not isinstance(urls,list) or len(urls)>8 or any(not isinstance(x,str) or not safe_url(x) for x in urls):raise ValueError("MAY_MIO_RSS 需要最多 8 个有效源")
    return list(dict.fromkeys(urls))
def parse_date(s):
    try:
        try:d=datetime.fromisoformat(s.replace("Z","+00:00"))
        except ValueError:d=parsedate_to_datetime(s)
        if d.tzinfo is None:return ""
        return d.astimezone(timezone.utc).isoformat()
    except (ValueError,TypeError,OverflowError,AttributeError):return ""
def safe_url(url):
    try:
        p=urlsplit(url)
        return url if p.scheme in ("https","http") and p.hostname and not p.username and not p.password else ""
    except (ValueError,TypeError):return ""
def plain(s):return " ".join(unescape(re.sub(r"<[^>]*>"," ",s or "")).split())
def authorized_fulltext(url):
    try:values=json.loads(os.getenv("MAY_MIO_FULLTEXT_FEEDS","[]"))
    except ValueError:return False
    return isinstance(values,list) and url in values
def reading_text(html):
    html=re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>","",html,flags=re.I|re.S)
    html=re.sub(r"</(?:p|div|li|h[1-6]|blockquote)>|<br\s*/?>","\n\n",html,flags=re.I)
    return "\n\n".join(plain(x) for x in html.split("\n\n") if plain(x))[:20000]
def parse(body,url):
    if len(body)>1024*1024 or re.search(br"<!\s*(DOCTYPE|ENTITY)",body,re.I):raise ValueError("invalid feed")
    root=ET.fromstring(body)
    def name(e):return e.tag.rsplit("}",1)[-1]
    if name(root) not in ("rss","feed","RDF"):raise ValueError("invalid feed root")
    def field(e,*names):
        for child in e:
            if name(child) in names:
                v="".join(child.itertext()).strip()
                if v:return v
        return ""
    channel=next((e for e in root if name(e)=="channel"),root)
    source=plain(field(channel,"title"))[:150] or urlsplit(url).hostname
    items=[]
    for e in list(channel):
        if name(e) not in ("item","entry"):continue
        title=plain(field(e,"title"))[:300];link=field(e,"link")
        for child in e:
            if name(child)=="link" and child.attrib.get("rel","alternate")=="alternate" and child.attrib.get("href"):link=child.attrib["href"];break
        link=safe_url(urljoin(url,link)) if link else ""
        if not title or not link:continue
        published=parse_date(field(e,"pubDate","published","date"))
        items.append({"id":hashlib.sha256(link.encode()).hexdigest(),"title":title,"summary":plain(field(e,"description","summary","content"))[:3000],"sourceUrl":link,"source":source,"publishedAt":published,"category":"RSS","cover":""})
        if authorized_fulltext(url):
            body=reading_text(field(e,"encoded","content"))
            if body:items[-1].update(readerBody=body,readerMode="authorized_feed")
        if len(items)>=30:break
    return items
def read(url):
    try:
        with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(url,headers={"User-Agent":"May/1.0","Accept":"application/rss+xml,application/atom+xml,application/xml,text/xml"}),timeout=5) as response:body=response.read(1024*1024+1)
        return parse(body,url)
    except (OSError,ValueError,ET.ParseError):return None
def request_refresh():
    # Coalesce repeated refresh taps across clients, without discarding good cached data.
    with LOCK:
        if time.monotonic()-CACHE["time"]>=60:CACHE["time"]=0
    from . import mio_live
    mio_live.request_refresh()

def feed(stream,page,additional=None):
    if stream not in ("today","discover") or not 1<=page<=100:raise ValueError("无效信息流")
    urls=configured_urls()
    if not urls and not additional and not os.getenv("MAY_MIO_PUBLIC_SOURCES")=="1":raise OSError("RSS 信息源已关闭")
    config=json.dumps(urls)
    with LOCK:
        if CACHE["config"]!=config or not CACHE["time"] or time.monotonic()-CACHE["time"]>(600 if CACHE["items"] else 60):
            previous=CACHE.get("groups",{}) if CACHE["config"]==config else {}
            with ThreadPoolExecutor(max_workers=7) as pool:results=list(pool.map(read,urls))
            groups={url:(result if result is not None else previous.get(url,[])) for url,result in zip(urls,results)}
            if all(x is None for x in results) and not any(groups.values()) and not additional and os.getenv("MAY_MIO_PUBLIC_SOURCES","1")!="1":raise OSError("RSS 信息源不可用")
            items={x["sourceUrl"]:x for group in groups.values() for x in group}
            CACHE.update(config=config,time=time.monotonic(),groups=groups,items=sorted(items.values(),key=lambda x:x["publishedAt"],reverse=True))
        items=list(CACHE["items"])
    from . import mio_live
    # An explicit custom RSS list remains an operator override unless explicitly enabled.
    if os.getenv("MAY_MIO_PUBLIC_SOURCES","1" if not os.getenv("MAY_MIO_RSS","").strip() else "0")=="1":
        social=mio_live.collect()
        combined={}
        for i in range(max(len(items),len(social))):
            for group in (social,items):
                if i<len(group):combined.setdefault(group[i]["sourceUrl"],group[i])
        items=list(combined.values())
    if additional:
        combined={}
        for i in range(max(len(items),len(additional))):
            for group in (additional,items):
                if i<len(group):combined.setdefault(group[i]["sourceUrl"],group[i])
        items=list(combined.values())
    if stream=="today":
        now=datetime.now(timezone.utc);cutoff=(now-timedelta(hours=24)).isoformat()
        items=[x for x in items if cutoff<=x["publishedAt"]<=now.isoformat()]
    return {"items":items[(page-1)*20:page*20],"total":len(items),"provider":"rss"}
