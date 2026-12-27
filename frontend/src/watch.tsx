import {useEffect,useState} from "react";
import {AgentTasks,type AgentTask} from "./agent-tasks";
import {ArrowLeft,RefreshCw,Pause,Play,Trash2,ArrowUpRight} from "lucide-react";
type Task={id:string;title:string;query:string;interval:string;active:number;next_due:number;last_checked:number;status:string;criterion?:string};
type Entry={id:string;task_id:string;created:number;kind:string;read:boolean;items:{title:string;url:string;snippet:string;date:string;provider:string}[]};
export type WatchData={tasks:Task[];events:Entry[];unread:number;available:boolean;remindersAvailable?:boolean};
const date=(n:number)=>n?new Date(n*1000).toLocaleString():"尚未检查";
export function Watch({api,close,onData,ask,resume,openApprovals}:{api:(p:string,b?:unknown)=>Promise<any>;close:()=>void;onData:(x:WatchData)=>void;ask:()=>void;resume:(task:AgentTask)=>void;openApprovals:(id:string)=>Promise<void>}){
 const [tab,setTab]=useState<"watch"|"tasks">("watch");
 const [data,setData]=useState<WatchData|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 async function load(){try{const x=await api("watch");setData(x);onData(x);setError("")}catch(e){setError(e instanceof Error?e.message:"读取失败")}}
 useEffect(()=>{void load();const t=window.setInterval(()=>void load(),30000);return()=>window.clearInterval(t)},[api]);
 useEffect(()=>{const handler=(e:KeyboardEvent)=>{if(e.key==="Escape")close()};window.addEventListener("keydown",handler);return()=>window.removeEventListener("keydown",handler)},[close]);
 async function change(action:string,id?:string){if(busy)return;setBusy(true);try{const x=await api("watch/change",{action,id});setData(x);onData(x);setError("")}catch(e){setError(e instanceof Error?e.message:"操作失败")}finally{setBusy(false)}}
 const names=Object.fromEntries((data?.tasks||[]).map(t=>[t.id,t.title]));
 const status:Record<string,string>={waiting:"等待首次检查",checking:"检查中",new:"发现新来源",unchanged:"未发现新的检索链接",unavailable:"没有可用搜索结果，将重试",paused:"已暂停",delivered:"已提醒",matched:"发现可能满足条件的来源",no_evidence:"尚无支持条件的证据"};
 return <section className="workspace-screen watch-screen" aria-label="持续关注"><header><button className="icon" aria-label="返回" onClick={close}><ArrowLeft size={23}/></button><b>持续关注</b><button className="icon" aria-label="刷新关注" onClick={()=>void load()}><RefreshCw size={20}/></button></header><div className="watch-content">
 <div className="library-filters" aria-label="任务类型"><button type="button" aria-pressed={tab==="watch"} className={tab==="watch"?"current":""} onClick={()=>setTab("watch")}>提醒与关注</button><button type="button" aria-pressed={tab==="tasks"} className={tab==="tasks"?"current":""} onClick={()=>setTab("tasks")}>执行任务</button></div>
 {tab==="tasks"?<AgentTasks api={api} close={close} resume={resume} openApprovals={openApprovals} embedded/>:<>
 <div className="watch-heading"><div><h2>重要的事</h2><p className="muted">May 帮你记住时间，并定期查找重要信息。</p></div><button className="text-link" onClick={ask}>新建关注</button></div>
 {error&&<p role="alert" className="error">{error}</p>}{data&&!data.available&&<p role="status" className="muted">公开信息监测暂不可用。{data.remindersAvailable?"时间提醒仍可使用。":""}</p>}
 {!data&&!error&&<p role="status">正在读取…</p>}{data?.tasks.length===0&&<p className="muted">还没有关注任务。告诉 May 你想持续关注什么。</p>}
 {data?.tasks.map(t=><article className="watch-task" key={t.id}><div><b>{t.title}</b><p className="muted">{({once:"单次提醒", "6h":"每6小时",daily:"每天",weekly:"每周"} as Record<string,string>)[t.interval]} · {status[t.status]||t.status}</p>{t.criterion&&<p className="muted">条件：{t.criterion}</p>}<small className="muted">{t.interval==="once"?"提醒时间："+date(t.next_due):"最近成功检查："+date(t.last_checked)+(t.active?" · 下次 "+date(t.next_due):"")}</small></div><div className="watch-actions">{!["matched","delivered"].includes(t.status)&&<button className="icon" aria-label={(t.active?"暂停 ":"恢复 ")+t.title} disabled={busy} onClick={()=>void change(t.active?"pause":"resume",t.id)}>{t.active?<Pause size={19}/>:<Play size={19}/>}</button>}<button className="icon" aria-label={"删除 "+t.title} disabled={busy} onClick={()=>{if(confirm("删除关注及其检查记录？"))void change("delete",t.id)}}><Trash2 size={18}/></button></div></article>)}
 <div className="watch-heading watch-updates"><h2>检查记录 {data?.unread? "("+data.unread+")":""}</h2>{!!data?.unread&&<button className="text-link" onClick={()=>void change("read_all")} disabled={busy}>全部已读</button>}</div>
 {data?.events.length===0&&<p className="muted">暂无检查记录。</p>}
 {data?.events.map(e=><article className="watch-event" key={e.id}><div className="watch-heading"><b>{names[e.task_id]||"关注"} · {e.kind==="reminder"?"时间提醒":e.kind==="matched"?"可能满足条件":e.kind==="initial"?"首次检查":"新检索来源"}</b>{!e.read&&<button className="text-link" disabled={busy} onClick={()=>void change("read",e.id)}>标为已读</button>}</div><small className="muted">{date(e.created)}{e.kind==="reminder"?"":" · 不代表事件已独立核实"}</small>{e.items.map((r,i)=><div className="watch-source" key={i}><a href={r.url} target="_blank" rel="noopener noreferrer">{r.title} <ArrowUpRight size={13}/></a><p className="muted">{r.snippet}</p><small className="muted">{[r.provider,r.date].filter(Boolean).join(" · ")}</small></div>)}</article>)}
 </>}</div></section>
}
