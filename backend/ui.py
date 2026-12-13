"""Bounded, declarative response components. No HTML or executable code."""
import json, math, re

OPEN="<may-ui>"
CLOSE="</may-ui>"
MAX_RAW=24000
MAX_COMPONENTS=3
PROMPT="""
你可以根据任务需要在普通 Markdown 回复中插入交互组件。只有明显有益时才使用，普通问答保持纯文字。
每个组件输出一个 <may-ui>JSON</may-ui> 块（不要放在 Markdown 代码围栏中），最多 3 个。必须同时给出自然语言说明，不要只返回组件。JSON 使用双引号，展示型组件不要包含 HTML、脚本、URL、执行指令或工具调用；系统工具与待确认操作使用独立的系统协议，不受展示组件开关限制。不要虚构数据。
允许的结构：
{"type":"choice","title":"选择方向","multiple":false,"options":[{"id":"a","label":"方案 A"},{"id":"b","label":"方案 B"}],"submit":"提交"}
{"type":"form","title":"需求确认","fields":[{"id":"name","label":"名称","type":"text","required":true},{"id":"count","label":"数量","type":"number","required":false},{"id":"style","label":"风格","type":"select","options":["简洁","详细"],"required":true},{"id":"agree","label":"启用","type":"checkbox","required":false}],"submit":"继续"}
{"type":"chart","title":"数据对比","kind":"bar","unit":"元","data":[{"label":"A","value":12},{"label":"B","value":20}]}
{"type":"document","title":"草稿","body":"可编辑的纯文本或 Markdown","submit":"提交修改"}
{"type":"checklist","title":"任务清单","items":[{"id":"a","label":"任务一"},{"id":"b","label":"任务二"}],"submit":"提交进度"}
{"type":"calculator","title":"费用估算","inputs":[{"id":"price","label":"单价","min":1,"max":100,"step":1,"value":20},{"id":"count","label":"数量","min":1,"max":50,"step":1,"value":5}],"expression":{"op":"mul","args":[{"ref":"price"},{"ref":"count"}]},"unit":"元"}
{"type":"memory","title":"保存到记忆","body":"用户明确表达的长期非敏感偏好"}
calculator expression 仅允许数字常量、{"ref":"变量 ID"} 或 {"op":"add/sub/mul/div/pow/min/max","args":[两个表达式]}，最多 4 个输入。memory 组件仅在系统允许时使用，需用户确认。
chart kind 只允许 bar 或 line。choice/checklist 2–12 项，form 1–8 项，chart 1–24 个数据点。id 使用简单的英文字母、数字、下划线或连字符且不重复。交互提交仅发送用户选择作为下一条消息，不会直接执行外部操作。文档不可自动保存到外部服务。
若用户明确要求不要交互组件，则不要使用。
"""

def text(v,maxlen=160,empty=False):
    if not isinstance(v,str) or len(v)>maxlen or (not empty and not v.strip()):
        raise ValueError("invalid text")
    return v

