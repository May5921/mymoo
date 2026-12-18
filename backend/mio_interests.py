"""Local-only public-topic signals from May and Memo. No raw chat or note text is saved."""
import re,time
from collections import Counter
LIMIT=8
TOPICS={
 "AI模型":r"人工智能|DeepSeek|ChatGPT|Gemini|Claude|\bAI\b|大模型|模型更新|模型评测",
 "开源项目":r"开源|GitHub",
 "产品设计":r"UI/UX|\bUX\b|UI设计|产品设计|交互设计|界面设计|Material\s*3|设计案例",
 "编程开发":r"编程|Python|JavaScript|前端|后端|软件开发|独立开发",
 "科研论文":r"科研|论文|arXiv|学术|科学研究",
 "英语学习":r"英语|六级|四六级|CET[- ]?[46]|英文学习",
 "免费资源":r"免费资源|免费工具|免费额度|免费服务|学生优惠|学生权益|学生云|教育优惠",
 "游戏":r"游戏|Steam|王者荣耀|电竞",
 "电影动漫":r"电影|动漫|影视|剧集",
 "历史":r"历史|考古|古代",
 "建筑":r"建筑|建筑设计",
 "摄影":r"摄影|相机",
 "阅读":r"读书|书单|书评|文学|小说",
 "美食":r"美食|菜谱|烹饪|料理",
 "旅行":r"旅行|旅游|徒步",
 "体育":r"体育|篮球|足球|赛事",
 "创业商业":r"创业|商业案例|商业模式|副业|独立开发者",
 "穿搭":r"穿搭|服饰|时尚",
 "宠物":r"宠物|猫咪|狗狗",
 "汽车":r"汽车|新能源车|电动车",
}
PATTERNS={k:re.compile(v,re.I) for k,v in TOPICS.items()}
NEG=re.compile(r"不喜欢|不感兴趣|不关注|不想看|不要|别推荐|排除|屏蔽|不推|拒绝|不看|不需要")
POS=re.compile(r"我.{0,12}(?:喜欢|关注|感兴趣|想看|爱看|想了解|希望看到)|(?:以后|平时|长期|每天).{0,8}(?:推荐|关注|想看)|(?:给我|帮我).{0,5}(?:多推荐|持续关注|长期关注)")
SPLIT=re.compile(r"[。！？；;\n，,]+")
def topics(text):return {k for k,p in PATTERNS.items() if p.search(text)}
def tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS mio_interest_settings(uid TEXT PRIMARY KEY,may INTEGER NOT NULL,memo INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS mio_learned_interests(uid TEXT NOT NULL,topic TEXT NOT NULL,PRIMARY KEY(uid,topic))")
def settings(c,uid):
    tables(c)
    row=c.execute("SELECT may,memo FROM mio_interest_settings WHERE uid=?",(uid,)).fetchone()
    return (bool(row[0]),bool(row[1])) if row else (False,False)
def memo_topics(c,uid):
    cutoff=int(time.time()*1000)-30*86400000
    hits=Counter()
    for title,kind in c.execute("SELECT title,kind FROM personal_records WHERE uid=? AND updated>=? AND (kind='note' OR done=0) ORDER BY updated DESC LIMIT 40",(uid,cutoff)):
        if NEG.search(title):continue
        for t in topics(title):hits[t]+=2 if kind!="note" else 1
    return [t for t,n in hits.most_common(6) if n>=2]
def state(c,uid):
    may,memo=settings(c,uid)
    learned=[t for t, in c.execute("SELECT topic FROM mio_learned_interests WHERE uid=? ORDER BY topic",(uid,)) if t in TOPICS] if may else []
    return {"learnFromMay":may,"learnFromMemo":memo,"mayTopics":learned,"memoTopics":memo_topics(c,uid) if memo else []}
def change(c,uid,p):
    may,memo=settings(c,uid)
    for key in ("learnFromMay","learnFromMemo","clearLearned"):
        if key in p and type(p[key]) is not bool:raise ValueError("无效兴趣联动设置")
    may=p.get("learnFromMay",may);memo=p.get("learnFromMemo",memo)
    c.execute("INSERT OR REPLACE INTO mio_interest_settings VALUES(?,?,?)",(uid,int(may),int(memo)))
    if not may or p.get("clearLearned"):c.execute("DELETE FROM mio_learned_interests WHERE uid=?",(uid,))
def observe(store,uid,question):
    if not isinstance(question,str) or len(question)>1000 or chr(96)*3 in question:return False
    added=set();removed=set()
    for clause in SPLIT.split(question):
        if re.search(r"不要.{0,6}(记录|记住|学习|保存|分析)|别.{0,6}(记住|记录|保存)",clause):return False
        if NEG.search(clause):removed.update(topics(clause));continue
        if POS.search(clause):added.update(topics(clause))
    added-=removed
    if not added and not removed:return False
    with store.db() as c:
        may,_=settings(c,uid)
        if not may:return False
        changed=False
        for t in sorted(removed):changed=bool(c.execute("DELETE FROM mio_learned_interests WHERE uid=? AND topic=?",(uid,t)).rowcount) or changed
        for t in sorted(added):changed=bool(c.execute("INSERT OR IGNORE INTO mio_learned_interests VALUES(?,?)",(uid,t)).rowcount) or changed
        if changed:
            c.execute("INSERT INTO mio_preferences VALUES(?, '', 1) ON CONFLICT(uid) DO UPDATE SET rev=rev+1",(uid,))
            c.execute("DELETE FROM mio_digest WHERE uid=?",(uid,))
        return changed
def custom_phrases(clause):
    clause=re.sub(r"^(?:我)?(?:只想看|只看|只关注|希望看到|想看|想关注|关注|喜欢|推荐|不要|不喜欢|不想看|不关注|不感兴趣|排除|屏蔽|别推荐|不推|不看|不需要)\s*","",clause.strip())
    return {x.strip().lower() for x in re.split(r"[、/]+",clause) if 2<=len(x.strip())<=60}
def profile(pref):
    positive=set();negative=set();words=set();excluded=set()
    brief=pref.get("brief","")
    for clause in SPLIT.split(brief):
        target=topics(clause);phrases=custom_phrases(clause)
        if NEG.search(clause):negative.update(target);excluded.update(phrases)
        else:positive.update(target);words.update(phrases)
    automatic=set(pref.get("mayTopics",[]))|set(pref.get("memoTopics",[]))
    if re.search(r"只(?:想看|看|关注|推荐)|仅(?:看|关注|推荐)",brief):automatic=set()
    return positive-negative,automatic-negative,negative,words-excluded,excluded
def select(rows,pref,source_group,now):
    from . import mio_quality as q
    manual,automatic,negative,words,excluded=profile(pref)
    if not (manual or automatic or words):return []
    scored=[]
    for x in rows:
        title=x.get("title","");t=topics(title)
        if q.PROMO.search(title) or t&negative or any(w in title.lower() for w in excluded):continue
        a=q.age(x,now)
        if a is not None and a>14 and q.EVENT.search(title):continue
        explicit=bool(t&manual or any(w in title.lower() for w in words))
        inferred=bool(t&automatic)
        if not explicit and not inferred:continue
        score=(3 if explicit else 1)+q.rank(x,now)
        scored.append((score,x))
    ordered=q.dedup([x for _,x in sorted(scored,key=lambda z:(z[0],z[1].get("key","")),reverse=True)])
    out=[];sources=Counter()
    for x in ordered:
        g=source_group(x)
        if sources[g]>=3:continue
        sources[g]+=1;out.append(x)
        if len(out)>=LIMIT:break
    return out

def curate(data,pref):
    from datetime import datetime,timezone
    from urllib.parse import urlsplit
    items=select([x for x in data.get("items",[]) if pref.get("votes",{}).get(x.get("key"))!="hide"],pref,lambda x:urlsplit(x.get("sourceUrl","")).hostname or "",datetime.now(timezone.utc))
    reason="" if items else "no_match" if pref.get("brief") or pref.get("mayTopics") or pref.get("memoTopics") else "no_interests"
    return {**data,"items":items,"total":len(items),"selection":"personal","empty_reason":reason}
