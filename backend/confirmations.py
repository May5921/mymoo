"""One-use, account-scoped confirmation for May-initiated data mutations."""
import secrets, threading, time, json, copy
from . import records, memo_assistant, system_tools, mio
from .storage import Conflict

TTL=600
LOCK=threading.Lock()
PENDING={}

def propose(store,uid,kind,payload,known=None,observed=None):
    known=known or {};observed=observed or {}
    if kind=="record":
        proposal=memo_assistant.normalize(payload)
        if not memo_assistant.authorize(proposal,known):raise ValueError("记录尚未读取或版本已改变")
        patch=proposal["record"];action=proposal["action"]
        before=known.get(patch.get("id")) if action=="update" else None
        value={**(before or {}),**patch}
        value["origin"]=(before or {}).get("origin","对话")
        label=("新建" if action=="create" else "修改")+{"note":"笔记","task":"待办","event":"日程"}[value["kind"]]
        preview={"目标":value["title"],"修改前":{k:before[k] for k in memo_assistant.FIELDS if k in before} if before else None,"内容":{k:value[k] for k in memo_assistant.FIELDS if k in value}}
        if action=="update":
            preview={"目标":value["title"],"变更前":{k:before[k] for k in patch if k in memo_assistant.FIELDS},"变更后":{k:patch[k] for k in patch if k in memo_assistant.FIELDS}}
        data=value
    elif kind=="delete":
        mid,rev=payload.get("id"),payload.get("revision")
        old=known.get(mid)
        if not old or type(rev) is not int or old["revision"]!=rev:raise ValueError("请先读取要删除的记录及版本")
        label="删除记录";preview={"目标":old["title"],"内容":old["body"]};data={"id":mid,"revision":rev}
    elif kind=="system":
        data=system_tools.validate(payload);name,a=data["name"],data["args"]
        if name not in system_tools.WRITE:raise ValueError("只接受写入工具")
        if name=="mio.preferences.set":
            current=mio.preferences(store,uid)
            if observed.get("mio_revision")!=a["revision"] or current["revision"]!=a["revision"]:raise ValueError("请先读取最新兴趣偏好")
            label="修改 MIO 兴趣";preview={"修改前":current["brief"],"修改后":a["brief"]}
        elif name in ("mio.feedback","mio.save"):
            item=mio.get_article(store,uid,a["key"])
            if not item:raise ValueError("资讯不存在")
            label="收藏资讯到 Memo" if name=="mio.save" else "修改资讯偏好"
            preview={"目标":item["title"],"来源":item.get("source","")}
            if name=="mio.save":preview.update({"摘要":item.get("summary",""),"链接":item.get("sourceUrl","")})
            else:preview["操作"]={"like":"喜欢","hide":"减少此类内容","clear":"取消反馈"}[a["vote"]]
        elif name=="mio.refresh":
            label="刷新 MIO 信息流";preview={"信息流":"今日" if a["stream"]=="today" else "发现"}
        else:raise ValueError("不支持的写入工具")
    else:raise ValueError("不支持的操作")
    token=secrets.token_urlsafe(32);now=time.monotonic()
    with LOCK:
        for k,v in list(PENDING.items()):
            if v["expires"]<=now:del PENDING[k]
        if len(PENDING)>=200:raise ValueError("待确认操作过多")
        PENDING[token]={"uid":uid,"kind":kind,"data":copy.deepcopy(data),"observed":copy.deepcopy(observed),"expires":now+TTL}
    return {"token":token,"label":label,"preview":json.dumps(preview,ensure_ascii=False,indent=2)}

def resolve(store,uid,token,decision,row,charge):
    if not isinstance(token,str) or decision not in ("confirm","cancel"):raise ValueError("无效确认")
    with LOCK:
        entry=PENDING.get(token)
        if not entry or entry["uid"]!=uid or entry["expires"]<=time.monotonic():raise Conflict("操作已失效，请重新发起")
        del PENDING[token]
    if decision=="cancel":return {"cancelled":True}
    kind,data=entry["kind"],entry["data"]
    if kind=="record":
        saved=records.save(store,uid,{**data,"operation":"confirm:"+token})
        return {"target":"record","id":saved["id"],"label":"已保存到 Memo · "+saved["title"]}
    if kind=="delete":
        records.delete(store,uid,data)
        return {"target":"record","id":data["id"],"label":"已删除记录"}
    _,receipt=system_tools.execute(store,uid,data,None,row,charge,{},allow_write=True,observed=entry["observed"])
    return receipt
