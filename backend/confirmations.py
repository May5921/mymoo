"""One-use, account-scoped confirmation for May-initiated data mutations."""
import secrets, time, json, re
from . import records, memo_assistant, system_tools, mio, watch
from .storage import Conflict

TTL=600

def propose(store,uid,kind,payload,known=None,observed=None,*,thread_id=None,message_id=None,task=None):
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
        if name=="watch.remind":
            if not watch.enabled():raise ValueError("后台提醒尚未开启")
            value=watch.validate_reminder(a);label="设置提醒";preview={"目标":value["title"],"提醒时间":value["due"],"说明":"到期后在 May 内显示提醒，不发送到外部搜索服务。"}
        elif name in ("watch.create","watch.condition"):
            if not watch.enabled() or not watch.search.search_ready():raise ValueError("持续关注尚未配置搜索服务")
            label="开始持续关注";preview={"目标":a["title"],"公开检索词":a["query"],"检查频率":{"6h":"每6小时","daily":"每天","weekly":"每周"}[a["interval"]],"说明":"服务器定期检查新来源，在 May 内显示。检索词将发送至配置的搜索服务。可随时暂停。"}
            if name=="watch.condition":preview.update({"触发条件":a["criterion"],"说明":"按公开摘要寻找满足条件的线索，可能遗漏或误判。找到线索后结束任务，需核实原文。"})
        elif name=="mio.preferences.set":
            current=mio.preferences(store,uid)
            if observed.get("mio_revision")!=a["revision"] or current["revision"]!=a["revision"]:raise ValueError("请先读取最新兴趣偏好")
            if current["brief"]==a["brief"].strip():raise ValueError("当前兴趣偏好已符合请求，无需重复确认或修改")
            label="修改 MIO 兴趣";preview={"修改前":current["brief"],"修改后":a["brief"]}
        elif name=="mio.plan":
            item=mio.get_article(store,uid,a["key"])
            if not item:raise ValueError("资讯不存在")
            label="创建研究计划";preview={"事项":a["title"],"研究来源":item["title"],"链接":item["sourceUrl"]}
        elif name in ("mio.feedback","mio.save"):
            item=mio.get_article(store,uid,a["key"])
            if not item:raise ValueError("资讯不存在")
            label="收藏资讯到 Memo" if name=="mio.save" else "修改资讯偏好"
            preview={"目标":item["title"],"来源":item.get("source","")}
            if name=="mio.save":preview.update({"正文":item.get("readerBody") if item.get("readerMode")=="may_research" else item.get("summary",""),"链接":item.get("sourceUrl",""),"证据":item.get("evidenceUrls",[])})
            else:preview["操作"]={"like":"喜欢","hide":"减少此类内容","clear":"取消反馈"}[a["vote"]]
        elif name=="mio.refresh":
            label="刷新 MIO 信息流";preview={"信息流":{"today":"今日","discover":"发现","featured":"精选"}[a["stream"]]}
        elif name=="watch.manage":
            labels={"pause":"暂停关注","resume":"恢复关注","delete":"删除关注","read":"标为已读","read_all":"全部标为已读"}
            label=labels[a["action"]];preview={"操作":labels[a["action"]],**({"目标编号":a["id"]} if a["id"] else {})}
        elif name=="tasks.cancel":
            label="停止任务";preview={"任务编号":a["id"],"说明":"将取消尚未确认的动作，已完成的写入不会撤销。"}
        elif name=="memo.complete":
            old=records.get(store,uid,a["id"])
            if not old or old["revision"]!=a["revision"]:raise ValueError("请先读取最新记录及版本")
            today,_=memo_assistant.local_now(observed.get("timezone"))
            records.completion_eligible(old,a["done"],today)
            label="完成本次重复计划" if old.get("repeat") else "完成计划" if a["done"] else "重新打开计划"
            preview={"目标":old["title"],"变更为":"本次完成，保留下次计划" if old.get("repeat") else "已完成" if a["done"] else "未完成"}
        elif name=="mio.library.set":
            labels={"save":"加入稍后阅读","remove":"移出稍后阅读","follow":"关注信息来源","unfollow":"取消关注来源"}
            label=labels[a["action"]];preview={"操作":labels[a["action"]],"目标":a["target"]}
        elif name=="memory.manage":
            labels={"save":"保存记忆","delete":"删除记忆","accept_candidate":"记住候选","dismiss_candidate":"忽略候选"}
            label=labels[a["action"]];preview={"操作":labels[a["action"]],"内容":a["value"]}
        elif name=="work.save":
            label="保存到作品区";preview={"标题":a["title"],"类型":a["language"],"长度":f"{len(a['body'])} 字"}
        else:raise ValueError("不支持的写入工具")
    else:raise ValueError("不支持的操作")
    token=secrets.token_urlsafe(32);now=int(time.time())
    view={"token":token,"label":label,"preview":json.dumps(preview,ensure_ascii=False,indent=2)}
    if thread_id and message_id:view.update(tid=thread_id,mid=message_id,resume=kind in ("system","delete"))
    if task and task.start():view.update(taskId=task.id,resume=True)
    entry={"kind":kind,"data":data,"observed":observed,"view":view}
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM agent_approvals WHERE expires<=? AND state!='executing'",(now,))
        if c.execute("SELECT count(*) FROM agent_approvals WHERE uid=? AND state='pending'",(uid,)).fetchone()[0]>=200:raise ValueError("待确认操作过多")
        c.execute("INSERT INTO agent_approvals VALUES(?,?,?,?,?)",(uid,token,"pending",now+TTL,json.dumps(entry,ensure_ascii=False)))
        if task and task.id:task.approval(c,token,label,kind,data)
    return view

