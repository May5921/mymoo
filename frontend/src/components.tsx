import {owns} from "./compat";
import {useEffect,useState} from "react";
import {Copy,Check,BarChart3,FileText,FolderOpen} from "lucide-react";
import type {Kind} from "./records";
type Option={id:string;label:string};
type Field={id:string;label:string;type:"text"|"number"|"select"|"checkbox";required:boolean;options?:string[]};
type Choice={type:"choice";title:string;options:Option[];multiple:boolean;submit:string};
type Checklist={type:"checklist";title:string;items:Option[];submit:string};
type Form={type:"form";title:string;fields:Field[];submit:string};
type Chart={type:"chart";title:string;kind:"bar"|"line";unit:string;data:{label:string;value:number}[]};
type Expr=number|{ref:string}|{op:"add"|"sub"|"mul"|"div"|"pow"|"min"|"max";args:[Expr,Expr]};
type Calculator={type:"calculator";title:string;inputs:{id:string;label:string;min:number;max:number;step:number;value:number}[];expression:Expr;unit:string};
type Memory={type:"memory";title:string;body:string};
type Document={type:"document";title:string;body:string;submit:string};
export type RecordProposal={type:"record";title:string;action:"create"|"update";record:{kind:Kind;id?:string;revision?:number;title?:string;body?:string;date?:string;time?:string;end_time?:string;done?:boolean}};
export type Component=Choice|Checklist|Form|Chart|Document|Calculator|Memory|RecordProposal;
type Props={item:Component;disabled:boolean;onSubmit:(value:string)=>void;onOpenDocument?:(seed:{title:string;body:string;language:"markdown"})=>void;onSaveMemory?:(body:string)=>Promise<void>;onOpenRecord?:(item:RecordProposal)=>Promise<void>;onSaveRecord?:(item:RecordProposal)=>Promise<void>;onRecordReceipt?:()=>Promise<boolean>;recordReceiptVersion?:number};
const formatChoice=(item:Choice|Checklist,selected:string[])=>{
 const list=item.type==="choice"?item.options:item.items;
 if(item.type==="checklist"){
  const done=list.filter(x=>selected.includes(x.id)).map(x=>x.label);
  const todo=list.filter(x=>!selected.includes(x.id)).map(x=>x.label);
  const parts=[done.length?"已完成："+done.join("、"):"",todo.length?"未完成："+todo.join("、"):""].filter(Boolean);
  return `关于「${item.title}」：${parts.join("；")||"无变更"}`;
 }
 const picked=list.filter(x=>selected.includes(x.id)).map(x=>x.label);
 return `关于「${item.title}」：我选择 ${picked.join("、")||"暂无"}`;
};
const formatFields=(item:Form,values:Record<string,string|boolean>)=>{
 const parts=item.fields.map(f=>{
  if(f.type==="checkbox")return `${f.label}：${values[f.id]===true?"是":"否"}`;
  const raw=String(values[f.id]??"").trim();
  return raw?`${f.label}：${raw}`:"";
 }).filter(Boolean);
 return `关于「${item.title}」：${parts.join(" · ")||"未填写"}`;
};
export function ComponentView({item,disabled,onSubmit,onOpenDocument,onSaveMemory,onOpenRecord,onSaveRecord,onRecordReceipt,recordReceiptVersion}:Props){
 switch(item.type){
  case "choice":return <Choices item={item} disabled={disabled} onSubmit={onSubmit}/>;
  case "checklist":return <Choices item={item} disabled={disabled} onSubmit={onSubmit}/>;
  case "form":return <Fields item={item} disabled={disabled} onSubmit={onSubmit}/>;
  case "chart":return <ChartView item={item}/>;
  case "calculator":return <CalculatorView item={item}/>;
  case "record":return <RecordProposalView item={item} disabled={disabled} open={onOpenRecord} save={onSaveRecord} receipt={onRecordReceipt} receiptVersion={recordReceiptVersion}/>;
  case "memory":return <MemoryView item={item} disabled={disabled} save={onSaveMemory}/>;
  case "document":return <DocumentView item={item} disabled={disabled} onSubmit={onSubmit} onOpenDocument={onOpenDocument}/>;
  default:return null;
 }
}
function Choices({item,disabled,onSubmit}:{item:Choice|Checklist;disabled:boolean;onSubmit:Props["onSubmit"]}){
 const [selected,setSelected]=useState<string[]>([]);
 const list=item.type==="choice"?item.options:item.items;
 const multi=item.type==="checklist"||item.multiple;
 const change=(id:string)=>setSelected(prev=>multi?(prev.includes(id)?prev.filter(x=>x!==id):[...prev,id]):[id]);
 return <section className="gen-component"><h4>{item.title}</h4><form onSubmit={e=>{e.preventDefault();if(disabled)return;onSubmit(formatChoice(item,selected))}}>
 <div className="gen-options">{list.map(x=><label className={"gen-option "+(selected.includes(x.id)?"chosen":"")} key={x.id}><input type={multi?"checkbox":"radio"} name={multi?undefined:item.title} checked={selected.includes(x.id)} disabled={disabled} onChange={()=>change(x.id)}/><span>{x.label}</span></label>)}</div>
 <button className="gen-submit" disabled={disabled||(item.type==="choice"&&!selected.length)}>{item.submit}</button>
 </form></section>
}
function Fields({item,disabled,onSubmit}:{item:Form;disabled:boolean;onSubmit:Props["onSubmit"]}){
 const [values,setValues]=useState<Record<string,string|boolean>>({});
 const invalid=item.fields.some(f=>f.required&&(f.type==="checkbox"?values[f.id]!==true:!String(values[f.id]??"").trim()));
 return <section className="gen-component"><h4>{item.title}</h4><form className="gen-fields" onSubmit={e=>{e.preventDefault();if(disabled||invalid)return;onSubmit(formatFields(item,values))}}>
 {item.fields.map(f=>f.type==="checkbox"?<label key={f.id} className="gen-check"><input type="checkbox" checked={values[f.id]===true} required={f.required} disabled={disabled} onChange={e=>setValues(p=>({...p,[f.id]:e.target.checked}))}/><span>{f.label}{f.required?" *":""}</span></label>:<label key={f.id}>{f.label}{f.required?" *":""}{f.type==="select"?<select value={String(values[f.id]??"")} required={f.required} disabled={disabled} onChange={e=>setValues(p=>({...p,[f.id]:e.target.value}))}><option value="">请选择</option>{f.options?.map(x=><option key={x} value={x}>{x}</option>)}</select>:<input type={f.type} step={f.type==="number"?"any":undefined} maxLength={f.type==="text"?1000:undefined} required={f.required} disabled={disabled} value={String(values[f.id]??"")} onChange={e=>setValues(p=>({...p,[f.id]:e.target.value}))}/>}</label>)}
 <button className="gen-submit" disabled={disabled||invalid}>{item.submit}</button></form></section>
}
function DocumentView({item,disabled,onSubmit,onOpenDocument}:{item:Document;disabled:boolean;onSubmit:Props["onSubmit"];onOpenDocument:Props["onOpenDocument"]}){
 const [body,setBody]=useState(item.body);const [copied,setCopied]=useState(false);const [error,setError]=useState("");
 async function copy(){try{await navigator.clipboard.writeText(body);setCopied(true);setError("");window.setTimeout(()=>setCopied(false),1500)}catch{setError("复制失败，请手动选择文字")}}
 function download(){const url=URL.createObjectURL(new Blob([body],{type:"text/markdown;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="may-document.md";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 return <section className="gen-component"><div className="gen-heading"><FileText size={17}/><h4>{item.title}</h4><button className="icon" type="button" aria-label="复制文档" onClick={()=>void copy()}>{copied?<Check size={17}/>:<Copy size={17}/>}</button></div><textarea className="gen-document" aria-label={item.title} rows={Math.min(12,Math.max(5,body.split("\n").length+1))} maxLength={12000} value={body} onChange={e=>setBody(e.target.value)}/>{error&&<p className="error">{error}</p>}<div className="gen-footer">{onOpenDocument&&<button className="outline" onClick={()=>onOpenDocument({title:item.title,body,language:"markdown"})}><FolderOpen size={15}/>工作区</button>}<button className="outline" onClick={download}>下载 Markdown</button><button className="gen-submit" disabled={disabled||!body.trim()} onClick={()=>onSubmit("关于「"+item.title+"」，以下是我修改后的文档：\n"+body)}>{item.submit}</button></div><p className="muted gen-note">修改仅在当前页面保留，提交后作为下一条消息保存。</p></section>
}
function ChartView({item}:{item:Chart}){
 const vals=item.data.map(d=>d.value);
 const lo=Math.min(0,...vals),hi=Math.max(0,...vals),range=hi-lo||1;
 const zero=100*(0-lo)/range;
 const fmt=(v:number)=>new Intl.NumberFormat("zh-CN",{maximumFractionDigits:4}).format(v)+(item.unit?" "+item.unit:"");
 const coords=item.data.map((d,i)=>({x:24+(item.data.length===1?132:i*264/(item.data.length-1)),y:12+(hi-d.value)*116/range}));
 return <section className="gen-component"><div className="gen-heading"><BarChart3 size={17}/><h4>{item.title}</h4></div>
 {item.kind==="line"?<svg className="gen-chart" viewBox="0 0 312 148" role="img" aria-label={item.title}><line x1="24" x2="288" y1={12+hi*116/range} y2={12+hi*116/range} stroke="#d9dce1" strokeDasharray="4 3"/><polyline points={coords.map(p=>p.x+","+p.y).join(" ")} stroke="var(--accent)" strokeWidth="2" fill="none"/>{coords.map((p,i)=><circle key={i} cx={p.x} cy={p.y} r="3" fill="var(--accent)"><title>{item.data[i].label}: {fmt(item.data[i].value)}</title></circle>)}</svg>:<div className="gen-bars">{item.data.map((d,i)=><div className="gen-bar-row" key={i}><span>{d.label}</span><div className="gen-bar-track"><i style={{left:Math.min(zero,100*(d.value-lo)/range)+"%",width:Math.abs(d.value)*100/range+"%"}}/><b style={{left:zero+"%"}}/></div><strong>{fmt(d.value)}</strong></div>)}</div>}
 <details className="gen-data"><summary>查看数据</summary><table><thead><tr><th>项目</th><th>数值{item.unit?" ("+item.unit+")":""}</th></tr></thead><tbody>{item.data.map((d,i)=><tr key={i}><td>{d.label}</td><td>{fmt(d.value)}</td></tr>)}</tbody></table></details></section>
}

function evaluate(expr:Expr,values:Record<string,number>,depth=0):number{
 if(depth>8)return NaN;
 if(typeof expr==="number")return expr;
 if("ref" in expr)return owns(values,expr.ref)?values[expr.ref]:NaN;
 const a=evaluate(expr.args[0],values,depth+1),b=evaluate(expr.args[1],values,depth+1);
 let n:number;
 switch(expr.op){case "add":n=a+b;break;case "sub":n=a-b;break;case "mul":n=a*b;break;case "div":n=b===0?NaN:a/b;break;case "pow":n=Math.pow(a,b);break;case "min":n=Math.min(a,b);break;case "max":n=Math.max(a,b);break;default:n=NaN}
 return Number.isFinite(n)?n:NaN;
}
function CalculatorView({item}:{item:Calculator}){
 const [values,setValues]=useState<Record<string,number>>(()=>Object.fromEntries(item.inputs.map(x=>[x.id,x.value])));
 const n=evaluate(item.expression,values);
 return <section className="gen-component calculator"><h4>{item.title}</h4><div className="calc-result">{Number.isFinite(n)?new Intl.NumberFormat("zh-CN",{maximumFractionDigits:4}).format(n):"无法计算"}<small>{Number.isFinite(n)?item.unit:""}</small></div>{item.inputs.map(x=><label key={x.id} className="calc-input"><span>{x.label}<strong>{values[x.id]}</strong></span><input type="range" min={x.min} max={x.max} step={x.step} value={values[x.id]} onChange={e=>setValues(p=>({...p,[x.id]:Number(e.target.value)}))}/></label>)}<p className="muted">本地计算，调整滑块立即更新。</p></section>
}
function MemoryView({item,disabled,save}:{item:Memory;disabled:boolean;save?:Props["onSaveMemory"]}){
 const [body,setBody]=useState(item.body),[editing,setEditing]=useState(false),[state,setState]=useState<"idle"|"saving"|"saved"|"dismissed">("idle"),[error,setError]=useState("");
 async function submit(){if(!save||state!=="idle"||!body.trim())return;setState("saving");setError("");try{await save(body);setState("saved")}catch(e){setError(e instanceof Error?e.message:"保存失败");setState("idle")}}
 if(state==="dismissed")return null;
 if(state==="saved")return <div className="memo-saved-inline"><Check size={15}/><span>已记住 · {body}</span></div>;
 return <section className="memory-inline-card" aria-label={item.title}>{editing?<textarea className="gen-document" aria-label="待保存记忆" rows={2} maxLength={500} value={body} onChange={e=>setBody(e.target.value)} disabled={state==="saving"} autoFocus/>:<div className="memory-inline-text" onClick={()=>setEditing(true)} title="点击编辑"><small>要记住</small><span>{body}</span></div>}<div className="memory-inline-actions"><button type="button" className="text-link" disabled={state==="saving"} onClick={()=>setState("dismissed")}>忽略</button><button type="button" className="gen-submit" disabled={disabled||!save||state==="saving"||!body.trim()} onClick={()=>void submit()}>{state==="saving"?"保存中…":"记住"}</button></div>{error&&<p className="error" role="alert">{error}</p>}</section>
}

function RecordProposalView({item,disabled,open,save,receipt,receiptVersion}:{item:RecordProposal;disabled:boolean;open?:Props["onOpenRecord"];save?:Props["onSaveRecord"];receipt?:Props["onRecordReceipt"];receiptVersion?:number}){
 const [working,setWorking]=useState(false),[error,setError]=useState("");
 const [saved,setSaved]=useState(false);
 useEffect(()=>{let live=true;receipt?.().then(v=>{if(live&&v)setSaved(true)}).catch(()=>{});return()=>{live=false}},[receiptVersion]);
 async function commit(){if(!save||working||saved)return;setWorking(true);setError("");try{await save(item);setSaved(true)}catch(e){setError(e instanceof Error?e.message:"保存失败")}finally{setWorking(false)}}
 const x=item.record,kind={note:"笔记",task:"待办",event:"日程",diary:"日记"}[x.kind];
 async function review(){if(!open||working)return;setWorking(true);setError("");try{await open(item)}catch(e){setError(e instanceof Error?e.message:"无法打开记录")}finally{setWorking(false)}}
 return <section className="memo-proposal" aria-label="Memo 待确认草稿"><div className="memo-proposal-label"><FileText size={16}/>{item.action==="create"?"新建":"修改"}{kind} · {saved?"已保存":"待确认"}</div>{x.title!==undefined&&<b>{x.title||"未命名笔记"}</b>}{x.kind!=="note"&&x.date!==undefined&&<p>{x.date||"未定日期"} {x.time||""}{x.end_time?" – "+x.end_time:""}</p>}{x.done!==undefined&&x.kind==="task"&&<p>{x.done?"已完成":"未完成"}</p>}{x.body!==undefined&&x.body&&<p className="memo-proposal-body">{x.body}</p>}{error&&<p role="alert">{error}</p>}{saved?<p className="muted"><Check size={15}/> 已保存到 Memo</p>:<div className="memo-proposal-actions"><button type="button" className="gen-submit" disabled={disabled||working||!save} onClick={()=>void commit()}>{working?"处理中…":"确认保存"}</button><button type="button" className="text-link" disabled={disabled||working||!open} onClick={()=>void review()}>查看并保存</button></div>}</section>
}
