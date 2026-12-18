"""Deterministic quality ranking for public MIO content. Evidence is not truth."""
import math,re,unicodedata
from collections import Counter
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qsl,urlencode
from .context import terms

TECH=re.compile(r"GitHub|Hacker News|V2EX|开发者|MCP|SDK|CUDA|内核|编译器|模型权重|代码框架|API 接口|NAS|服务器部署",re.I)
EVENT=re.compile(r"刚刚|突发|今日|热搜|最新战报|直播中|实时|快讯|速报|盘中|涨停|今日起|紧急通知")
PROMO=re.compile(r"抽奖|领红包|博彩|赌博|成人直播|成人视频|加微信|私信领取|点击领取|免费领取.{0,8}限时|广告合作|直播带货")
TOPICS=(
 ("阅读",r"读书|书单|书籍|小说|文学|书评"),
 ("生活",r"生活|家居|家务|收纳|穿搭|衣柜|护肤|通勤|装修|睡眠|消费|好物|经验|日常"),
 ("美食",r"美食|做饭|料理|早餐|菜谱|火锅|烘焙|咖啡|餐厅|厨房"),
 ("旅行",r"旅行|旅游|漫步|城市|建筑|风景|徒步|摄影|博物馆"),
 ("知识",r"科普|科学|数学|物理|历史|地理|天文|自然|动物|宇宙|知识|考古|纪录片|实验"),
 ("学习与成长",r"学习|大学|校园|学生|考研|英语|心理|效率|成长|职场|工作方法"),
 ("文娱",r"电影|影视|音乐|动漫|剧集|演出|绘画|艺术|游戏|手工|创作"),
 ("运动",r"运动|健身|跑步|足球|篮球|游泳|骑行|体育"),
 ("社会与商业",r"经济|社会|商业|公司|消费|就业|城市|市场|创业"),
 ("科技",r"人工智能|DeepSeek|ChatGPT|Gemini|手机|电脑|数码|AI|科技|软件|App|设计"),
)
def topic(x):
    cat=x.get("category","")
    if cat in ("阅读","知识","美食","运动","旅行","文娱","生活","学习与成长","科技","社会与商业"):return cat
    if x.get("source","")=="微信读书":return "阅读"
    title=x.get("title","")
    for name,pattern in TOPICS:
        if re.search(pattern,title,re.I):return name
    if cat=="生活与实用":return "生活"
    if cat=="商业与社会":return "社会与商业"
    return "其他"
def title_key(title):
    title=unicodedata.normalize("NFKC",title).casefold()
    return re.sub(r"[\W_]+","",title)
def canonical_url(url):
    try:
        p=urlsplit(url);host=(p.hostname or "").lower().removeprefix("www.")
        path=p.path.rstrip("/")
        if host in ("bilibili.com","m.bilibili.com"):
            m=re.fullmatch(r"/video/(BV[0-9A-Za-z]{10})",path)
            if m:return "bilibili.com/video/"+m[1]
        if host in ("x.com","twitter.com","mobile.twitter.com"):
            m=re.search(r"/status/(\d+)$",path)
            if m:return "x.com/status/"+m[1]
        q=urlencode(sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in ("spm_id_from","from","share_source","share_medium","share_plat","fbclid","gclid")))
        return host+path+("?"+q if q else "")
    except (ValueError,TypeError):return ""
def dedup(rows):
    # Strong equality only: no speculative grouping of unrelated stories.
    links=set();titles=set();out=[]
    for x in rows:
        u=canonical_url(x.get("sourceUrl",""));t=title_key(x.get("title",""))
        if not u or not t or u in links or (len(t)>=10 and t in titles):continue
        links.add(u);titles.add(t);out.append(x)
    return out
def date_age(value,now):
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
        days=(now-dt).total_seconds()/86400
        return max(0,days) if days>=-1 else None
    except (ValueError,TypeError,AttributeError):return None
def observation_age(x,now):
    return date_age(x.get("marketPeriod",""),now)
def age(x,now):
    actual=date_age(x.get("publishedAt",""),now)
    return actual if actual is not None else observation_age(x,now)
def evidence(x):
    # Explicit evidence kinds; Tavily and RSS alone are not proof of popularity.
    if x.get("metricKind") in ("播放","月阅读","点赞","收藏","评论") and type(x.get("metricValue")) is int and x["metricValue"]>=0:return "measured"
    if type(x.get("marketRank")) is int and x["marketRank"]>0 and x.get("marketEvidence"):return "ranked"
    if x.get("sourceArchive") and x.get("archiveCount",0)>0:return "archive"
    if x.get("marketEvidence")=="每周必看入选":return "selected"
    return "unverified"
def rank(x,now,interest=frozenset(),liked=frozenset(),mode="discover"):
    e=evidence(x);r=x.get("marketRank")
    base={"measured":.58,"ranked":.50,"archive":.34,"selected":.30,"unverified":.12}[e]
    if type(r) is int and r>0:base+=.30/(1+math.log(r))
    if e=="archive":base+=min(.13,.035*math.log2(max(1,x.get("archiveCount",1))))
    # Normalize popularity inside each source with ranks. Raw cross-platform counts never compete directly.
    a=age(x,now);observed=observation_age(x,now)
    if mode=="discover":
        if a is not None:base+=.23*math.exp(-a/12)
        elif observed is not None:base+=.12*math.exp(-observed/10)
        if a is not None and a>14 and EVENT.search(x["title"]):base-=.34
    elif EVENT.search(x["title"]) and a is not None and a>7:base-=.24
    if x.get("summary") and not x.get("sourceArchive") and len(x["summary"])>=80:base+=.025
    if TECH.search(x.get("source","")+" "+x["title"]):base-=.19
    if PROMO.search(x["title"]):base-=.8
    tokens=terms(x["title"]+" "+topic(x))
    base+=min(.10,.02*len(tokens&interest))+min(.08,.015*len(tokens&liked))
    return base
def select(rows,source_group,now,interest=frozenset(),liked=frozenset(),mode="discover",size=20):
    # Rank before dedup so the strongest evidence survives. Diversify by topic and publisher.
    ordered=sorted(rows,key=lambda x:(rank(x,now,interest,liked,mode),x.get("key","")),reverse=True)
    pending=dedup(ordered);out=[]
    while pending:
        counts=Counter();topics=Counter();specialist=0;unknown=0;batch=[]
        for x in pending:
            g=source_group(x);t=topic(x);tech=bool(TECH.search(x.get("source","")+" "+x["title"]));uncertain=evidence(x)=="unverified"
            if counts[g]>=5 or topics[t]>=5 or (tech and specialist>=3) or (uncertain and unknown>=4):continue
            batch.append(x);counts[g]+=1;topics[t]+=1;specialist+=int(tech);unknown+=int(uncertain)
            if len(batch)==size:break
        if len(batch)<size:
            ids={x["key"] for x in batch}
            # Relax topic/source quotas first; keep unverified items behind evidence-backed items.
            rest=[x for x in pending if x["key"] not in ids]
            rest.sort(key=lambda x:evidence(x)=="unverified")
            batch.extend(rest[:size-len(batch)])
        ids={x["key"] for x in batch}
        if not ids:break
        out.extend(batch);pending=[x for x in pending if x["key"] not in ids]
    return out
