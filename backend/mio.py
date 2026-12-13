"""Read-only bridge to operator-configured MIO feed; never forwards user-supplied URLs."""
import json, os, urllib.request, urllib.error
from urllib.parse import urlsplit, urlencode

class Unavailable(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def safe_url(value):
    if not isinstance(value,str) or len(value)>2048:return ""
    try:
        p=urlsplit(value)
        return value if p.scheme in ("http","https") and p.hostname and not p.username and not p.password else ""
    except ValueError:return ""

def clean(raw):
    def text(k,limit):
        v=raw.get(k)
        return v[:limit] if isinstance(v,str) else ""
    if not text("title",300):return None
    return {"id":str(raw.get("id",""))[:100],"title":text("title",300),"summary":text("summary",3000),"sourceUrl":safe_url(raw.get("source_url")),"source":text("meta_label",150) or text("domain",150),"publishedAt":text("published_at",50),"category":text("category",100),"cover":safe_url(raw.get("cover_url"))}

def feed(stream,page):
    if stream not in ("today","discover") or not 1<=page<=100:raise ValueError("无效信息流")
    base=os.getenv("MAY_MIO_URL","").strip().rstrip("/")
    if not safe_url(base) or urlsplit(base).query or urlsplit(base).fragment:raise Unavailable("MIO 尚未连接。请部署者配置 MAY_MIO_URL。")
    url=base+"/api/feed?"+urlencode({"stream":stream,"category":"全部","page":page})
    req=urllib.request.Request(url,headers={"Accept":"application/json","X-Device-Token":"may-bridge","User-Agent":"May-MIO/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as response:
            body=response.read(2*1024*1024+1)
        if len(body)>2*1024*1024:raise ValueError("response too large")
        data=json.loads(body)
        if not isinstance(data,dict) or not isinstance(data.get("items"),list):raise ValueError("invalid feed")
        items=[clean(x) for x in data["items"][:50] if isinstance(x,dict)]
        return {"items":[x for x in items if x and x["id"]],"total":max(0,min(2000,int(data.get("total",0))))}
    except (OSError,ValueError,TypeError) as exc:
        raise Unavailable("MIO 信息源暂时无法连接，请稍后重试。") from exc
