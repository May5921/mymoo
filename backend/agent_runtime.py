"""Model-independent tool dispatch and approval boundary for one chat turn."""
import json
from . import confirmations, memo_assistant, system_tools
from .storage import Conflict

class AgentRuntime:
    def __init__(self,store,uid,zone,row,charge,known,*,allow_mutations=True,allow_focus=False,allow_memory=True,thread_id=None,message_id=None):
        self.store=store;self.uid=uid;self.zone=zone;self.row=row;self.charge=charge
        self.known=known;self.observed={};self.seen=set()
        self.allow_mutations=allow_mutations;self.allow_focus=allow_focus and allow_mutations
        self.thread_id=thread_id;self.message_id=message_id
        self.allow_memory=allow_memory

    def _propose(self,kind,payload):
        if not self.allow_mutations:raise ValueError("本轮禁止写入")
        return confirmations.propose(self.store,self.uid,kind,payload,self.known,self.observed,thread_id=self.thread_id,message_id=self.message_id)

    def record(self,item):
        return self._propose("record",item)

    def capture(self,item,question):
        call=memo_assistant.validate_capture(item)
        body=question if call["source"]=="current_message" else call["body"]
        return self.record({"action":"create","record":{"kind":"note","title":call["title"],"body":body}})

    def invoke(self,call):
        call=system_tools.validate(call)
        name=call["name"];args=call["args"]
        if name=="memory.read" and not self.allow_memory:raise ValueError("本轮记忆已关闭")
        key=json.dumps(call,sort_keys=True,ensure_ascii=False)
        if key in self.seen:raise ValueError("本轮已经处理过同一工具调用")
        self.seen.add(key)
        if name in system_tools.WRITE:
            proposal=self._propose("delete" if name=="memo.delete" else "system",args if name=="memo.delete" else call)
            return {"status":"pending_confirmation"},proposal,None
        data,receipt=system_tools.execute(self.store,self.uid,call,self.zone,self.row,self.charge,self.known,allow_write=False,allow_focus=self.allow_focus,observed=self.observed)
        return data,None,receipt
