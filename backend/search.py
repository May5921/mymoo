"""Search adapters extracted from Memo, notes_server.py lines 1814-1895."""
import os, re, json, logging, urllib.request
from .core import NoRedirect
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
SEARCH_PROVIDER=os.getenv("MAY_SEARCH_PROVIDER","google")
SERPER_KEY=os.getenv("SERPER_KEY","")
TAVILY_KEY=os.getenv("TAVILY_KEY","") or os.getenv("TAVILY_API_KEY","")
def search_ready():
    return bool((SEARCH_PROVIDER == "google" and SERPER_KEY) or (SEARCH_PROVIDER == "tavily" and TAVILY_KEY))

def web_search(q, freshness=""):
    from urllib.parse import urlencode, urlunsplit, parse_qsl
    import html
    if not isinstance(q, str) or not q.strip():
        return []
    q = q.strip()[:350]
    entries = []
    chinese = bool(re.search(r"[\u4e00-\u9fff]", q))
    try:
        if SEARCH_PROVIDER == "google" and SERPER_KEY:
            params = {"q": q, "num": 8, "gl": "us", "hl": "zh-cn" if chinese else "en"}
            if freshness in ("pd","pw","pm","py"):
                params["tbs"] = "qdr:" + freshness[1]
            req = urllib.request.Request("https://google.serper.dev/search", method="POST",
                data=json.dumps(params).encode("utf-8"),
                headers={"X-API-KEY":SERPER_KEY,"Content-Type":"application/json","Accept":"application/json"})
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=12) as res:
                rows = json.loads(res.read(1024*1024)).get("organic",[])
            entries = [(x.get("title",""),x.get("link",""),x.get("snippet",""),x.get("date",""),"Google (Serper)") for x in rows[:8]]
        elif SEARCH_PROVIDER == "tavily" and TAVILY_KEY:
            params = {"query":q,"search_depth":"basic","max_results":8,
                      "include_answer":False,"include_raw_content":False,"auto_parameters":False}
            if freshness in ("pd","pw","pm","py"):
                params["time_range"] = {"pd":"day","pw":"week","pm":"month","py":"year"}[freshness]
            req = urllib.request.Request("https://api.tavily.com/search", method="POST",
                data=json.dumps(params).encode("utf-8"),
                headers={"Authorization":"Bearer "+TAVILY_KEY,"Content-Type":"application/json","Accept":"application/json"})
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=12) as res:
                rows = json.loads(res.read(1024*1024)).get("results",[])
            entries = [(x.get("title",""),x.get("url",""),x.get("content",""),x.get("published_date",""),"Tavily") for x in rows[:8]]
        else:
            return []
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as e:
        logging.warning("Notes web search failed (%s): %s", SEARCH_PROVIDER, type(e).__name__)
        return []
    out = []
    for title,url,snippet,date,provider in entries:
        if not isinstance(url,str):
            continue
        try:
            parts = urlsplit(url)
            if parts.scheme not in ("https","http") or not parts.hostname or parts.username or parts.password:
                continue
            # Strip tracking parameters and fragments but retain meaningful query parameters.
            query = urlencode([(k,v) for k,v in parse_qsl(parts.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid","gclid","msclkid")])
            url = urlunsplit((parts.scheme,parts.netloc.lower(),parts.path or "/",query,""))
        except ValueError:
            continue
        clean = lambda x: html.unescape(re.sub(r"<[^>]+>", "", str(x))).strip()
        if clean(title):
            out.append({"title":clean(title)[:200],"url":url[:2000],"snippet":clean(snippet)[:1500],"date":str(date)[:80],"provider":provider})
    return out

def search_web_queries(queries, freshness=""):
    queries = list(dict.fromkeys(q.strip()[:350] for q in queries if isinstance(q,str) and q.strip()))[:2]
    if not queries:
        return []
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda q:web_search(q,freshness),queries))
    # Interleave rankings from both searches, deduplicate, and avoid a single
    # domain monopolizing the context. Keep extra same-domain results as fallback.
    seen, chosen, deferred, domains = set(), [], [], Counter()
    for i in range(max((len(x) for x in results),default=0)):
        for rows in results:
            if i>=len(rows):
                continue
            x = rows[i]
            key = x["url"].rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            domain = (urlsplit(x["url"]).hostname or "").removeprefix("www.")
            if domains[domain]>=2:
                deferred.append(x)
            else:
                chosen.append(x)
                domains[domain]+=1
    return [{**x,"id":str(i+1)} for i,x in enumerate((chosen+deferred)[:8])]

