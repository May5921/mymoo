"""Bounded extractive conversation context, no additional model call."""
import re

def terms(text):
    words=re.findall(r"[a-zA-Z0-9_]{2,}|[\u3400-\u9fff]+",text.lower())
    result=set()
    for w in words:
        if re.fullmatch(r"[\u3400-\u9fff]+",w):
            result.update(w[i:i+2] for i in range(len(w)-1))
        else:result.add(w)
    return result

def select(messages, budget=32000, archive_budget=5000, recent_count=24):
    """Keep newest messages verbatim; select relevant excerpts from older turns."""
    last=messages[-1]
    if len(last["content"])>budget:raise ValueError("单条消息过长，请缩短到 32000 字符以内")
    recent=[];used=0;image_count=0
    for m in reversed(messages):
        size=len(m["content"])+100
        n=len(m.get("images",[]))
        if recent and (used+size>budget or len(recent)>=recent_count or image_count+n>12):break
        recent.append(m);used+=size;image_count+=n
    recent.reverse()
    old=messages[:len(messages)-len(recent)]
    q=terms(last["content"])
    ranked=[]
    for i,m in enumerate(old):
        t=m["content"]
        if not t.strip():continue
        chunks=[t[j:j+1000] for j in range(0,min(len(t),50000),900)]
        best=max(chunks,key=lambda c:len(terms(c)&q))
        score=len(terms(best)&q)
        if score:ranked.append((score,i,m["role"],best))
    ranked.sort(key=lambda x:(x[0],x[1]),reverse=True)
    selected=[];size=0;seen=set()
    for _,i,role,excerpt in ranked:
        if len(excerpt)+size>archive_budget:continue
        if excerpt in seen:continue
        selected.append((i,role,excerpt));size+=len(excerpt)+40;seen.add(excerpt)
    selected.sort()
    return recent,[{"role":role,"excerpt":excerpt} for _,role,excerpt in selected],len(old)
