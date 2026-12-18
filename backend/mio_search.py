"""Explicit internet search inside MIO. No model call, no arbitrary server-side URL fetch."""
import json,time,threading
from urllib.parse import urlsplit
from . import mio,mio_tavily,mio_live,research
SLOTS=threading.BoundedSemaphore(2)
def run(store,uid,query):
    if not isinstance(query,str) or not 1<=len(query.strip())<=350:raise ValueError("请输入 1–350 字的搜索词或网址")
    query=query.strip()
    if query.startswith(("https://","http://")):
        # A URL intent is a bookmark/navigation target, never an unrestricted fetch proxy.
        url=research.public_url(query)
        if not url:raise ValueError("该网址不能作为公开阅读入口，请在原浏览器打开")
        host=urlsplit(url).hostname
        x=mio_live.make(host,url,host,"用户输入的公开网址。","","网页")
        rows=[x] if x else []
    else:
        if not mio_tavily.key():raise mio.Unavailable("尚未配置 Tavily 搜索")
        if not SLOTS.acquire(blocking=False):raise mio.Unavailable("搜索服务繁忙，请稍后重试")
        try:
            with store.db() as c:
                mio_tavily.tables(c);c.execute("BEGIN IMMEDIATE")
                if not mio_tavily.reserve(c,"manual_search",mio_tavily.limit("MAY_MIO_MANUAL_SEARCH_DAILY",30,300)):
                    raise mio.Unavailable("今天的 MIO 搜索额度已用完")
            data=mio_tavily.call("search",{"query":query,"search_depth":"basic","max_results":8,"include_answer":False,"include_raw_content":False,"auto_parameters":False})
            rows=mio_tavily.normalize(data,"网页")
        except (OSError,ValueError,TypeError,AttributeError,KeyError) as exc:
            raise mio.Unavailable("搜索来源暂不可用，请稍后重试") from exc
        finally:SLOTS.release()
    results=[{**x,"key":mio.item_key(x)} for x in rows if x and mio.item_key(x)]
    with store.db() as c:
        c.executemany("INSERT INTO mio_articles VALUES(?,?,?,?) ON CONFLICT(uid,id) DO UPDATE SET body=excluded.body,updated=excluded.updated",[(uid,x["key"],json.dumps(x,ensure_ascii=False),int(time.time()*1000)) for x in results])
        c.execute("DELETE FROM mio_articles WHERE uid=? AND id NOT IN (SELECT id FROM mio_articles WHERE uid=? ORDER BY updated DESC LIMIT 1000)",(uid,uid))
    return {"items":results,"total":len(results)}
