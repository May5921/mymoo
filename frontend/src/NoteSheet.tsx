import {useEffect,useRef,useState} from "react";
import {getCachedVault,lockVault,persist,service,setCachedVault,unlock,sensitive,type RequestNote,type Vault} from "./private-notes";
import "./note-sheet.css";

type Props={owner:string;request:RequestNote;close:(message?:string)=>void;
 api:(path:string,payload?:unknown)=>Promise<any>;openNote:(id:string,title:string)=>void};
type PublicNote={id:string;kind:string;title:string;body:string};
export function NoteSheet({owner,request,close,api,openNote}:Props){
 const dialog=useRef<HTMLDialogElement>(null);
 const key="may:private-notes:v1:"+owner;
 const privateMode=request.mode==="private";
 const [initial]=useState(()=>{try{return privateMode?localStorage.getItem(key):null}catch{return undefined}});
 const [vault,setVault]=useState<Vault|null>(()=>privateMode?getCachedVault(key,initial??null):null);
 const [value,setValue]=useState(request.text);
 const [title,setTitle]=useState(privateMode?(request.query||service(request.text)):"");
 const [query,setQuery]=useState(request.query);
 const [pass,setPass]=useState(""),[again,setAgain]=useState("");
 const [show,setShow]=useState(false),[busy,setBusy]=useState(false);
 const [index,setIndex]=useState<number|null>(request.text?-1:null);
 const [error,setError]=useState(""),[info,setInfo]=useState("");
 const [ordinary,setOrdinary]=useState<PublicNote[]>([]);
 const exit=useRef(close);exit.current=close;
 useEffect(()=>{
  const el=dialog.current!;el.showModal();
  let live=true;
  if(request.mode==="find")api("records").then(r=>{if(live)setOrdinary(r.items.filter((x:PublicNote)=>x.kind==="note"))}).catch(()=>{if(live)setError("读取便签失败")});
  const lock=()=>{if(privateMode&&document.hidden){lockVault(key);exit.current()}};
  document.addEventListener("visibilitychange",lock);
  const timer=privateMode?window.setTimeout(()=>{lockVault(key);exit.current("私密便签已自动关闭")},300000):undefined;
  return ()=>{live=false;clearTimeout(timer);document.removeEventListener("visibilitychange",lock);el.close()};
 },[]);
 async function run(fn:()=>Promise<void>){
  if(busy)return;setBusy(true);setError("");setInfo("");
  try{await fn()}catch(e){setError(e instanceof Error&&e.message==="conflict"?"便签已在其他窗口更新，请关闭后重试":privateMode?"无法完成，请检查口令、浏览器存储和安全连接":"保存失败，请稍后重试")}
  finally{setBusy(false)}
 }
 async function enter(){
  if(initial===undefined||!window.isSecureContext||!crypto.subtle){setError("请使用 HTTPS 并允许浏览器存储");return}
  if(initial===null&&(pass.length<12||again!==pass)){setError("请两次输入相同的口令，至少 12 个字符");return}
  const v=await unlock(key,pass,initial);
  setCachedVault(key,v);
  setPass("");setAgain("");setVault(v);
  if(request.text&&v.items.some(x=>x.title.toLowerCase()===title.toLowerCase()))setInfo("已有同名便签。可选择替换，或更改名称另存。");
  if(!request.text&&initial===null){setIndex(-1);setShow(true);setInfo("此浏览器还没有私密便签。首次保存后口令生效。")}
 }
 async function save(){
  if(!value.trim()){setError("请输入内容");return}
  if(!privateMode){
   if(sensitive(value)||sensitive(title)||/(密钥|密码|账号|口令|私钥|令牌|api[ _-]?key|access[ _-]?token)/i.test(title+" "+value)){setError("检测到敏感信息，请关闭后使用私密便签");return}
   await api("records/save",{kind:"note",title:title.trim()||value.slice(0,35),body:value,origin:"对话"});
   close("已保存到 Memo 笔记");return
  }
  if(sensitive(title)){setError("名称只填服务名或用途，密钥请放在内容里");return}
  if(!vault||!title.trim()){setError("请输入便签名称");return}
  const target=title.trim(),items=[...vault.items];
  const same=items.findIndex(x=>x.title.toLowerCase()===target.toLowerCase());
  if(index!==null&&index>=0&&same>=0&&same!==index){setError("名称已存在，请换一个名称");return}
  const at=index!==null&&index>=0?index:same;
  if(at>=0&&!confirm("确认替换这条私密便签？原内容将被覆盖。"))return;
  const entry={title:target,value};
  if(at<0)items.push(entry);else items[at]=entry;
  const updated=await persist(key,vault,items);
  setCachedVault(key,updated);
  close(at<0?"私密便签已加密保存到本机":"已更新本机私密便签")
 }
 function select(i:number|null){
  const x=i===null?undefined:vault?.items[i];setIndex(i);setTitle(x?.title||"");setValue(x?.value||"");
  setShow(i===-1);setInfo("");setError("")
 }
 async function quickCopy(secretValue:string,label?:string){
  try{
   await navigator.clipboard.writeText(secretValue);
   setInfo(label?`已复制 ${label} 到剪贴板`:"已复制到系统剪贴板");
  }catch{
   setError("复制失败，请展开内容后手动复制");
  }
 }
 const matches=(s:string)=>!query.trim()||s.toLowerCase().includes(query.trim().toLowerCase());
 const hits=vault?.items.map((x,i)=>({...x,i})).filter(x=>matches(x.title+" "+x.value)||(/搜索/.test(query)&&/tavily|serper|serpapi|bing/i.test(x.title)))||[];
 const publicHits=ordinary.filter(x=>matches(x.title+" "+x.body));
 return <dialog ref={dialog} className="may-notes" aria-label={privateMode?"私密便签":"Memo 便签"} onCancel={e=>{e.preventDefault();if(!busy)close()}}>
 <div className="mn-top"><b>{privateMode?"私密便签":"Memo 便签"}</b><div className="mn-top-actions">{privateMode&&vault&&<button type="button" disabled={busy} onClick={()=>{lockVault(key);close("私密便签已锁定")}}>锁定</button>}<button type="button" disabled={busy} onClick={()=>close()}>关闭</button></div></div>
 {privateMode&&<p className="mn-hint">仅保存在此浏览器，不发给大模型、不同步。切到后台或满 5 分钟自动锁定；清除网站数据或忘记口令将无法恢复。</p>}
 <fieldset disabled={busy}>
 {privateMode&&!vault?<form onSubmit={e=>{e.preventDefault();void run(enter)}}>
 <label>{initial===null?"设置独立口令（至少 12 个字符）":"输入独立口令"}<input type="password" autoComplete="off" value={pass} onChange={e=>setPass(e.target.value)}/></label>
 {initial===null&&<label>确认口令<input type="password" autoComplete="off" value={again} onChange={e=>setAgain(e.target.value)}/></label>}
 <button className="mn-primary">{initial===null?"继续":"解锁"}</button></form>
 :index===null?<><input aria-label="查找便签" placeholder="输入名称或关键词" value={query} onChange={e=>setQuery(e.target.value)}/>
 {vault?<>{hits.map(x=><div className="mn-item-row" key={x.i}><button type="button" className="mn-item" onClick={()=>select(x.i)}>{x.title} · ••••••</button><button type="button" className="mn-copy" onClick={()=>void run(()=>quickCopy(x.value,x.title))}>复制</button></div>)}
 {!hits.length&&<p>没有匹配的私密便签</p>}
 {query&&<button type="button" onClick={()=>setQuery("")}>查看全部</button>}
 <button type="button" className="mn-primary" onClick={()=>select(-1)}>新建私密便签</button></>:
 <>{publicHits.map(x=><button type="button" className="mn-item" key={x.id} onClick={()=>openNote(x.id,x.title)}>{x.title||"未命名笔记"}</button>)}
 {!publicHits.length&&<p>没有匹配的便签</p>}</>}</>:
 <><label>便签名称<input placeholder="例如 Tavily 搜索 API" value={title} maxLength={160} onChange={e=>setTitle(e.target.value)} autoComplete="off"/></label>
 {privateMode&&<div className="mn-top"><button type="button" onClick={()=>setShow(!show)}>{show?"隐藏内容":"查看或编辑内容"}</button>
 <button type="button" onClick={()=>void run(()=>quickCopy(value))}>复制内容</button></div>}
 {(!privateMode||show)?<textarea aria-label="便签内容" rows={6} autoComplete="off" spellCheck={false} value={value} onChange={e=>setValue(e.target.value)}/>:<p>{value?"••••••••  ·  已隐藏":"点「查看或编辑内容」输入私密信息"}</p>}
 {privateMode&&index>=0&&<button type="button" onClick={()=>void run(async()=>{if(vault&&confirm("删除这条私密便签？")){const updated=await persist(key,vault,vault.items.filter((_,i)=>i!==index));setCachedVault(key,updated);close("私密便签已删除")}})}>删除</button>}
 <button type="button" className="mn-primary" onClick={()=>void run(save)}>{privateMode?"加密保存":"保存到 Memo"}</button>
 {privateMode&&<button type="button" onClick={()=>select(null)}>返回列表</button>}</>}
 </fieldset>
 {error&&<p role="alert">{error}</p>}{info&&<p role="status">{info}</p>}
 </dialog>
}

