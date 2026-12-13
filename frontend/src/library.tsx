import {useMemo,useState,type ReactNode} from "react";
import {ArrowLeft,FileText,Image as ImageIcon,Search,ArrowUpRight,Plus} from "lucide-react";
import {apiUrl} from "./api-url";
import type {DocFile} from "./files";
type RecordMessage={files?:DocFile[];images?:string[];generatedImages?:string[]};
type RecordThread={id:string;title:string;updated:number;messages:RecordMessage[]};
type Entry={id:string;name:string;kind:"file"|"image";thread:string;title:string;updated:number;file?:DocFile};
export function Library({threads,close,openThread,openFile,addFile,addImage,vision,disabled,nav}:{threads:RecordThread[];close:()=>void;openThread:(id:string)=>void;openFile:(file:DocFile)=>void;addFile:(file:DocFile)=>void;addImage:(id:string)=>void;vision:boolean;disabled:boolean;nav:ReactNode}){
 const [filter,setFilter]=useState<"all"|"file"|"image">("all"),[query,setQuery]=useState("");
 const entries=useMemo(()=>{
  const map=new Map<string,Entry>();
  for(const t of [...threads].sort((a,b)=>b.updated-a.updated)){
   for(const m of [...t.messages].reverse()){
    for(const f of Array.isArray(m.files)?m.files:[]){if(f&&typeof f.id==="string"&&typeof f.name==="string"&&!map.has("file:"+f.id))map.set("file:"+f.id,{id:f.id,name:f.name,kind:"file",thread:t.id,title:t.title,updated:t.updated,file:f})}
    for(const [ids,name] of [[m.generatedImages,"生成图片"],[m.images,"上传图片"]] as const){
     for(const id of Array.isArray(ids)?ids:[]){if(typeof id==="string"&&!map.has("image:"+id))map.set("image:"+id,{id,name,kind:"image",thread:t.id,title:t.title,updated:t.updated})}
    }
   }
  }
  return [...map.values()];
 },[threads]);
 const visible=entries.filter(e=>(filter==="all"||filter===e.kind)&&(e.name+" "+e.title).toLowerCase().includes(query.trim().toLowerCase()));
 return <section className="workspace-screen library-screen" aria-label="资料库"><header><button className="icon" aria-label="返回对话" onClick={close}><ArrowLeft size={22}/></button><b>资料库</b><span className="settings-header-spacer"/></header>
 <div className="workspace-content"><div className="library-intro"><h2>我的资料</h2><p className="muted">来自对话的附件和生成图片，随时重新使用。</p></div>
 <label className="history-search library-search"><Search size={18}/><input aria-label="搜索资料" placeholder="搜索文件或来源对话" value={query} onChange={e=>setQuery(e.target.value)}/></label>
 <div className="library-filters" aria-label="资料类型">{([["all","全部"],["file","文件"],["image","图片"]] as const).map(([id,label])=><button key={id} type="button" aria-pressed={filter===id} className={filter===id?"current":""} onClick={()=>setFilter(id)}>{label}</button>)}</div>
 {!visible.length?<div className="library-empty"><FileText size={28} strokeWidth={1.5}/><b>{entries.length?"未找到匹配资料":"还没有资料"}</b><p className="muted">{entries.length?"尝试其他关键词或类型。":"在对话中上传文件或图片后，它们会出现在这里。"}</p>{!entries.length&&<button className="text-link" onClick={close}>返回对话</button>}</div>:visible.map(e=><div className="library-row" key={e.kind+":"+e.id}>
 <button className="library-object" onClick={()=>{if(e.file)openFile(e.file);else window.open(apiUrl("images/"+e.id),"_blank","noopener,noreferrer")}}>{e.kind==="image"?<span className="library-thumb"><ImageIcon size={23}/><img src={apiUrl("images/"+e.id)} alt="" loading="lazy" onError={ev=>{ev.currentTarget.style.display="none"}}/></span>:<FileText size={24}/>}<span><b>{e.name}</b><small>{e.title}</small></span></button>
 <button className="icon" title="打开来源对话" aria-label={"打开来源对话 "+e.name} onClick={()=>openThread(e.thread)}><ArrowUpRight size={19}/></button>
 <button className="icon" title="添加到当前对话" aria-label={"添加到当前对话 "+e.name} disabled={disabled||e.kind==="image"&&!vision} onClick={()=>e.file?addFile(e.file):addImage(e.id)}><Plus size={21}/></button></div>)}
 </div>{nav}</section>
}
