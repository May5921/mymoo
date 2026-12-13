import React, {useState,useEffect,useRef} from "react";
import {createRoot} from "react-dom/client";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {Menu,SquarePen,ChevronDown,ArrowUp,Square,Globe,Copy,RotateCcw,Trash2,X,Settings,MessageCircle} from "lucide-react";
import "./style.css";

type Model={id:string;name:string};
type Source={id:string;title:string;url:string;snippet:string;date?:string;provider?:string};
type Message={id:string;role:"user"|"assistant";content:string;sources?:Source[];model?:string;error?:string;stopped?:boolean};
type Thread={id:string;title:string;messages:Message[];updated:number};
type Config={models:Model[];search:boolean};
const key="may:threads:v1";
const uid=()=>crypto.randomUUID();
const empty=():Thread=>({id:uid(),title:"新对话",messages:[],updated:Date.now()});
function load():Thread[]{
  try { const v=JSON.parse(localStorage.getItem(key)||"[]");return Array.isArray(v)?v.filter(x=>x&&typeof x.id==="string"&&Array.isArray(x.messages)):[]; } catch{return []}
}
const initial=load();
const start=initial[0]||empty();
function App(){
 const [threads,setThreads]=useState<Thread[]>(initial.length?initial:[start]);
 const [active,setActive]=useState(start.id);
 const [config,setConfig]=useState<Config>({models:[],search:false});
 const [model,setModel]=useState("");
 const [input,setInput]=useState("");
 const [search,setSearch]=useState(false);
 const [drawer,setDrawer]=useState(false);
 const [settings,setSettings]=useState(false);
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const [notice,setNotice]=useState("");
 const [configError,setConfigError]=useState("");
 const [ready,setReady]=useState(false);
 const controller=useRef<AbortController|null>(null);
 const scroll=useRef<HTMLDivElement|null>(null);
 const textarea=useRef<HTMLTextAreaElement|null>(null);
 const stick=useRef(true);
 const thread=threads.find(t=>t.id===active)||threads[0];
 const messages=thread?.messages||[];
 useEffect(()=>{fetch("/api/config").then(async r=>{if(!r.ok)throw Error("无法连接 May 服务");return r.json()}).then((c:Config)=>{setConfig(c);let saved="";try{saved=localStorage.getItem("may:model")||""}catch{}setModel(c.models.some(m=>m.id===saved)?saved:c.models[0]?.id||"");setReady(true)}).catch(e=>setConfigError(e.message))},[]);
 useEffect(()=>{try{localStorage.setItem(key,JSON.stringify(threads))}catch{setNotice("浏览器存储空间不足，部分对话可能无法保存")}},[threads]);
 useEffect(()=>{try{localStorage.setItem("may:model",model)}catch{}},[model]);
 useEffect(()=>{if(stick.current&&scroll.current)scroll.current.scrollTop=scroll.current.scrollHeight},[messages,status]);
 useEffect(()=>{stick.current=true;if(scroll.current)scroll.current.scrollTop=scroll.current.scrollHeight},[active]);
 useEffect(()=>{if(textarea.current){textarea.current.style.height="auto";textarea.current.style.height=Math.min(textarea.current.scrollHeight,150)+"px"}},[input]);
 const mutate=(id:string,fn:(t:Thread)=>Thread)=>setThreads(prev=>prev.map(t=>t.id===id?fn(t):t));
 const patch=(tid:string,mid:string,fn:(m:Message)=>Message)=>mutate(tid,t=>({...t,messages:t.messages.map(m=>m.id===mid?fn(m):m)}));
 function fresh(){if(busy)return;const t=empty();setThreads(p=>[t,...p.filter(x=>x.messages.length)]);setActive(t.id);setInput("");setDrawer(false);setNotice("");}
 function remove(id:string){if(busy||!confirm("删除这段对话？此操作不可撤销。"))return;const next=threads.filter(t=>t.id!==id);if(!next.length)next.push(empty());setThreads(next);if(active===id)setActive(next[0].id)}
 async function generate(tid:string,history:Message[]){
  if(busy||controller.current||!model)return;
  const mid=uid(),ctrl=new AbortController();controller.current=ctrl;
  setBusy(true);setStatus("正在连接");setNotice("");stick.current=true;
  mutate(tid,t=>({...t,title:t.title==="新对话"?(history.find(m=>m.role==="user")?.content.trim().slice(0,30)||"新对话"):t.title,updated:Date.now(),messages:[...history,{id:mid,role:"assistant",content:"",model}]}));
  try{
   const response=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json","X-May-Request":"1"},body:JSON.stringify({model,search,messages:history.filter(m=>!m.error&&m.content).map(({role,content})=>({role,content}))}),signal:ctrl.signal});
   if(!response.ok){const j=await response.json().catch(()=>({}));throw Error(j.error||"请求失败 "+response.status)}
   if(!response.body)throw Error("浏览器不支持流式响应");
   const reader=response.body.getReader(),decoder=new TextDecoder();
   let buffer="",done=false,reply="";
   function receive(line:string){
    if(!line.trim())return;
    const e=JSON.parse(line);
    if(e.type==="delta"&&typeof e.text==="string"){reply+=e.text;patch(tid,mid,m=>({...m,content:reply}));setStatus("")}
    else if(e.type==="status")setStatus(e.text);
    else if(e.type==="sources")patch(tid,mid,m=>({...m,sources:e.items}));
    else if(e.type==="transport"&&e.mode==="json")setStatus("模型正在返回完整响应");
    else if(e.type==="error")throw Error(e.text);
    else if(e.type==="done")done=true;
   }
   try{
    while(true){const next=await reader.read();if(next.done)break;buffer+=decoder.decode(next.value,{stream:true});let i:number;while((i=buffer.indexOf("\n"))>=0){receive(buffer.slice(0,i));buffer=buffer.slice(i+1)}}
    buffer+=decoder.decode();if(buffer.trim())receive(buffer);
    if(!done)throw Error("连接提前结束，请重试");
    if(!reply.trim())throw Error("模型没有返回文本，请重试");
   }finally{await reader.cancel().catch(()=>{});reader.releaseLock()}
  }catch(e){
   if(ctrl.signal.aborted)patch(tid,mid,m=>({...m,stopped:true}));
   else patch(tid,mid,m=>({...m,error:e instanceof Error?e.message:"请求失败"}));
  }finally{if(controller.current===ctrl)controller.current=null;setBusy(false);setStatus("")}
 }
 function send(){
  const q=input.trim();if(!q||busy||!model||!thread)return;
  const history=messages.filter(m=>!(m.role==="assistant"&&!m.content));
  setInput("");generate(thread.id,[...history,{id:uid(),role:"user",content:q}]);
 }
 function retry(index:number){if(busy||!thread)return;const h=messages.slice(0,index);if(h.at(-1)?.role==="user")generate(thread.id,h)}
 async function copy(value:string){try{await navigator.clipboard.writeText(value);setNotice("已复制");window.setTimeout(()=>setNotice(n=>n==="已复制"?"":n),1800)}catch{setNotice("复制失败，请手动选择文本")}}
 return <div className="app">
  {drawer&&<button className="scrim" aria-label="关闭历史" onClick={()=>setDrawer(false)}/>}
  <aside className={"sidebar "+(drawer?"open":"")}>
   <div className="sidehead"><b>May</b><button className="icon mobile-only" aria-label="关闭" onClick={()=>setDrawer(false)}><X size={21}/></button></div>
   <button className="new" onClick={fresh} disabled={busy}><SquarePen size={19}/>新对话</button>
   <div className="section-label">历史对话</div>
   <div className="history">{[...threads].filter(t=>t.messages.length).sort((a,b)=>b.updated-a.updated).map(t=><div key={t.id} className={"history-row "+(t.id===active?"selected":"")}><button className="history-title" disabled={busy} onClick={()=>{setActive(t.id);setDrawer(false);setInput("")}}><MessageCircle size={16}/><span>{t.title}</span></button><button className="icon delete" title="删除" disabled={busy} onClick={()=>remove(t.id)}><Trash2 size={15}/></button></div>)}</div>
   <button className="side-settings" onClick={()=>{setSettings(true);setDrawer(false)}}><Settings size={19}/>设置</button>
  </aside>
  <main>
   <header><button className="icon mobile-only" aria-label="历史对话" onClick={()=>setDrawer(true)}><Menu size={24}/></button><div className="model-select"><select aria-label="选择模型" value={model} onChange={e=>setModel(e.target.value)} disabled={busy||!config.models.length}>{!config.models.length&&<option value="">May</option>}{config.models.map(m=><option value={m.id} key={m.id}>{m.name}</option>)}</select><ChevronDown size={15}/></div><button className="icon" aria-label="新对话" onClick={fresh} disabled={busy}><SquarePen size={23}/></button></header>
   <div className="conversation" ref={scroll} onScroll={e=>{const n=e.currentTarget;stick.current=n.scrollHeight-n.scrollTop-n.clientHeight<100}}>
    {!messages.length?<div className="welcome"><svg width="54" height="54" viewBox="0 0 64 64" fill="none"><path d="M10 46L22 18l10 23 10-23 12 28" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round"/></svg><h1>今天聊点什么？</h1>{configError?<p role="alert">{configError}</p>:ready&&!model?<p>尚未配置模型，请在服务器配置 API。</p>:<p>一个入口，所有想法。</p>}</div>:<div className="messages">{messages.map((m,i)=><article key={m.id} className={"message "+m.role}>
      {m.role==="user"?<div className="user-bubble">{m.content}</div>:<><div className="assistant-label">May <span>{config.models.find(x=>x.id===m.model)?.name||m.model}</span></div><div className="markdown"><Markdown remarkPlugins={[remarkGfm]} components={{a:({node,...props})=><a {...props} target="_blank" rel="noopener noreferrer"/>}}>{m.content}</Markdown>{busy&&i===messages.length-1&&!m.content&&<span className="thinking">{status||"正在思考"}</span>}</div>
      {!!m.sources?.length&&<details className="sources"><summary>来源 · {m.sources.length}</summary>{m.sources.map(s=><a key={s.id} href={/^https?:\/\//i.test(s.url)?s.url:"#"} target="_blank" rel="noopener noreferrer">[{s.id}] {s.title}<small>{s.provider} {s.date}</small></a>)}</details>}
      {m.error&&<div className="error" role="alert">{m.error}</div>}{m.stopped&&<small className="muted">已停止生成</small>}
      {!(busy&&i===messages.length-1)&&<div className="actions"><button className="icon" aria-label="复制回复" disabled={!m.content} onClick={()=>copy(m.content)}><Copy size={17}/></button>{i===messages.length-1&&<button className="icon" aria-label="重新生成" disabled={busy} onClick={()=>retry(i)}><RotateCcw size={17}/></button>}</div>}</>}
     </article>)}{busy&&status&&messages.at(-1)?.content&&<p className="thinking">{status}</p>}</div>}
   </div>
   <div className="composer-wrap">{notice&&<div role="status" className="notice">{notice}</div>}<form className="composer" onSubmit={e=>{e.preventDefault();send()}}><textarea ref={textarea} rows={1} value={input} onChange={e=>setInput(e.target.value)} placeholder="给 May 发消息" aria-label="消息" onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing&&!window.matchMedia("(max-width: 700px)").matches){e.preventDefault();send()}}}/><div className="composer-tools"><button type="button" className={"tool "+(search?"on":"")} aria-pressed={search} title={config.search?"联网搜索":"服务器未配置搜索"} disabled={!config.search||busy} onClick={()=>setSearch(v=>!v)}><Globe size={19}/>联网</button><div className="spacer"/>{busy?<button className="send" type="button" aria-label="停止生成" onClick={()=>controller.current?.abort()}><Square size={16} fill="currentColor"/></button>:<button className="send" type="submit" aria-label="发送" disabled={!input.trim()||!model}><ArrowUp size={22}/></button>}</div></form><p className="footnote">AI 可能出错，请核实重要信息。</p></div>
  </main>
  {settings&&<div className="modal-backdrop" onClick={()=>setSettings(false)}><section role="dialog" aria-modal="true" aria-label="设置" className="modal" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>设置</h2><button className="icon" onClick={()=>setSettings(false)} aria-label="关闭"><X/></button></div><h3>模型</h3><p>{config.models.length?config.models.map(m=>m.name).join("、"):"未配置模型"}</p><p className="muted">模型与 API 密钥由服务器管理。</p><hr/><h3>数据</h3><p>聊天记录仅保存于当前浏览器，不会跨设备同步。</p><button className="outline" onClick={()=>{const b=new Blob([JSON.stringify(threads,null,2)],{type:"application/json"});const url=URL.createObjectURL(b);const a=document.createElement("a");a.href=url;a.download="may-history.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}}>导出对话</button><hr/><p className="muted">May · 0.1.0</p></section></div>}
 </div>
}
createRoot(document.getElementById("root")!).render(<App/>);
