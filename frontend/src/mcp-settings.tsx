import {useEffect,useState} from "react";
import {Copy,Trash2,Plus,Check} from "lucide-react";
import {apiUrl} from "./api-url";

type McpToken={id:string;label:string;prefix:string;created:number;lastUsed:number;diaryRead:boolean};

export function McpSettings({api}:{api:(path:string,payload?:unknown)=>Promise<any>}){
 const [items,setItems]=useState<McpToken[]>([]);
 const [label,setLabel]=useState("Muse");
 const [diaryRead,setDiaryRead]=useState(false);
 const [scoped,setScoped]=useState(false);
 const [created,setCreated]=useState<{id:string;label:string;token:string;diaryRead:boolean}|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [copied,setCopied]=useState("");

 const endpoint=new URL(apiUrl("mcp"),window.location.href).href;

 async function load(){
  try{
   const res=await api("mcp/tokens");
   const supportsScope=res.scopeVersion===1&&Array.isArray(res.items)&&res.items.every((item:any)=>typeof item.diaryRead==="boolean");
   setScoped(supportsScope);
   if(Array.isArray(res.items))setItems(res.items);
  }catch(e){
   setScoped(false);
   setError(e instanceof Error?e.message:"读取令牌失败");
  }
 }

 useEffect(()=>{void load()},[api]);

 async function create(e:React.FormEvent){
  e.preventDefault();
  if(busy||!scoped||!label.trim())return;
  setBusy(true);setError("");setCreated(null);
  try{
   const res=await api("mcp/tokens",{action:"create",label:label.trim(),diaryRead});
   if(typeof res.diaryRead!=="boolean")throw Error("后端未返回明确令牌权限，请同步部署后端并撤销刚创建的令牌");
   setCreated({id:res.id,label:res.label,token:res.token,diaryRead:res.diaryRead});
   setDiaryRead(false);
   setLabel("");
   await load();
  }catch(err){
   setError(err instanceof Error?err.message:"创建失败");
  }finally{
   setBusy(false);
  }
 }

 async function revoke(item:McpToken){
  if(busy||!confirm(`撤销 ${item.label} 的 MCP 令牌？撤销后该 Agent 将不能继续使用此令牌。`))return;
  setBusy(true);setError("");
  try{
   await api("mcp/tokens",{action:"revoke",id:item.id});
   if(created?.id===item.id)setCreated(null);
   await load();
  }catch(err){
   setError(err instanceof Error?err.message:"撤销失败");
  }finally{
   setBusy(false);
  }
 }

 async function restrict(item:McpToken){
  if(busy||!scoped||!confirm(`取消 ${item.label} 的日记读取权限？该令牌仍可写日记和笔记。`))return;
  setBusy(true);setError("");
  try{await api("mcp/tokens",{action:"restrict_diary_read",id:item.id});
   if(created?.id===item.id)setCreated(null);
   await load();
  }catch(err){setError(err instanceof Error?err.message:"修改权限失败")}finally{setBusy(false)}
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
  <p className="muted">给 Muse 等外部 Agent 颁发独立令牌。新令牌默认只能写日记和普通笔记；勾选读取权限后才可读取你的日记正文（包括手写日记）。任何令牌均不能读取聊天记录或本机加密保险箱。</p>
  <p className="muted">端点：<code>{endpoint}</code></p>
  {!scoped&&<p className="muted">正在确认服务端支持权限管理；旧版后端不能安全创建新令牌。</p>}
  <form className="mcp-create" onSubmit={create}>
   <input aria-label="Agent 名称" placeholder="例如 Muse" maxLength={32} value={label} disabled={busy} onChange={e=>setLabel(e.target.value)}/>
   <label className="mcp-scope"><input type="checkbox" checked={diaryRead} disabled={busy||!scoped} onChange={e=>setDiaryRead(e.target.checked)}/>允许读取全部日记正文（可选）</label>
   <button type="submit" className="auth-submit" disabled={busy||!scoped||!label.trim()}><Plus size={16}/>创建令牌</button>
  </form>
  {error&&<p role="alert" className="error">{error}</p>}
  {created&&<div className="mcp-secret" role="status">
   <b>{created.label} 的令牌（仅显示一次，请立即保存）</b>
   <small>{created.diaryRead?"可读全部日记正文及写入":"仅写入"}</small>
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
     <small className="muted">{!scoped?"读取权限未确认":item.diaryRead?"可读全部日记正文及写入":"仅写入"} · {item.prefix} · {item.lastUsed?`最近使用 ${new Date(item.lastUsed*1000).toLocaleString("zh-CN")}`:"尚未使用"}</small>
    </div>
    {scoped&&item.diaryRead&&<button type="button" className="text-link" disabled={busy} onClick={()=>void restrict(item)}>取消读取</button>}
    <button type="button" className="icon" aria-label={`撤销 ${item.label}`} disabled={busy} onClick={()=>void revoke(item)}><Trash2 size={18}/></button>
   </div>):<p className="muted">还没有外部 Agent 令牌。</p>}
  </div>
 </div>;
}
