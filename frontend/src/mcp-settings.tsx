import {useEffect,useState} from "react";
import {Copy,Trash2,Plus,Check} from "lucide-react";
import {apiUrl} from "./api-url";

type McpToken={id:string;label:string;prefix:string;created:number;lastUsed:number};

export function McpSettings({api}:{api:(path:string,payload?:unknown)=>Promise<any>}){
 const [items,setItems]=useState<McpToken[]>([]);
 const [label,setLabel]=useState("Muse");
 const [created,setCreated]=useState<{label:string;token:string}|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [copied,setCopied]=useState("");

 const endpoint=new URL(apiUrl("mcp"),window.location.href).href;

 async function load(){
  try{
   const res=await api("mcp/tokens");
   if(Array.isArray(res.items))setItems(res.items);
  }catch(e){
   setError(e instanceof Error?e.message:"读取令牌失败");
  }
 }

 useEffect(()=>{void load()},[api]);

 async function create(e:React.FormEvent){
  e.preventDefault();
  if(busy||!label.trim())return;
  setBusy(true);setError("");setCreated(null);
  try{
   const res=await api("mcp/tokens",{action:"create",label:label.trim()});
   setCreated({label:res.label,token:res.token});
   setLabel("");
   await load();
  }catch(err){
   setError(err instanceof Error?err.message:"创建失败");
  }finally{
   setBusy(false);
  }
 }

 async function revoke(item:McpToken){
  if(busy||!confirm(`撤销 ${item.label} 的 MCP 令牌？撤销后该 Agent 将无法继续写入日记。`))return;
  setBusy(true);setError("");
  try{
   await api("mcp/tokens",{action:"revoke",id:item.id});
   if(created&&items.some(x=>x.id===item.id&&x.label===created.label))setCreated(null);
   await load();
  }catch(err){
   setError(err instanceof Error?err.message:"撤销失败");
  }finally{
   setBusy(false);
  }
 }

 async function copyText(tag:string,text:string){
  try{
   await navigator.clipboard.writeText(text);
   setCopied(tag);
   window.setTimeout(()=>setCopied(old=>old===tag?"":old),1800);
  }catch{
   setError("复制失败，请手动选中复制");
  }
 }

 const snippet=created?JSON.stringify({
  mcpServers:{
   "mymoo-memo":{
    url:endpoint,
    headers:{Authorization:`Bearer ${created.token}`}
   }
  }
 },null,2):"";

 return <div className="mcp-settings">
  <h3>外部 Agent（MCP）</h3>
  <p className="muted">给 Muse 等外部 Agent 颁发独立令牌，仅开放 <code>diary.write</code>、<code>diary.read</code> 和 <code>note.capture</code>；无法访问聊天记录或本机加密保险箱。</p>
  <p className="muted">端点：<code>{endpoint}</code></p>
  <form className="mcp-create" onSubmit={create}>
   <input aria-label="Agent 名称" placeholder="例如 Muse" maxLength={32} value={label} disabled={busy} onChange={e=>setLabel(e.target.value)}/>
   <button type="submit" className="auth-submit" disabled={busy||!label.trim()}><Plus size={16}/>创建令牌</button>
  </form>
  {error&&<p role="alert" className="error">{error}</p>}
  {created&&<div className="mcp-secret" role="status">
   <b>{created.label} 的令牌（仅显示一次，请立即保存）</b>
   <code className="mcp-code">{created.token}</code>
   <div className="mcp-actions">
    <button type="button" className="text-link" onClick={()=>void copyText("token",created.token)}>{copied==="token"?<Check size={15}/>:<Copy size={15}/>}{copied==="token"?"已复制":"复制令牌"}</button>
    <button type="button" className="text-link" onClick={()=>void copyText("json",snippet)}>{copied==="json"?<Check size={15}/>:<Copy size={15}/>}{copied==="json"?"已复制配置":"复制 MCP JSON"}</button>
   </div>
   <pre className="mcp-snippet">{snippet}</pre>
  </div>}
  <div className="mcp-list">
   {items.length?items.map(item=><div className="mcp-row" key={item.id}>
    <div>
     <b>{item.label}</b>
     <small className="muted">{item.prefix} · {item.lastUsed?`最近使用 ${new Date(item.lastUsed*1000).toLocaleString("zh-CN")}`:"尚未使用"}</small>
    </div>
    <button type="button" className="icon" aria-label={`撤销 ${item.label}`} disabled={busy} onClick={()=>void revoke(item)}><Trash2 size={18}/></button>
   </div>):<p className="muted">还没有外部 Agent 令牌。</p>}
  </div>
 </div>;
}
