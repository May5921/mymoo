import {useEffect,useMemo,useRef,useState} from "react";
import {ArrowUpRight,Search} from "lucide-react";
export type ReviewThread={id:string;title:string;updated:number;archived?:boolean;messages:{id:string;role:"user"|"assistant";content:string;sentAt?:number;images?:string[];files?:unknown[];generatedImages?:string[]}[]};
type Session={id:string;title:string;at:number;excerpt:string;search:string;version:string;count:number};
const compact=(s:string,n:number)=>{const x=s.replace(/\s+/g," ").trim();return x.length>n?x.slice(0,n)+"…":x};
const day=(t:number)=>{const d=new Date(t);return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")};
export function reviewSessions(threads:ReviewThread[]):Session[]{
 return threads.filter(t=>t.messages.length&&Number.isFinite(t.updated)&&t.updated>0&&t.updated<=8640000000000000).map(t=>{
  const questions=t.messages.filter(m=>m.role==="user"&&m.content.trim());
  const first=questions[0]?.content||"",last=questions.at(-1)?.content||"";
  const answer=[...t.messages].reverse().find(m=>m.role==="assistant"&&m.content.trim())?.content||"";
  const excerpt=[first&&compact(first,65),last&&last!==first?compact(last,65):"",answer&&compact(answer,100)].filter(Boolean).join("；")||"图片或文件对话";
  return {id:t.id,title:t.title||"未命名对话",at:t.updated,count:t.messages.length,version:t.updated+":"+t.messages.length,excerpt,search:[t.title,...t.messages.map(m=>m.content)].join("\n").toLowerCase()};
 }).sort((a,b)=>b.at-a.at);
}
export function Review({threads,open,api,summaryReady}:{threads:ReviewThread[];open:(thread:string,message?:string)=>void;api:(path:string,payload?:unknown,timeout?:number)=>Promise<any>;summaryReady:boolean}){
 const [query,setQuery]=useState(""),[limit,setLimit]=useState(10),[summaries,setSummaries]=useState<Record<string,{version:string;summary:string}>>({});
 const attempted=useRef(new Set<string>()),inFlight=useRef(false),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[]);
 const sessions=useMemo(()=>reviewSessions(threads),[threads]);
 const matching=useMemo(()=>{const q=query.trim().toLowerCase();return sessions.filter(x=>!q||x.search.includes(q)||summaries[x.id]?.summary.toLowerCase().includes(q))},[sessions,query,summaries]);
 const displayed=matching.slice(0,limit);
 const signature=JSON.stringify(displayed.map(x=>[x.id,x.version]));
 useEffect(()=>{
  if(!summaryReady||inFlight.current)return;
  const pending=displayed.filter(x=>!attempted.current.has(x.id+":"+x.version)).slice(0,10);
  if(!pending.length)return;
  const keys=pending.map(x=>x.id+":"+x.version);keys.forEach(x=>attempted.current.add(x));inFlight.current=true;
  api("review/summary",{sessions:pending.map(x=>({id:x.id,updated:x.at,count:x.count}))},115000).then(data=>{
   if(!mounted.current||!Array.isArray(data.items))return;
   const next:Record<string,{version:string;summary:string}>={};
   for(const item of data.items){const expected=pending.find(x=>x.id===item.id);if(expected&&item.version===expected.version&&typeof item.summary==="string"&&item.summary.trim())next[item.id]={version:item.version,summary:item.summary}}
   setSummaries(old=>({...old,...next}));
  }).catch(()=>{}).finally(()=>{inFlight.current=false});
 },[signature,summaryReady]);
 const groups=new Map<string,Session[]>();
 for(const t of displayed){const key=day(t.at);const list=groups.get(key)||[];list.push(t);groups.set(key,list)}
 const today=day(Date.now()),yesterday=new Date();yesterday.setDate(yesterday.getDate()-1);
 return <section aria-label="对话时间线"><label className="history-search library-search"><Search size={18}/><input aria-label="搜索回顾" placeholder="搜索对话内容" value={query} onChange={e=>{setQuery(e.target.value);setLimit(10)}}/></label>
 {!sessions.length?<p className="record-empty">与 May 的对话会自动出现在这里。</p>:!matching.length?<p className="record-empty">没有匹配的回顾</p>:<div className="review-timeline" aria-label="按日期排列的会话摘要">{Array.from(groups,([date,list])=><section key={date} className="review-day" aria-label={date===today?"今天":date===day(yesterday.getTime())?"昨天":date}>{list.map(x=>{const summary=summaries[x.id]?.version===x.version?summaries[x.id]?.summary:undefined;return <button type="button" className="review-entry" key={x.id} onClick={()=>open(x.id)}><span className="review-dot"/><span className="review-text"><small><time dateTime={new Date(x.at).toISOString()}>{date===today?"今天":date===day(yesterday.getTime())?"昨天":date} {new Date(x.at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",hour12:false})}</time> · 最后更新</small><b>{x.title}</b><p>{summary||x.excerpt}</p><span className="review-link">{summary?"会话摘要":"对话摘录"} · 回到对话 <ArrowUpRight size={13}/></span></span></button>})}</section>)}</div>}
 {matching.length>limit&&<button className="text-link review-more" onClick={()=>setLimit(n=>n+10)}>查看更多</button>}
 </section>
}
