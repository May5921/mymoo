"""Model-independent tool dispatch and approval boundary for one chat turn."""
import json
from . import confirmations, memo_assistant, system_tools, search, planner, research

class AgentRuntime:
    def __init__(self,store,uid,zone,row,charge,known,*,allow_mutations=True,allow_focus=False,allow_memory=True,web_question=None,web_search_available=True,web_read_available=False,thread_id=None,message_id=None,task=None):
        self.store=store;self.uid=uid;self.zone=zone;self.row=row;self.charge=charge
        self.known=known;self.observed={"timezone":memo_assistant.local_now(zone)[1]};self.seen=set()
        self.allow_mutations=allow_mutations;self.allow_focus=allow_focus and allow_mutations
        self.thread_id=thread_id;self.message_id=message_id;self.task=task
        self.allow_memory=allow_memory
        self.web_question=web_question;self.web_used=False;self.web_read_used=False;self.focus_used=False;self.private_read_used=False
        self.web_search_available=web_search_available;self.web_read_available=web_read_available;self.web_sources=[]

    def _propose(self,kind,payload):
        if not self.allow_mutations:raise ValueError("本轮禁止写入")
        return confirmations.propose(self.store,self.uid,kind,payload,self.known,self.observed,thread_id=self.thread_id,message_id=self.message_id,task=self.task)

    def record(self,item):
        return self._propose("record",item)

    def capture(self,item,question):
        call=memo_assistant.validate_capture(item)
        body=question if call["source"]=="current_message" else call["body"]
        if not isinstance(body,str) or not body.strip() or memo_assistant.SECRET.search(body) or memo_assistant.SECRET.search(question):raise ValueError("这份资料不适合自动保存")
        return self.record({"action":"create","record":{"kind":"note","title":call["title"],"body":body}})

    def invoke(self,call):
        call=system_tools.validate(call)
        step=None
        if self.task and call["name"] not in system_tools.WRITE:
            step=self.task.begin_step(call["name"],automatic=call["name"] in system_tools.AUTO)
        try:
            outcome=self._invoke(call)
        except Exception:
            if step:self.task.finish_step(step,"failed")
            raise
        if step:self.task.finish_step(step,"completed",outcome[2])
        return outcome

    def _invoke(self,call):
        name=call["name"];args=call["args"]
        if name=="memory.read" and not self.allow_memory:raise ValueError("本轮记忆已关闭")
        if name in ("web.search","web.read"):
            if not planner.public_turn(self.web_question) or self.focus_used or self.private_read_used:raise ValueError("本轮不允许联网：当前问题涉及私人资料、禁止联网或已读取个人数据")
            self.allow_focus=False
            if name=="web.search":
                if not self.web_search_available or self.web_used:raise ValueError("本轮搜索不可用或已达到检索次数上限")
                queries=list(dict.fromkeys(x.strip() for x in (args.get("queries") or [args.get("query","")])))
                if not all(planner.public_query(self.web_question,q) for q in queries):raise ValueError("检索词必须来自当前用户问题的公开原文或关键词，不得包含历史、记忆或工具资料")
                self.web_used=True;rows=search.search_web_queries(queries)
                if not rows:raise ValueError("没有取得可用搜索结果（无匹配或搜索服务暂不可用），不能声称已联网核实")
                self.web_sources=research.merge(self.web_sources,rows) if self.web_sources else rows[:8]
            else:
                if not self.web_read_available or self.web_read_used:raise ValueError("网页正文读取未配置或已达到本轮上限")
                allowed=set(research.links(self.web_question))|{u for x in self.web_sources if (u:=research.public_url(x.get("url")))}
                targets=list(dict.fromkeys(research.public_url(u) for u in args["urls"]))
                if not targets or any(u is None or u not in allowed for u in targets):raise ValueError("只能读取本轮用户明确提供的公开网址或实际搜索返回的来源，不可读取私密网址")
                self.web_read_used=True;pages=research.extract(targets)
                if not pages:raise ValueError("网页正文读取失败，不能把摘要冒充全文")
                # Preserve earlier citation IDs; newly read pages enrich, not reorder.
                self.web_sources=research.merge(self.web_sources,pages)
            return self.web_sources,None,None
        if name in system_tools.READ:self.private_read_used=True
        key=json.dumps(call,sort_keys=True,ensure_ascii=False)
        if key in self.seen:raise ValueError("本轮已经处理过同一工具调用")
        self.seen.add(key)
        if name in system_tools.WRITE:
            proposal=self._propose("delete" if name=="memo.delete" else "system",args if name=="memo.delete" else call)
            return {"status":"pending_confirmation"},proposal,None
        data,receipt=system_tools.execute(self.store,self.uid,call,self.zone,self.row,self.charge,self.known,allow_write=False,allow_focus=self.allow_focus,observed=self.observed)
        if name=="mio.focus":self.focus_used=True
        return data,None,receipt
