"""Model-independent tool dispatch and approval boundary for one chat turn."""
import json,re
from . import confirmations, memo_assistant, system_tools, search, planner

class AgentRuntime:
    def __init__(self,store,uid,zone,row,charge,known,*,allow_mutations=True,allow_focus=False,allow_memory=True,web_question=None,thread_id=None,message_id=None,task=None):
        self.store=store;self.uid=uid;self.zone=zone;self.row=row;self.charge=charge
        self.known=known;self.observed={};self.seen=set()
        self.allow_mutations=allow_mutations;self.allow_focus=allow_focus and allow_mutations
        self.thread_id=thread_id;self.message_id=message_id;self.task=task
        self.allow_memory=allow_memory
        self.web_question=web_question;self.web_used=False;self.focus_used=False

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
        if name=="web.search":
            if self.web_question is None or self.web_used or self.focus_used:raise ValueError("本轮不允许再次联网搜索")
            query=args["query"].strip()
            if query not in self.web_question or planner.forbidden(self.web_question):raise ValueError("检索词必须直接来自当前用户问题，不得包含历史、记忆或工具资料")
            if re.search(r"密码|密钥|身份证|银行卡|手机号|password|api.?key|token|https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\d{11,}",query,re.I):raise ValueError("检索词可能包含私人信息，请改用公开关键词")
            self.web_used=True
            self.allow_focus=False
            return search.search_web_queries([query]),None,None
        key=json.dumps(call,sort_keys=True,ensure_ascii=False)
        if key in self.seen:raise ValueError("本轮已经处理过同一工具调用")
        self.seen.add(key)
        if name in system_tools.WRITE:
            proposal=self._propose("delete" if name=="memo.delete" else "system",args if name=="memo.delete" else call)
            return {"status":"pending_confirmation"},proposal,None
        data,receipt=system_tools.execute(self.store,self.uid,call,self.zone,self.row,self.charge,self.known,allow_write=False,allow_focus=self.allow_focus,observed=self.observed)
        if name=="mio.focus":self.focus_used=True
        return data,None,receipt
