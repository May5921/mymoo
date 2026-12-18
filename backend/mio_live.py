"""Fixed public MIO adapters. No credentials, arbitrary URL fetches, or generated content."""
import json, os, re, time, hashlib, urllib.request, threading
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlsplit
from .core import NoRedirect

HOT = {"weibo":"微博热搜","zhihu":"知乎热榜","douyin":"抖音热搜","toutiao":"今日头条热榜","douban-group":"豆瓣小组热帖","sspai":"少数派","ithome":"IT之家","guokr":"果壳热门","kuaishou":"快手热榜","baidu":"百度热搜","hupu":"虎扑热榜","36kr":"36氪"}
ENDPOINTS={
 "bilibili":"https://api.bilibili.com/x/web-interface/popular?ps=20&pn=1",
 "bluesky":"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=bsky.app&limit=20",
 "mastodon":"https://mastodon.social/api/v1/trends/statuses?limit=20",
 "lemmy":"https://lemmy.world/api/v3/post/list?sort=Hot&limit=20",
 "v2ex":"https://www.v2ex.com/api/topics/hot.json",
 "steamnews":"https://api.steampowered.com/ISteamNews/GetNewsForApp/v0002/?appid=440&count=10&maxlength=0&format=json",
 "github":"https://api.github.com/search/repositories?q=stars%3A%3E10000&sort=updated&per_page=15",
 "hn":"https://hacker-news.firebaseio.com/v0/topstories.json",
}
def enabled():return os.getenv("MAY_MIO_PUBLIC_SOURCES","1")=="1"
def fetch_json(url):
    req=urllib.request.Request(url,headers={"User-Agent":"MIO-source-test/0.1 (public feed reader)","Accept":"application/json"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=5) as r:
        raw=r.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError("oversized source")
    return json.loads(raw)
def date(value):
    try:
        d=datetime.fromtimestamp(value,timezone.utc) if isinstance(value,(int,float)) else datetime.fromisoformat(value.replace("Z","+00:00"))
        if d.tzinfo is None:return ""
        return d.astimezone(timezone.utc).isoformat()
    except (ValueError,TypeError,AttributeError,OverflowError,OSError):return ""
def fresh(value,hours=3):
    d=date(value)
    now=datetime.now(timezone.utc)
    return bool(d and (now-timedelta(hours=hours)).isoformat()<=d<=(now+timedelta(minutes=5)).isoformat())
def safe(value):
    if not isinstance(value,str) or len(value)>2048:return ""
    try:
        p=urlsplit(value)
        if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:return ""
        return value
    except ValueError:return ""
def clean(s,limit=3000):
    from .feed_sources import plain
    return plain(s if isinstance(s,str) else "")[:limit]
def make(title,url,source,summary="",published="",category="发现",cover="",**extras):
    title=clean(title,300);url=safe(url)
    if not title or not url:return None
    if os.getenv("MAY_SINGLE_USER","0")!="1" and extras.get("readerMode")=="public_post":
        extras.pop("readerBody",None);extras.pop("readerMode",None)
    return dict(id=hashlib.sha256(url.encode()).hexdigest(),title=title,sourceUrl=url,source=source,summary=clean(summary),publishedAt=date(published),category=category,cover=safe(cover),**extras)
def hotboard(key):
    if key not in HOT:raise ValueError("unknown hotboard")
    data=fetch_json("https://uapis.cn/api/v1/misc/hotboard?"+urlencode({"type":key}))
    updated=data.get("update_time")
    if not fresh(updated):raise ValueError("stale upstream")
    out=[]
    for x in data.get("list",[])[:30]:
        if not isinstance(x,dict):continue
        extra=x.get("extra") or {}
        info=extra.get("info","") if isinstance(extra,dict) else ""
        if isinstance(info,list):info=" ".join(str(i) for i in info[:3])
        y=make(x.get("title"),x.get("url"),HOT[key],x.get("desc") or info,category="趋势",cover=x.get("cover") or "",metric=str(x.get("hot_value") or "")[:60])
        if y:out.append(y)
    if not out:raise ValueError("empty hotboard")
    return out,int(datetime.fromisoformat(date(updated)).timestamp())

def parse(key,data):
    from .feed_sources import reading_text
    out=[]
    def add(*args,**kwargs):
        x=make(*args,**kwargs)
        if x:out.append(x)
    if key=="bilibili":
        if data.get("code")!=0:raise ValueError("bilibili rejected")
        for x in data["data"]["list"]:
            b=x.get("bvid","")
            if not re.fullmatch(r"BV[0-9A-Za-z]{10}",b):continue
            add(x.get("title"),"https://www.bilibili.com/video/"+b,"B站",x.get("desc"),x.get("pubdate"),"视频",x.get("pic"),metric=str((x.get("stat") or {}).get("view","")),readerKind="bilibili")
    elif key=="bluesky":
        for e in data["feed"]:
            x=e["post"];rec=x["record"];author=x["author"];body=rec.get("text","");rkey=x["uri"].rsplit("/",1)[-1]
            if not body or rec.get("$type")!="app.bsky.feed.post" or not re.fullmatch(r"[a-zA-Z0-9._~-]+",rkey):continue
            handle=author["handle"]
            if not re.fullmatch(r"[a-zA-Z0-9.-]+",handle):continue
            images=(x.get("embed") or {}).get("images") or []
            add(clean(body,90),"https://bsky.app/profile/"+handle+"/post/"+rkey,"Bluesky · "+handle,body,rec.get("createdAt"),"社区",images[0].get("thumb","") if images else "",readerKind="bluesky")
    elif key=="mastodon":
        for x in data:
            if x.get("sensitive") or x.get("visibility")!="public" or x.get("spoiler_text"):continue
            body=reading_text(x.get("content") or "");media=x.get("media_attachments") or []
            add(clean(body,90) or "公开图文",x.get("url"),"Mastodon · "+str((x.get("account") or {}).get("acct","")),body,x.get("created_at"),"社区",media[0].get("preview_url","") if media else "",readerBody=body,readerMode="public_post")
    elif key=="lemmy":
        for e in data["posts"]:
            x=e["post"]
            if x.get("nsfw") or x.get("deleted") or x.get("removed"):continue
            body=x.get("body") or ""
            add(x.get("name"),x.get("ap_id"),"Lemmy · "+str((e.get("community") or {}).get("name","")),body,x.get("published"),"社区",x.get("thumbnail_url"),readerBody=body[:20000],readerMode="public_post")
    elif key=="v2ex":
        for x in data:
            if (x.get("node") or {}).get("name")=="promotions":continue
            body=x.get("content") or ""
            add(x.get("title"),x.get("url"),"V2EX",body,x.get("created"),"社区",readerBody=body[:20000],readerMode="public_post",readerKind="v2ex")
    elif key=="steamnews":
        for x in data["appnews"]["newsitems"]:
            # Steam may syndicate third-party articles. Only official announcements receive a reader body.
            body=reading_text(x.get("contents") or "")
            add(x.get("title"),x.get("url"),"Steam · TF2",body,x.get("date"),"游戏",readerBody=body if x.get("feedname")=="steam_community_announcements" else "",readerMode="public_post")
    elif key=="github":
        for x in data["items"]:
            add(x.get("full_name"),x.get("html_url"),"GitHub",x.get("description"),x.get("created_at"),"开源项目",metric=str(x.get("stargazers_count","")))
    elif key=="hn":
        for x in data:
            if x.get("deleted") or x.get("dead"):continue
            body=reading_text(x.get("text") or "")
            add(x.get("title"),"https://news.ycombinator.com/item?id="+str(x["id"]),"Hacker News",body or x.get("url",""),x.get("time"),"社区",readerBody=body,readerMode="public_post",readerKind="hn")
    return out[:30]

def read(key):
    data=fetch_json(ENDPOINTS[key])
    if key=="hn":
        ids=[x for x in data[:8] if type(x) is int]
        with ThreadPoolExecutor(max_workers=4) as p:
            def one(i):
                try:return fetch_json("https://hacker-news.firebaseio.com/v0/item/"+str(i)+".json")
                except (OSError,ValueError):return None
            data=[x for x in p.map(one,ids) if isinstance(x,dict)]
    return parse(key,data)

LOCK=threading.Lock()
CACHE={}
def collect(force=False):
    if not enabled():return []
    now=time.monotonic()
    with LOCK:
        if CACHE.get("tick",0) and now-CACHE["tick"]< (60 if force else 600):return list(CACHE["items"])
        groups=CACHE.get("groups",{})
        def one(key):
            try:
                rows=read(key)
                return ([{**x,"sourceFetchedAt":int(time.time())} for x in rows],time.monotonic()) if rows else groups.get(key,([],0))
            except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):return groups.get(key,([],0))
        with ThreadPoolExecutor(max_workers=5) as pool:
            groups=dict(zip(ENDPOINTS,pool.map(one,ENDPOINTS)))
        valid=[rows for rows,t in groups.values() if time.monotonic()-t<86400]
        # Round-robin prevents a single publisher from occupying the entire first page.
        items=[rows[i] for i in range(30) for rows in valid if len(rows)>i]
        CACHE.update(tick=time.monotonic(),groups=groups,items=items)
        return list(items)