def ident(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",v):raise ValueError("invalid id")
    return v

def arr(v,lo,hi):
    if not isinstance(v,list) or not lo<=len(v)<=hi:raise ValueError("invalid list")
    return v

def options(v,lo=2,hi=12):
    rows=[];seen=set()
    for x in arr(v,lo,hi):
        if not isinstance(x,dict):raise ValueError("invalid option")
        i=ident(x.get("id"))
        if i in seen:raise ValueError("duplicate id")
        seen.add(i);rows.append({"id":i,"label":text(x.get("label"),240)})
    return rows

def number(v):
    if type(v) not in (int,float) or abs(v)>1e12 or not math.isfinite(v):raise ValueError("invalid number")
    return v

def expression(v,ids,depth=0):
    if depth>8:raise ValueError("expression depth")
    if type(v) in (int,float):return number(v)
    if not isinstance(v,dict):raise ValueError("invalid expression")
    if "ref" in v:
        ref=ident(v["ref"])
        if ref not in ids:raise ValueError("unknown variable")
        return {"ref":ref}
    op=v.get("op")
    if op not in ("add","sub","mul","div","pow","min","max"):raise ValueError("invalid operation")
    return {"op":op,"args":[expression(x,ids,depth+1) for x in arr(v.get("args"),2,2)]}

def validate(v):
    if not isinstance(v,dict):raise ValueError("invalid component")
    kind=v.get("type")
    out={"type":kind,"title":text(v.get("title"),120)}
    if kind in ("choice","checklist"):
        key="options" if kind=="choice" else "items"
        out[key]=options(v.get(key))
        if kind=="choice":out["multiple"]=v.get("multiple") is True
    elif kind=="form":
        fields=[];seen=set()
        for f in arr(v.get("fields"),1,8):
            if not isinstance(f,dict):raise ValueError("invalid field")
            i=ident(f.get("id"));k=f.get("type")
            if i in seen or k not in ("text","number","select","checkbox"):raise ValueError("invalid field")
            seen.add(i)
            item={"id":i,"label":text(f.get("label"),120),"type":k,"required":f.get("required") is True}
            if k=="select":
                opts=[text(x,160) for x in arr(f.get("options"),2,12)]
                if len(set(opts))!=len(opts):raise ValueError("duplicate options")
                item["options"]=opts
            fields.append(item)
        out["fields"]=fields
    elif kind=="chart":
        k=v.get("kind")
        if k not in ("bar","line"):raise ValueError("invalid chart")
        out["kind"]=k;out["unit"]=text(v.get("unit",""),32,True)
        points=[]
        for point in arr(v.get("data"),1,24):
            if not isinstance(point,dict):raise ValueError("invalid point")
            val=point.get("value")
            if type(val) not in (int,float) or abs(val)>1e12 or not math.isfinite(val):raise ValueError("invalid value")
            points.append({"label":text(point.get("label"),80),"value":val})
        out["data"]=points
        return out
    elif kind=="calculator":
        inputs=[];ids=set()
        for item in arr(v.get("inputs"),1,4):
            if not isinstance(item,dict):raise ValueError("invalid input")
            i=ident(item.get("id"))
            lo,hi,step,value=[number(item.get(k)) for k in ("min","max","step","value")]
            if i in ids or not lo<hi or not 0<step<=hi-lo or not lo<=value<=hi:raise ValueError("invalid slider")
            ids.add(i);inputs.append({"id":i,"label":text(item.get("label"),120),"min":lo,"max":hi,"step":step,"value":value})
        out.update(inputs=inputs,expression=expression(v.get("expression"),ids),unit=text(v.get("unit",""),32,True))
        return out
    elif kind=="record":
        from .memo_assistant import normalize
        out.update(normalize(v))
        return out
    elif kind=="memory":
        out["body"]=text(v.get("body"),500)
        return out
    elif kind=="document":
        out["body"]=text(v.get("body"),12000,True)
    else:raise ValueError("unknown component")
    out["submit"]=text(v.get("submit","提交"),32)
    return out

def validate_many(items):
    return [validate(v) for v in arr(items,0,MAX_COMPONENTS)]

def suffix_len(value,marker):
    for n in range(min(len(value),len(marker)-1),0,-1):
        if value.endswith(marker[:n]):return n
    return 0

class Parser:
    """Recognize markers split across arbitrary upstream chunks; never leak block JSON."""
    def __init__(self):
        self.pending="";self.raw="";self.inside=False;self.oversize=False;self.count=0;self.has_text=False
    def delta(self,s):
        if not s:return []
        if s.strip():self.has_text=True
        return [{"type":"delta","text":s}]
    def feed(self,chunk):
        self.pending+=chunk
        result=[]
        while self.pending:
            marker=CLOSE if self.inside else OPEN
            i=self.pending.find(marker)
            if i<0:
                n=suffix_len(self.pending,marker)
                head=self.pending[:-n] if n else self.pending
                self.pending=self.pending[-n:] if n else ""
                if self.inside:
                    if not self.oversize:
                        self.raw+=head
                        if len(self.raw)>MAX_RAW:self.raw="";self.oversize=True
                else:result+=self.delta(head)
                break
            head=self.pending[:i]
            self.pending=self.pending[i+len(marker):]
            if self.inside:
                try:
                    if self.oversize or len(self.raw)+len(head)>MAX_RAW or self.count>=MAX_COMPONENTS:raise ValueError("component limit")
                    raw=json.loads(self.raw+head)
                    if isinstance(raw,dict) and raw.get("type")=="system.tool":
                        from .system_tools import validate as validate_tool
                        obj=validate_tool(raw)
                        self.count+=1;result.append({"type":"system_tool","item":obj})
                    elif isinstance(raw,dict) and raw.get("type")=="memo.capture":
                        from .memo_assistant import validate_capture
                        obj=validate_capture(raw)
                        self.count+=1;result.append({"type":"memo_capture","item":obj})
                    else:
                        obj=validate(raw)
                        self.count+=1;result.append({"type":"component","item":obj})
                except (ValueError,TypeError,OverflowError,RecursionError):
                    result.append({"type":"warning","text":"模型返回了无法显示的交互组件，已忽略。"})
                self.raw="";self.inside=False;self.oversize=False
            else:
                result+=self.delta(head);self.inside=True;self.raw=""
        return result
    def finish(self):
        if self.inside:
            self.pending="";self.raw="";self.inside=False
            return [{"type":"warning","text":"交互组件未完整生成，已忽略。"}]
        p=self.pending;self.pending=""
        return self.delta(p)

def wants_component(question):
    """Only introduce the component protocol when the user's task clearly benefits."""
    if not isinstance(question,str):return False
    q=question.lower()
    if re.search(r"不要.{0,8}(交互|组件|表单|图表)|纯文本|不要格式|no (?:ui|interactive)|plain text",q):return False
    return bool(re.search(r"交互式|交互组件|滑块|计算器|选择题|选项让我选|表单|可编辑|可视化|图表|任务清单|记住|保存.{0,4}记忆|interactive|calculator|slider|editable|chart|checklist|multiple.choice",q))
