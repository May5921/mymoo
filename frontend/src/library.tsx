import {useEffect,useMemo,useState} from "react";
import {ArrowLeft,FileText,Image as ImageIcon,Search,ArrowUpRight,Plus,Download,RefreshCw,Trash2} from "lucide-react";
import {apiUrl} from "./api-url";
import type {DocFile} from "./files";
export type AssetKind="file"|"image";
type RecordMessage={files?:DocFile[];images?:string[];generatedImages?:string[]};
type RecordThread={id:string;title:string;updated:number;messages:RecordMessage[]};
type ExportFile={id:string;name:string;size:number;updated:number};
type Inventory={files:DocFile[];images:{id:string}[];exports:ExportFile[]};
type Entry={id:string;name:string;kind:AssetKind|"export";thread?:string;title:string;file?:DocFile;updated?:number;size?:number};
export function Library({kind,api,threads,close,openThread,addFile,addImage,vision,disabled,initialId}:{kind:AssetKind;initialId?:string;api:(path:string,payload?:unknown)=>Promise<any>;threads:RecordThread[];close:()=>void;openThread:(id:string)=>void;addFile:(file:DocFile)=>void;addImage:(id:string)=>void;vision:boolean;disabled:boolean}){
 const [query,setQuery]=useState(""),[inventory,setInventory]=useState<Inventory|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(true),[selected,setSelected]=useState<Entry|null>(null),[preview,setPreview]=useState<{text:string;truncated:boolean}|null>(null),[previewError,setPreviewError]=useState(""),[deleting,setDeleting]=useState(false);
 async function refresh(){setLoading(true);setError("");try{const x=await api("assets");if(!Array.isArray(x.files)||!Array.isArray(x.images)||!Array.isArray(x.exports))throw Error("资料接口格式异常");setInventory(x)}catch(e){setError(e instanceof Error?e.message:"读取个人资产失败")}finally{setLoading(false)}}
 useEffect(()=>{void refresh()},[]);
 function back(){if(deleting)return;if(selected){setSelected(null);setPreview(null);setPreviewError("")}else close()}
 useEffect(()=>{const handler=(e:KeyboardEvent)=>{if(e.key==="Escape")back()};window.addEventListener("keydown",handler);return()=>window.removeEventListener("keydown",handler)},[selected,deleting]);
 const entries=useMemo(()=>{
  const map=new Map<string,Entry>();
  for(const t of [...threads].sort((a,b)=>b.updated-a.updated)){
   for(const m of [...t.messages].reverse()){
    for(const f of Array.isArray(m.files)?m.files:[]){if(f&&typeof f.id==="string"&&typeof f.name==="string"&&!map.has("file:"+f.id))map.set("file:"+f.id,{id:f.id,name:f.name,kind:"file",thread:t.id,title:t.title,updated:t.updated,file:f})}
    for(const [ids,name] of [[m.generatedImages,"生成图片"],[m.images,"上传图片"]] as const){for(const id of Array.isArray(ids)?ids:[]){if(typeof id==="string"&&!map.has("image:"+id))map.set("image:"+id,{id,name,kind:"image",thread:t.id,title:t.title,updated:t.updated})}}
   }
  }
  if(inventory){
   const known=new Map<string,Entry>();
   for(const f of inventory.files){const key="file:"+f.id;known.set(key,{...map.get(key),id:f.id,name:f.name,kind:"file",title:map.get(key)?.title||"已保存附件",file:f})}
   for(const im of inventory.images){const key="image:"+im.id;known.set(key,{...map.get(key),id:im.id,name:map.get(key)?.name||"已保存图片",kind:"image",title:map.get(key)?.title||"个人图片"})}
   for(const f of inventory.exports)known.set("export:"+f.id,{id:f.id,name:f.name,kind:"export",title:"生成文件 · 可下载",updated:f.updated,size:f.size});
   return [...known.values()].sort((a,b)=>(b.updated||0)-(a.updated||0));
  }
  return [...map.values()];
 },[threads,inventory]);
 const scoped=entries.filter(e=>kind==="file"?e.kind!=="image":e.kind==="image");
 const visible=scoped.filter(e=>(e.name+" "+e.title).toLowerCase().includes(query.trim().toLowerCase()));
 async function open(e:Entry){setSelected(e);setPreview(null);setPreviewError("");if(e.kind==="file"){try{const x=await api("files/"+e.id);setPreview(x)}catch(err){setPreviewError(err instanceof Error?err.message:"无法读取文本")}}}
 async function removeExport(){if(!selected||selected.kind!=="export"||deleting||!confirm("删除已保存的生成文件？此操作不会删除已下载的副本。"))return;setDeleting(true);setPreviewError("");try{await api("assets/export/delete",{id:selected.id});setInventory(old=>old?{...old,exports:old.exports.filter(x=>x.id!==selected.id)}:old);setSelected(null)}catch(e){setPreviewError(e instanceof Error?e.message:"删除失败")}finally{setDeleting(false)}}
 useEffect(()=>{if(initialId&&inventory&&!selected){const match=entries.find(x=>x.id===initialId);if(match)void open(match)}},[inventory,initialId]);
 const label=kind==="file"?"文件":"图片";
 return <section className="workspace-screen library-screen" aria-label={label}><header><button className="icon" aria-label={selected?"返回列表":"返回对话"} onClick={back}><ArrowLeft size={22}/></button><b>{selected?"详情":label}</b><button className="icon" aria-label="刷新" disabled={loading||!!selected} onClick={()=>void refresh()}><RefreshCw size={20}/></button></header>
 <div className="workspace-content">{selected?<article className="asset-detail"><h2>{selected.name}</h2><p className="muted">{selected.title}</p>{selected.kind==="image"?<img src={apiUrl("images/"+selected.id)} alt={selected.name}/>:selected.kind==="export"?<a className="outline" href={apiUrl("assets/export/"+selected.id)} download={selected.name}><Download size={18}/>下载文件</a>:<>{previewError?<p role="alert">{previewError}</p>:preview?<><p className="muted">提取文本{preview.truncated?"（已截断）":""} · 未保存原始文件</p><pre>{preview.text}</pre></>:<p role="status">正在读取文本…</p>}</>}
 <div className="asset-detail-actions">{selected.kind==="export"&&<><button className="outline" disabled={deleting} onClick={()=>void removeExport()}><Trash2 size={16}/>删除文件</button>{previewError&&<p role="alert">{previewError}</p>}</>}{selected.thread&&<button className="outline" onClick={()=>openThread(selected.thread!)}><ArrowUpRight size={16}/>来源对话</button>}{selected.kind==="image"&&<a className="outline" href={apiUrl("images/"+selected.id)} download="may-image.jpg"><Download size={16}/>下载</a>}{selected.kind!=="export"&&<button className="outline" disabled={disabled||selected.kind==="image"&&!vision} onClick={()=>selected.file?addFile(selected.file):addImage(selected.id)}><Plus size={16}/>用于对话</button>}</div></article>:<>
 <label className="history-search library-search"><Search size={18}/><input aria-label="搜索资料" placeholder={"搜索"+label+"或来源对话"} value={query} onChange={e=>setQuery(e.target.value)}/></label>
 {error&&<p className="muted" role="status">{error} · 当前仅显示可从对话恢复的资料 <button className="text-link" onClick={()=>void refresh()}>重试</button></p>}
 {loading&&!inventory&&<p className="muted" role="status">正在读取个人资产…</p>}
 {!loading&&!visible.length?<div className="library-empty">{kind==="image"?<ImageIcon size={28} strokeWidth={1.5}/>:<FileText size={28} strokeWidth={1.5}/>}<b>{scoped.length?"未找到匹配资料":"还没有"+label}</b><p className="muted">{scoped.length?"尝试其他关键词。":"上传或生成的"+label+"会保存在这里。"}</p></div>:visible.map(e=><div className="library-row" key={e.kind+":"+e.id}>
 <button className="library-object" onClick={()=>void open(e)}>{e.kind==="image"?<span className="library-thumb"><ImageIcon size={23}/><img src={apiUrl("images/"+e.id)} alt="" loading="lazy" onError={ev=>{ev.currentTarget.style.display="none"}}/></span>:<FileText size={24}/>}<span><b>{e.name}</b><small>{e.title}</small></span></button>
 {e.thread&&<button className="icon" title="打开来源对话" aria-label={"打开来源对话 "+e.name} onClick={()=>openThread(e.thread!)}><ArrowUpRight size={19}/></button>}
 {e.kind==="export"?<a className="icon" aria-label={"下载 "+e.name} href={apiUrl("assets/export/"+e.id)} download={e.name}><Download size={20}/></a>:<button className="icon" title="添加到当前对话" aria-label={"添加到当前对话 "+e.name} disabled={disabled||e.kind==="image"&&!vision} onClick={()=>e.file?addFile(e.file):addImage(e.id)}><Plus size={21}/></button>}</div>)}
 </>}</div></section>
}