def request_refresh():
    with LOCK:
        if CACHE.get("tick",0) and time.monotonic()-CACHE["tick"]>=60:CACHE["tick"]=0

def embed(url):
    """Generate only fixed, validated player destinations. X/Bluesky HTML is never injected."""
    try:p=urlsplit(url)
    except ValueError:return None
    if p.scheme!="https" or p.username or p.password or p.port not in (None,443):return None
    if p.hostname in ("www.bilibili.com","bilibili.com"):
        m=re.fullmatch(r"/video/(BV[0-9A-Za-z]{10})/?",p.path)
        if m:return {"mode":"embed","embedProvider":"bilibili","embedUrl":"https://player.bilibili.com/player.html?"+urlencode({"bvid":m[1],"autoplay":0})}
    if p.hostname in ("x.com","www.x.com","twitter.com","www.twitter.com"):
        m=re.fullmatch(r"/[A-Za-z0-9_]{1,15}/status/([0-9]{1,24})/?",p.path)
        if m:return {"mode":"embed","embedProvider":"x","embedId":m[1]}
    if p.hostname=="bsky.app":
        m=re.fullmatch(r"/profile/([A-Za-z0-9.:-]+)/post/([A-Za-z0-9._~-]+)/?",p.path)
        if m:return {"mode":"embed","embedProvider":"bluesky","embedId":m[1]+"/"+m[2]}
    return None