def pending(store,uid):
    with store.db() as c:
        rows=c.execute("SELECT body FROM agent_approvals WHERE uid=? AND state='pending' AND expires>? ORDER BY rowid",(uid,int(time.time()))).fetchall()
    return [json.loads(row[0])["view"] for row in rows]

def finish(store,uid,token,state,entry=None,receipt=None):
    # Retain only the short receipt and the originating message, never the full arguments.
    view=(entry or {}).get("view",{})
    data={}
    if view.get("resume") and view.get("tid") and view.get("mid"):
        data={"tid":view["tid"],"mid":view["mid"],"receipt":receipt or {"cancelled":state=="denied"}}
    with store.db() as c:
        c.execute("UPDATE agent_approvals SET state=?,body=?,expires=? WHERE uid=? AND token=? AND state='executing'",(state,json.dumps(data,ensure_ascii=False),int(time.time())+TTL,uid,token))
        from .taskflows import approval_transition
        approval_transition(c,uid,token,state,receipt or ({"cancelled":True} if state=="denied" else None))

def resume_receipt(store,uid,token,tid,mid):
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):raise ValueError("无效续接凭证")
    with store.db() as c:
        row=c.execute("SELECT state,body FROM agent_approvals WHERE uid=? AND token=? AND expires>?",(uid,token,int(time.time()))).fetchone()
    if not row or row[0] not in ("completed","denied"):raise ValueError("操作尚未完成或凭证已失效")
    data=json.loads(row[1])
    if data.get("tid")!=tid or data.get("mid")!=mid or not isinstance(data.get("receipt"),dict):raise ValueError("续接凭证与当前对话不匹配")
    return {"state":row[0],"receipt":data["receipt"]}

def resolve(store,uid,token,decision,row,charge):
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token) or decision not in ("confirm","cancel"):raise ValueError("无效确认")
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        hit=c.execute("SELECT body FROM agent_approvals WHERE uid=? AND token=? AND state='pending' AND expires>?",(uid,token,int(time.time()))).fetchone()
        if not hit:raise Conflict("操作已失效或已处理，请重新发起")
        entry=json.loads(hit[0])
        from .taskflows import assert_approval
        assert_approval(c,uid,token)
        c.execute("UPDATE agent_approvals SET state='executing',expires=? WHERE uid=? AND token=?",(int(time.time())+TTL,uid,token))
        from .taskflows import approval_transition
        approval_transition(c,uid,token,"executing")
    if decision=="cancel":
        finish(store,uid,token,"denied",entry)
        return {"cancelled":True,**({"resume":True} if entry["view"].get("resume") else {}),**({"taskId":entry["view"]["taskId"]} if entry["view"].get("taskId") else {})}
    try:
        receipt=execute_confirmed(store,uid,token,entry,row,charge)
    except Exception:
        finish(store,uid,token,"failed")
        raise
    finish(store,uid,token,"completed",entry,receipt)
    return {**receipt,**({"resume":True} if entry["view"].get("resume") else {}),**({"taskId":entry["view"]["taskId"]} if entry["view"].get("taskId") else {})}

def execute_confirmed(store,uid,token,entry,row,charge):
    kind,data=entry["kind"],entry["data"]
    if kind=="record":
        saved=records.save(store,uid,{**data,"operation":"confirm:"+token})
        return {"target":"record","id":saved["id"],"label":"已保存到 Memo · "+saved["title"]}
    if kind=="delete":
        records.delete(store,uid,data)
        return {"target":"record","id":data["id"],"label":"已删除记录"}
    _,receipt=system_tools.execute(store,uid,data,entry["observed"].get("timezone") if data.get("name")=="memo.complete" else None,row,charge,{},allow_write=True,observed=entry["observed"])
    return receipt
