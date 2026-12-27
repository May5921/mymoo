"""Bounded local tool registry. Model planning never performs writes."""
import json,re
from . import memo_assistant,mio,asset_search,records
from .core import stream,ModelError

def validate_refs(value):
    if not isinstance(value,list) or len(value)>4:raise ValueError("无效上下文引用")
    out=[]
    for x in value:
        if not isinstance(x,dict) or x.get("kind") not in ("record","article") or not isinstance(x.get("id"),str) or not re.fullmatch(r"[a-f0-9]{32,64}",x["id"]):raise ValueError("无效上下文引用")
        title=x.get("title","")
        if not isinstance(title,str) or len(title)>300:raise ValueError("无效引用标题")
        out.append({"kind":x["kind"],"id":x["id"],"title":title})
    return out

def memo_read(store,uid,question,zone):
    data,original=memo_assistant.snapshot(store,uid,question,zone)
    return data,original
def mio_read(store,uid,question,zone):
    kind="discover" if "发现" in question else "today"
    data=mio.personalized(store,uid,kind,1)
    return {"stream":kind,"items":data["items"][:15],"selection":data["selection"]},{}
def assets_read(store,uid,question,zone):
    query=re.sub(r"^(?:帮我|请|给我|能否)?\s*(?:查找|搜索|查一下|找一下|找|检索|看看)\s*(?:我(?:的|保存的)?|个人空间(?:里|中)?|历史(?:对话)?(?:里|中)?)?","",question).strip(" ：:？?。")
    return {"query":query[:300],"items":asset_search.search(store,uid,query[:300] or question[:300])},{}
REGISTRY={"memo.read":memo_read,"mio.read":mio_read,"assets.search":assets_read}

def scope(question,messages):
    if re.search(r"^(?:请|帮我)?\s*(?:分析|总结|解释|阅读).{0,12}(?:这条|这份|这个).{0,16}(?:Memo|记录|MIO|资讯)",question,re.I):return None,None
    mode=memo_assistant.intent(question,messages)
    if mode:return "memo",mode
    if re.search(r"\bmio\b|我的信息流|今日精选|我今天.{0,8}(资讯|新闻)",question,re.I):return "mio","read"
    if re.search(r"个人空间|我的文件|我的作品|我保存的|历史对话|我的资料",question) and re.search(r"找|查|搜|检索|列|看|总结|有没有",question):return "assets","read"
    return None,None

def plan(row,question,allowed,charge):
    # One optional decision for ambiguous personal requests. JSON protocol also works with non-tool-native providers.
    if not allowed or not charge():return None
    prompt="选择一个本地只读工具，或不调用。只返回 JSON {\"tool\":\"工具名\"}，可选 "+", ".join(allowed)+" 或 none。不要回答问题，不执行写入。"
    it=stream(row,[{"role":"system","content":prompt},{"role":"user","content":question[:4000]}]);raw=""
    try:
        for event in it:
            if event.get("type")=="delta":raw+=event["text"]
            if len(raw)>2000:return None
        raw=re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$","",raw.strip(),flags=re.I)
        val=json.loads(raw).get("tool")
        return val if val in allowed else None
    except (ModelError,ValueError,AttributeError):return None
    finally:it.close()

def collect(store,uid,question,messages,zone,row,charge,emit,*,model_directed=False):
    domain,mode=(None,None) if model_directed else scope(question,messages)
    refs=[]
    for msg in reversed(messages):
        for ref in msg.get("refs",[]):
            if not any(x["kind"]==ref["kind"] and x["id"]==ref["id"] for x in refs):refs.append(ref)
        if len(refs)>=4:break
    refs=refs[:4]
    data={};original={}
    if refs:
        emit({"type":"status","text":"正在读取关联对象"})
        resolved=[]
        for ref in refs:
            obj=records.get(store,uid,ref["id"]) if ref["kind"]=="record" else mio.get_article(store,uid,ref["id"])
            if obj and ref["kind"]=="record":
                original[obj["id"]]=obj
                limit=min(12000,20000//len(refs))
                obj={**obj,"body":obj["body"][:limit],"partial":len(obj["body"])>limit}
            elif obj:
                # Reuse account-scoped text already retrieved by the reading
                # screen. No external network or extra model call is started.
                from . import mio_reader
                text=mio_reader.reference_text(store,uid,ref["id"],obj)
                limit=min(12000,20000//len(refs));body=text.get("body","")
                obj={**obj,"readerBody":body[:limit],"readerMode":text["mode"],"partial":bool(text.get("truncated")) or len(body)>limit}
                if text.get("reason"):obj["readerReason"]=text["reason"]
            resolved.append({"kind":ref["kind"],"id":ref["id"],"object":obj,"missing":obj is None})
        data["references"]=resolved
        if not model_directed and not domain and any(x["kind"]=="record" for x in refs) and re.search(r"改|更新|完成|推迟|提前",question):domain,mode="memo","write"
    name={"memo":"memo.read","mio":"mio.read","assets":"assets.search"}.get(domain)
    if not model_directed and name is None and not refs and re.search(r"我之前|我记得|我存过|我收藏过",question):
        name=plan(row,question,list(REGISTRY),charge)
        if name=="memo.read":mode="read"
    if name:
        emit({"type":"status","text":{"memo.read":"正在读取 Memo","mio.read":"正在读取 MIO","assets.search":"正在检索个人空间"}[name]})
        try:
            result,known=REGISTRY[name](store,uid,question,zone);data[name]=result;original.update(known)
        except (mio.Unavailable,ValueError) as e:data[name]={"error":str(e)}
    return data,original,mode

def authorize(proposal,original):
    return memo_assistant.authorize(proposal,original)
