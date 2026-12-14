"""OpenAI-compatible transport, adapted from Memo's SSE reader."""
import json, os, re, urllib.request, urllib.error
from urllib.parse import urlsplit

class ModelError(Exception): pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def providers():
    rows=json.loads(os.getenv("MAY_MODELS","[]"))
    if not isinstance(rows,list): raise ValueError("MAY_MODELS must be a list")
    result={}
    for row in rows:
        id,url,model=row["id"],row["url"],row["model"]
        p=urlsplit(url)
        if p.scheme not in ("https","http") or not p.hostname or p.username or p.password or p.fragment:
            raise ValueError("Invalid provider endpoint")
        if not isinstance(id,str) or not id or id.startswith("custom:") or id in result: raise ValueError("Invalid model id")
        result[id]=dict(row,key=os.getenv(row.get("key_env","MAY_API_KEY"),""))
    return result

def default_model(rows, selected=""):
    """The deployment chooses the upstream; a chat client cannot override it."""
    if selected:
        if selected not in rows:raise ValueError("MAY_DEFAULT_MODEL must identify a configured model")
        return rows[selected]
    return next(iter(rows.values()),None)

def public_models(rows):
    return [{"id":k,"name":v.get("name",v["model"]),"vision":v.get("vision") is True} for k,v in rows.items()]

def content_text(value):
    if isinstance(value,str):return value
    if isinstance(value,list):
        return "".join(x.get("text","") for x in value if isinstance(x,dict) and x.get("type") in ("text","output_text") and isinstance(x.get("text"),str))
    return ""

def read_response(response):
    """Normalize OpenAI-compatible response text; keep reasoning fields out of the UI."""
    first=response.readline(2097153)
    while first and not first.strip(b"\xef\xbb\xbf \t\r\n"):
        first=response.readline(2097153)
    if len(first)>2097152:raise ModelError("响应过长")
    prefix=first.lstrip(b"\xef\xbb\xbf \t\r\n")
    ctype=response.headers.get("Content-Type","").lower()
    if not prefix.startswith(b"{") and ("text/event-stream" in ctype or prefix.startswith((b"data:",b"event:",b":",b"id:"))):
        from itertools import chain
        yield {"type":"transport","mode":"sse"}
        finished=False;total=0
        for line in chain((first,),iter(lambda:response.readline(2097153),b"")):
            if len(line)>2097152:raise ModelError("响应过长")
            line=line.lstrip(b"\xef\xbb\xbf \t\r\n")
            if not line.startswith(b"data:"):continue
            data=line[5:].strip()
            if data==b"[DONE]":finished=True;break
            if not data:continue
            try:event=json.loads(data)
            except ValueError:raise ModelError("模型流式数据格式异常") from None
            if not isinstance(event,dict):raise ModelError("模型事件格式异常")
            if event.get("error"):raise ModelError("模型返回错误")
            choices=event.get("choices") or []
            if not choices:continue
            if not isinstance(choices,list) or not isinstance(choices[0],dict):raise ModelError("模型响应格式异常")
            choice=choices[0];delta=choice.get("delta") or {}
            if not isinstance(delta,dict):raise ModelError("模型增量格式异常")
            reason=choice.get("finish_reason")
            if reason:finished=True
            chunk=content_text(delta.get("content"))
            if chunk:
                total+=len(chunk)
                if total>200000:raise ModelError("回复过长")
                yield {"type":"delta","text":chunk}
            if reason=="length":raise ModelError("模型达到输出长度上限，已保留部分回复")
            if reason=="content_filter":raise ModelError("模型未能完整返回回复")
        if not finished:raise ModelError("模型连接提前结束")
    else:
        yield {"type":"transport","mode":"json"}
        body=prefix+response.read(2097153-len(first))
        if len(body)>2097152:raise ModelError("响应过长")
        try:
            obj=json.loads(body)
            if obj.get("error"):raise ModelError("模型返回错误")
            choice=obj["choices"][0]
            chunk=content_text(choice["message"]["content"])
            reason=choice.get("finish_reason")
        except (ValueError,KeyError,IndexError,TypeError,AttributeError):raise ModelError("模型响应格式异常") from None
        if not chunk or len(chunk)>200000:raise ModelError("模型没有返回有效正文")
        yield {"type":"delta","text":chunk}
        if reason=="length":raise ModelError("模型达到输出长度上限，已保留部分回复")
        if reason=="content_filter":raise ModelError("模型未能完整返回回复")

def stream(row,messages):
    if not row.get("key") and not row.get("allow_no_key"): raise ModelError("未配置模型 API Key")
    payload={"model":row["model"],"messages":messages,"stream":True}
    headers={"Content-Type":"application/json","Accept":"text/event-stream","Accept-Encoding":"identity"}
    if row.get("key"): headers["Authorization"]="Bearer "+row["key"]
    req=urllib.request.Request(row["url"],data=json.dumps(payload,ensure_ascii=False).encode(),headers=headers,method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=90) as response:
            yield from read_response(response)
    except urllib.error.HTTPError as exc:
        raise ModelError("模型请求失败（HTTP %s）"%exc.code) from None
    except OSError:
        raise ModelError("模型连接失败或超时") from None

def validate_messages(value):
    if not isinstance(value,list) or not value or len(value)>300: raise ValueError("无效的对话")
    result=[]
    size=0
    for item in value:
        if not isinstance(item,dict) or item.get("role") not in ("user","assistant") or not isinstance(item.get("content"),str):
            raise ValueError("无效的消息")
        size+=len(item["content"])
        if size>600000: raise ValueError("对话超过输入上限，请新建对话")
        ids=item.get("images",[])
        if not isinstance(ids,list) or len(ids)>4 or any(not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{64}",x) for x in ids) or (ids and item["role"]!="user"):raise ValueError("无效图片")
        row={"role":item["role"],"content":item["content"]}
        if ids:row["images"]=ids
        if "refs" in item:
            from .tools import validate_refs
            if item["role"]!="user":raise ValueError("无效引用角色")
            row["refs"]=validate_refs(item["refs"])
        fs=item.get("files",[])
        if not isinstance(fs,list) or len(fs)>4 or any(not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{64}",x) for x in fs) or (fs and item["role"]!="user"):raise ValueError("无效文件")
        if fs:row["files"]=fs
        result.append(row)
    if result[-1]["role"]!="user": raise ValueError("最后一条消息必须来自用户")
    return result
