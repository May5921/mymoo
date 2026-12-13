import {apiUrl} from "./api-url";
import {useEffect,useRef,useState,type ReactNode} from "react";
import {RichText} from "./richtext";
import {HtmlPreview} from "./preview";
import {ArrowLeft,Plus,Save,Download,Trash2,Copy,Send,FileText} from "lucide-react";
type Language="markdown"|"text"|"python"|"javascript"|"typescript"|"html"|"css"|"json"|"sql"|"shell";
export type WorkSeed={title:string;body:string;language:Language};
type Item=WorkSeed&{id?:string;revision?:number;updated?:number};
type Meta=Omit<Item,"body">&{id:string};
type Props={seed?:Item;api:(path:string,payload?:unknown)=>Promise<any>;close:()=>void;useInChat:(body:string)=>void;nav?:ReactNode};
const languages:Language[]=["markdown","text","python","javascript","typescript","html","css","json","sql","shell"];
const ext:Record<Language,string>={markdown:"md",text:"txt",python:"py",javascript:"js",typescript:"ts",html:"html",css:"css",json:"json",sql:"sql",shell:"sh"};
function codeMarkdown(language:Language,body:string){const fence="\x60".repeat(Math.max(3,...Array.from(body.matchAll(/\x60+/g),m=>m[0].length+1)));return fence+language+"\n"+body+"\n"+fence}
const blank=():Item=>({title:"未命名文档",body:"",language:"markdown"});
export function Workspace({seed,api,close,useInChat,nav}:Props){
 const [items,setItems]=useState<Meta[]>([]);
 const [query,setQuery]=useState("");
 const [item,setItem]=useState<Item|null>(seed||null);
 const [saved,setSaved]=useState(seed?.id?JSON.stringify(seed):seed?"":JSON.stringify(null));
 const [mode,setMode]=useState<"edit"|"preview">("edit");
 const [working,setWorking]=useState(false);
 const [error,setError]=useState("");
 const [status,setStatus]=useState("");
 const [exportKind,setExportKind]=useState("docx");
 const [sandboxAvailable,setSandboxAvailable]=useState(false);
 const [execution,setExecution]=useState<{output:string;exitCode:number|null;timedOut:boolean;truncated:boolean}|null>(null);
 const inFlight=useRef(false);
 const dirty=JSON.stringify(item)!==saved;
 async function refresh(){try{setItems((await api("artifacts")).items)}catch(e){setError(e instanceof Error?e.message:"读取工作区失败")}}
 useEffect(()=>{void refresh();api("sandbox").then(r=>setSandboxAvailable(r.available===true)).catch(()=>setSandboxAvailable(false))},[]);
 useEffect(()=>{setExecution(null)},[item?.body,item?.id]);
 useEffect(()=>{
  const unload=(e:BeforeUnloadEvent)=>{if(dirty){e.preventDefault();e.returnValue=""}};
  window.addEventListener("beforeunload",unload);return()=>window.removeEventListener("beforeunload",unload)
 },[dirty]);
 function leave(){if(working)return false;return !dirty||confirm("当前文档尚未保存，确定放弃修改？")}
 function back(){if(!leave())return;if(item){setItem(null);setSaved(JSON.stringify(null));setError("");setStatus("")}else close()}
 useEffect(()=>{const key=(e:KeyboardEvent)=>{if(e.key==="Escape"){e.stopPropagation();back()}};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key)},[dirty,working,item]);
 async function open(id:string){
  if(!leave()||inFlight.current)return;inFlight.current=true;setWorking(true);setError("");
  try{const doc=await api("artifacts/"+id);setItem(doc);setSaved(JSON.stringify(doc));setMode("edit");setStatus("")}
  catch(e){setError(e instanceof Error?e.message:"打开失败")}
  finally{inFlight.current=false;setWorking(false)}
 }
 function create(){if(!leave())return;setItem(blank());setSaved("");setMode("edit");setStatus("");setError("")}
 async function save(){
  if(!item||inFlight.current||!item.title.trim())return;inFlight.current=true;setWorking(true);setError("");
  try{const doc=await api("artifacts/save",item);setItem(doc);setSaved(JSON.stringify(doc));setStatus("已保存");await refresh()}
  catch(e){setError(e instanceof Error?e.message:"保存失败")}
  finally{inFlight.current=false;setWorking(false)}
 }
 async function remove(){
  if(!item?.id||inFlight.current||!confirm("永久删除此文档？"))return;inFlight.current=true;setWorking(true);setError("");
  try{await api("artifacts/delete",{id:item.id,revision:item.revision});setItem(null);setSaved(JSON.stringify(null));setStatus("");await refresh()}
  catch(e){setError(e instanceof Error?e.message:"删除失败")}
  finally{inFlight.current=false;setWorking(false)}
 }
 async function copy(){if(!item)return;try{await navigator.clipboard.writeText(item.body);setStatus("已复制")}catch{setError("复制失败")}}
 function download(){if(!item)return;const url=URL.createObjectURL(new Blob([item.body],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download=(item.title.replace(/[\\/:*?"<>|]/g,"_")||"may")+"."+ext[item.language];a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 async function exportFile(){
  if(!item||working||inFlight.current)return;inFlight.current=true;setWorking(true);setError("");
  try{
   const response=await fetch(apiUrl("export"),{method:"POST",headers:{"Content-Type":"application/json","X-May-Request":"1"},body:JSON.stringify({title:item.title,body:item.body,kind:exportKind})});
   if(!response.ok){const j=await response.json();throw Error(j.error||"导出失败")}
   const url=URL.createObjectURL(await response.blob());const a=document.createElement("a");a.href=url;a.download=(item.title.replace(/[\\/:*?"<>|]/g,"_")||"may")+"."+exportKind;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setStatus("已导出");
  }catch(e){setError(e instanceof Error?e.message:"导出失败")}finally{inFlight.current=false;setWorking(false)}
 }
 async function execute(){
  if(!item||item.language!=="python"||!sandboxAvailable||inFlight.current||!item.body.trim())return;
  inFlight.current=true;setWorking(true);setError("");setExecution(null);
  try{setExecution(await api("execute",{code:item.body}))}catch(e){setError(e instanceof Error?e.message:"执行失败")}
  finally{inFlight.current=false;setWorking(false)}
 }
 return <section className="workspace-screen" aria-label="作品"><header><button className="icon" aria-label="返回" onClick={back} disabled={working}><ArrowLeft size={22}/></button><b>{item?"文档":"作品"}</b>{item?<button className="icon" aria-label="保存文档" disabled={working||!dirty||!item.title.trim()} onClick={()=>void save()}><Save size={20}/></button>:<button className="icon" aria-label="新建文档" onClick={create}><Plus size={23}/></button>}</header>
 <div className="workspace-content">{error&&<p className="error" role="alert">{error}</p>}
 {!item?<><label className="history-search library-search"><input aria-label="搜索作品" placeholder="搜索作品" value={query} onChange={e=>setQuery(e.target.value)}/><button className="text-link" onClick={()=>void refresh()}>刷新</button></label>{!items.length?<p className="muted">将对话中的文档和代码保存到这里，或新建一份文档。</p>:items.filter(x=>(x.title+" "+x.language).toLowerCase().includes(query.trim().toLowerCase())).map(x=><button className="workspace-row" key={x.id} disabled={working} onClick={()=>void open(x.id)}><FileText size={21}/><span><b>{x.title}</b><small>{x.language} · {x.updated?new Date(x.updated).toLocaleDateString():""}</small></span></button>)}</>:<>
 <input className="workspace-title" aria-label="文档标题" value={item.title} maxLength={150} disabled={working} onChange={e=>setItem({...item,title:e.target.value})}/>
 <div className="workspace-toolbar"><select aria-label="文档类型" value={item.language} disabled={working} onChange={e=>setItem({...item,language:e.target.value as Language})}>{languages.map(x=><option key={x}>{x}</option>)}</select><div className="workspace-tabs"><button className={mode==="edit"?"current":""} onClick={()=>setMode("edit")}>编辑</button><button className={mode==="preview"?"current":""} onClick={()=>setMode("preview")}>预览</button></div><span className="muted">{dirty?"未保存":status||"已保存"}</span></div>
 {mode==="edit"?<textarea className="workspace-editor" aria-label="文档内容" value={item.body} maxLength={100000} disabled={working} onChange={e=>setItem({...item,body:e.target.value})} spellCheck={item.language==="markdown"||item.language==="text"}/>:<div className="workspace-preview markdown">{item.language==="markdown"?<RichText text={item.body}/>:item.language==="html"?<HtmlPreview body={item.body}/>:<RichText text={codeMarkdown(item.language,item.body)}/>}</div>}
 {item.language==="python"&&<div className="execution-panel"><div className="workspace-heading"><span>Python 计算</span>{sandboxAvailable?<button className="outline" disabled={working||!item.body.trim()||item.body.length>24000} onClick={()=>void execute()}>{working?"处理中":"运行代码"}</button>:<small className="muted">计算环境未启用</small>}</div>{execution&&<><p className="muted">{execution.timedOut?"超时":execution.truncated?"输出已截断":"退出状态 "+execution.exitCode}</p><pre>{execution.output||"（无输出）"}</pre><button className="text-link" onClick={()=>useInChat("Python 实际运行结果：\n"+execution.output)}>将结果用于对话</button></>}</div>}
 <div className="workspace-footer"><button className="icon" aria-label="复制" onClick={()=>void copy()}><Copy size={19}/></button><button className="icon" aria-label="下载" onClick={download}><Download size={19}/></button><button className="icon" aria-label="删除" disabled={working||!item.id} onClick={()=>void remove()}><Trash2 size={19}/></button><span className="spacer"/><button className="outline" disabled={working||!item.body.trim()} onClick={()=>{if(dirty&&!confirm("文档修改尚未保存，仍要将内容放入聊天？"))return;useInChat("关于文档「"+item.title+"」：\n"+item.body)}}><Send size={15}/>用于对话</button><button className="auth-submit" disabled={working||!dirty||!item.title.trim()} onClick={()=>void save()}>保存</button></div><div className="workspace-export"><select aria-label="导出格式" value={exportKind} onChange={e=>setExportKind(e.target.value)}><option value="docx">Word</option><option value="pdf">PDF</option><option value="xlsx">Excel（CSV 内容）</option></select><button className="outline" disabled={working||!item.body.trim()} onClick={()=>void exportFile()}>导出文件</button></div><p className="muted">HTML 预览仅执行 May 内置交互；Python 仅在独立计算环境启用时手动运行。Excel 将 CSV 文本转换为工作表。</p>
 </>}</div>{!item&&nav}</section>
}
