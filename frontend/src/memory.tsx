import {useEffect,useState} from "react";
import {Pencil,Trash2,Plus} from "lucide-react";
type Item={id:string;body:string;created:number};
type State={enabled:boolean;items:Item[]};
type Props={api:(path:string,payload?:unknown)=>Promise<any>;disabled:boolean;useMemory:boolean;setUseMemory:(v:boolean)=>void};
export function MemorySettings({api,disabled,useMemory,setUseMemory}:Props){
 const [state,setState]=useState<State|null>(null);
 const [draft,setDraft]=useState<{id?:string;body:string}|null>(null);
 const [working,setWorking]=useState(false);
 const [compact,setCompact]=useState<{revision:string;items:string[]}|null>(null);
 const [error,setError]=useState("");
 async function load(){
  setError("");try{setState(await api("memory"))}catch(e){setError(e instanceof Error?e.message:"读取失败")}
 }
 useEffect(()=>{void load()},[]);
 async function change(payload:unknown){
  if(working||disabled)return;
  setWorking(true);setError("");
  try{setState(await api("memory",payload));setDraft(null);setCompact(null)}
  catch(e){setError(e instanceof Error?e.message:"保存失败")}
  finally{setWorking(false)}
 }
 async function suggest(){if(working||disabled)return;setWorking(true);setError("");try{setCompact(await api("memory/compact",{}))}catch(e){setError(e instanceof Error?e.message:"整理失败")}finally{setWorking(false)}}
 return <section className="memory-settings"><h3>记忆</h3>
 <p className="muted">只保存你主动填写的内容。开启后，全部已保存记忆会随对话发送给内置模型服务商；不会作为搜索词。</p>
 {!state?<><p className="muted">{error||"正在加载…"}</p>{error&&<button className="outline" onClick={()=>void load()}>重试</button>}</>:<>
 <label className="memory-toggle"><span>跨对话记忆</span><input type="checkbox" checked={state.enabled} disabled={working||disabled} onChange={e=>void change({action:"toggle",enabled:e.target.checked})}/></label>
 <label className="memory-toggle"><span>当前页面允许使用记忆</span><input type="checkbox" checked={useMemory} disabled={disabled||!state.enabled} onChange={e=>setUseMemory(e.target.checked)}/></label>
 <p className="muted">{state.items.length} / 50 条，关闭记忆不会删除已保存内容。</p>
 {state.items.map(m=><div className="memory-row" key={m.id}><p>{m.body}</p><button className="icon" aria-label="编辑记忆" disabled={working||disabled} onClick={()=>setDraft({id:m.id,body:m.body})}><Pencil size={16}/></button><button className="icon" aria-label="删除记忆" disabled={working||disabled} onClick={()=>{if(confirm("删除这条记忆？"))void change({action:"delete",id:m.id})}}><Trash2 size={16}/></button></div>)}
 {draft?<form className="memory-editor" onSubmit={e=>{e.preventDefault();void change({action:"save",...draft})}}><textarea aria-label="记忆内容" value={draft.body} onChange={e=>setDraft({...draft,body:e.target.value})} maxLength={500} rows={3} placeholder="例如：我喜欢简洁直接的回答" required/><div><button type="button" className="outline" onClick={()=>setDraft(null)}>取消</button><button className="auth-submit" disabled={working||disabled||!draft.body.trim()}>保存记忆</button></div></form>:<button className="outline add-model" disabled={working||disabled||state.items.length>=50} onClick={()=>setDraft({body:""})}><Plus size={16}/>添加记忆</button>}
 {state.enabled&&state.items.length>=2&&<button className="outline" disabled={working||disabled||!!compact} onClick={()=>void suggest()}>{working?"处理中…":"整理记忆"}</button>}
 {compact&&<section aria-label="记忆整理预览"><p>整理后 {compact.items.length} 条，核对是否保留重要事实。确认后替换原记忆。</p>{compact.items.map((body,i)=><textarea key={i} aria-label={"整理记忆 "+(i+1)} rows={3} maxLength={500} value={body} onChange={e=>setCompact({...compact,items:compact.items.map((v,j)=>j===i?e.target.value:v)})}/>)}<button className="outline" onClick={()=>setCompact(null)} disabled={working}>取消</button><button className="auth-submit" disabled={working||disabled||compact.items.some(x=>!x.trim())} onClick={()=>{if(confirm("确认用整理后的内容替换原记忆？"))void change({action:"compact",...compact})}}>确认整理</button></section>}
 {!!state.items.length&&<button className="text-link" disabled={working||disabled} onClick={()=>{if(confirm("永久删除全部已保存记忆？"))void change({action:"clear"})}}>清空记忆</button>}
 {error&&<p className="error" role="alert">{error}</p>}</>}
 </section>
}
