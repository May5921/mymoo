import {useState} from "react";
import {Plus,Pencil,Trash2,X} from "lucide-react";
export type CustomModel={id:string;name:string;endpoint:string;model:string;vision:boolean;available:boolean};
type Props={models:CustomModel[];endpoints:string[];builtin:string[];api:(path:string,payload?:unknown)=>Promise<any>;refresh:(preferred?:string)=>Promise<void>;disabled:boolean};
type Draft={id?:string;name:string;endpoint:string;model:string;key:string;vision:boolean};
export function ModelSettings({models,endpoints,builtin,api,refresh,disabled}:Props){
 const [draft,setDraft]=useState<Draft|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function save(){
  if(!draft||busy||disabled)return;
  setBusy(true);setError("");
  try{const r=await api("models/save",draft);setDraft(null);await refresh(r.id)}
  catch(e){setError(e instanceof Error?e.message:"保存失败")}
  finally{setBusy(false)}
 }
 async function remove(id:string){
  if(disabled||busy||!confirm("删除此模型配置？历史对话仍会保留。"))return;
  setBusy(true);setError("");
  try{await api("models/delete",{id});await refresh()}
  catch(e){setError(e instanceof Error?e.message:"删除失败")}
  finally{setBusy(false)}
 }
 return <section className="model-settings"><h3>模型</h3><p className="muted">内置模型：{builtin.join("、")||"暂无"}</p>
 {models.map(m=><div key={m.id} className="model-row"><div><b>{m.name}</b><small>{m.model}{m.vision?" · 图片":""}{!m.available?" · 不可用":""}</small></div><button className="icon" disabled={disabled||busy||!endpoints.length} aria-label={"编辑 "+m.name} onClick={()=>{setError("");setDraft({...m,key:""})}}><Pencil size={17}/></button><button className="icon" disabled={disabled||busy} aria-label={"删除 "+m.name} onClick={()=>void remove(m.id)}><Trash2 size={17}/></button></div>)}
 {!draft&&<button className="outline add-model" disabled={disabled||busy||!endpoints.length} onClick={()=>{setError("");setDraft({name:"",endpoint:endpoints[0],model:"",key:"",vision:false})}}><Plus size={16}/>添加模型</button>}
 {!endpoints.length&&<p className="muted">部署者尚未开放自定义 API 地址。</p>}
 {draft&&<form className="model-form" onSubmit={e=>{e.preventDefault();void save()}}><div className="modal-head"><b>{draft.id?"编辑模型":"添加模型"}</b><button type="button" className="icon" aria-label="取消" onClick={()=>setDraft(null)}><X size={18}/></button></div>
 <label>显示名称<input value={draft.name} maxLength={80} required onChange={e=>setDraft({...draft,name:e.target.value})}/></label>
 <label>API 地址<select value={draft.endpoint} required onChange={e=>setDraft({...draft,endpoint:e.target.value})}>{!endpoints.includes(draft.endpoint)&&<option value={draft.endpoint} disabled>{draft.endpoint}（不可用）</option>}{endpoints.map(x=><option key={x} value={x}>{x}</option>)}</select></label>
 <label>模型 ID<input value={draft.model} required maxLength={180} onChange={e=>setDraft({...draft,model:e.target.value})}/></label>
 <label>API Key<input value={draft.key} type="password" autoComplete="off" required={!draft.id} placeholder={draft.id?"留空保留现有密钥":"输入自己的密钥"} onChange={e=>setDraft({...draft,key:e.target.value})}/></label>
 <label className="model-check"><input type="checkbox" checked={draft.vision} onChange={e=>setDraft({...draft,vision:e.target.checked})}/>此模型支持图片输入</label>
 <p className="muted">请确认模型支持 OpenAI 兼容接口。对话将发送到选定服务商，密钥在服务端加密保存。</p>
 <button className="auth-submit" disabled={disabled||busy||!endpoints.includes(draft.endpoint)}>{busy?"保存中":"保存模型"}</button></form>}
 {error&&<p role="alert" className="error">{error}</p>}</section>
}
