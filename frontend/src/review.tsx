import {useMemo,useState} from "react";
import {ArrowUpRight,Search} from "lucide-react";
export type ReviewThread={id:string;title:string;updated:number;archived?:boolean;messages:{id:string;role:"user"|"assistant";content:string;sentAt?:number;images?:string[];files?:unknown[];generatedImages?:string[]}[]};
type Turn={key:string;thread:string;message?:string;title:string;question:string;answer:string;at:number;legacy:boolean;count?:number};
const compact=(s:string,n:number)=>{const x=s.replace(/\s+/g," ").trim();return x.length>n?x.slice(0,n)+"…":x};
const valid=(t:unknown):t is number=>typeof t==="number"&&Number.isFinite(t)&&t>0&&t<=8640000000000000;
const day=(t:number)=>{const d=new Date(t);return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")};
export function reviewTurns(threads:ReviewThread[]):Turn[]{
 const result:Turn[]=[];
 for(const t of threads){
  const old:typeof t.messages=[];
  for(let i=0;i<t.messages.length;i++){
   const m=t.messages[i];if(m.role!=="user")continue;
   if(!m.content.trim()&&!m.images?.length&&!m.files?.length)continue;
   const a=t.messages[i+1]?.role==="assistant"?t.messages[i+1]:undefined;
   if(!valid(m.sentAt)){old.push(m);continue}
   result.push({key:t.id+":"+m.id,thread:t.id,message:m.id,title:t.title,question:m.content||"图片或文件对话",answer:a?.content|| (a?.generatedImages?.length?"已生成图片":""),at:m.sentAt,legacy:false});
  }
  if(old.length&&valid(t.updated)){
   const m=old[old.length-1],i=t.messages.indexOf(m),a=t.messages[i+1]?.role==="assistant"?t.messages[i+1]:undefined;
   result.push({key:t.id+":legacy",thread:t.id,message:m.id,title:t.title,question:m.content||"图片或文件对话",answer:a?.content||"",at:t.updated,legacy:true,count:old.length});
  }
 }
 return result.sort((a,b)=>b.at-a.at);
}
export function Review({threads,open}:{threads:ReviewThread[];open:(thread:string,message?:string)=>void}){
 const [query,setQuery]=useState(""),[limit,setLimit]=useState(30);
 const turns=useMemo(()=>reviewTurns(threads),[threads]);
 const matching=useMemo(()=>{const q=query.trim().toLowerCase();return turns.filter(x=>!q||(x.title+" "+x.question+" "+x.answer).toLowerCase().includes(q))},[turns,query]);
 const groups=new Map<string,Turn[]>();
 for(const t of matching.slice(0,limit)){const key=day(t.at);const list=groups.get(key)||[];list.push(t);groups.set(key,list)}
 const today=day(Date.now()),yesterday=new Date();yesterday.setDate(yesterday.getDate()-1);
 return <section aria-label="对话时间线"><label className="history-search library-search"><Search size={18}/><input aria-label="搜索回顾" placeholder="搜索对话内容" value={query} onChange={e=>{setQuery(e.target.value);setLimit(30)}}/></label>
 {!turns.length?<p className="record-empty">与 May 的对话会自动出现在这里。</p>:!matching.length?<p className="record-empty">没有匹配的回顾</p>:<div className="review-timeline">{Array.from(groups,([date,list])=><section key={date} className="review-day"><h3>{date===today?"今天":date===day(yesterday.getTime())?"昨天":date}</h3>{list.map(x=><button type="button" className="review-entry" key={x.key} onClick={()=>open(x.thread,x.message)}><span className="review-dot"/><span className="review-text"><small>{x.legacy?"旧对话 · 最后更新时间 · "+x.count+" 次提问":new Date(x.at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",hour12:false})}{x.title&&" · "+x.title}</small><b>{compact(x.question,160)}</b>{x.answer&&<p>{compact(x.answer,210)}</p>}<span className="review-link">回到对话 <ArrowUpRight size={13}/></span></span></button>)}</section>)}</div>}
 {matching.length>limit&&<button className="text-link review-more" onClick={()=>setLimit(n=>n+30)}>查看更多</button>}
 </section>
}
