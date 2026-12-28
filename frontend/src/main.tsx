import {NoteSheet} from "./NoteSheet";
import {lockVault,noteRequest,sensitive,type RequestNote} from "./private-notes";
import {McpSettings} from "./mcp-settings";
import {type AgentTask} from "./agent-tasks";
import React, {useState,useEffect,useLayoutEffect,useRef,useCallback,useMemo} from "react";
import {createRoot} from "react-dom/client";
import {sharedMotion,motionNode,animateFromRect,motionReduced} from "./motion";
import {newId,owns} from "./compat";
import {finishSplash} from "./splash";
import {apiUrl} from "./api-url";
import {useVisualViewport,useChatScroll} from "./chat-viewport";
import {RichText} from "./richtext";
import {SquarePen,ArrowUp,Square,Copy,RotateCcw,Trash2,X,Settings,MessageCircle,Plus,GitBranch,Pencil,Search,Image,ArrowDown,FileText,MoreHorizontal,ArrowLeft,ChevronRight,ChevronDown,Quote,FolderOpen,ChevronLeft,Volume2,Mic,Pin,ImagePlus,Archive,Palette,Eye,EyeOff,Bell,Globe,Brain,Clock,CalendarDays} from "lucide-react";
import "./style.css";
import {ThemeSheet,readTheme,applyTheme,themeFor,themeKey,type ThemeId} from "./theme";
import {MayMark} from "./brand";
import {prepareImage} from "./attachments";
import {MemorySettings} from "./memory";
import {ComponentView, type Component,type RecordProposal} from "./components";
import {FileCard, readAttachment, type DocFile} from "./files";
import {Workspace, type WorkSeed} from "./workspace";
import {HubAvatar,PrimaryNav,type Destination} from "./navigation";
import {Library,type AssetKind} from "./library";
import {AssetSearch,type AssetHit} from "./asset-search";
import {Mio,type MioItem} from "./mio";
import {sharedId,readShared,clearShared} from "./share-inbox";
import {Records,type RecordSeed,type MemoTab} from "./records";
import {Watch,type WatchData} from "./watch";
import {loadDrafts, type Draft, type Drafts, type ContextRef} from "./drafts";
import "./theme.css";
import {useInternalBack} from "./internal-back";

applyTheme(readTheme());

type Source={id:string;title:string;url:string;snippet:string;date?:string;provider?:string};
type ReplyVersion={steps?:string[];content:string;sources?:Source[];error?:string;stopped?:boolean;components?:Component[];contextInfo?:string;memoryCount?:number;warning?:string;fileInfo?:string};
type PendingConfirmation={token:string;label:string;preview:string;tid:string;mid:string;taskId?:string};
type Message={processingMs?:number;processingSince?:number;systemActions?:{target:"mio"|"record"|"watch"|"work"|"memory"|"task";label:string;id?:string}[];memoSaved?:{id:string;title:string;revision:number;created?:boolean};sentAt?:number;refs?:ContextRef[];steps?:string[];id:string;role:"user"|"assistant";content:string;sources?:Source[];model?:string;error?:string;stopped?:boolean;images?:string[];contextInfo?:string;memoryCount?:number;warning?:string;components?:Component[];files?:DocFile[];fileInfo?:string;versions?:ReplyVersion[];version?:number;generatedImages?:string[];imageTask?:boolean};
type Thread={id:string;title:string;messages:Message[];updated:number;parent?:string;pinned?:boolean;archived?:boolean};
type Config={available:boolean;vision:boolean;search:boolean};
const key="may:threads:v1";
const uid=newId;
function historyGroups(threads:Thread[]){
 const now=new Date(),yesterday=new Date(now);yesterday.setDate(now.getDate()-1);
 const day=(value:number)=>new Date(value).toDateString();
 const groups=new Map<string,Thread[]>();
 for(const t of [...threads].sort((a,b)=>Number(!!b.pinned)-Number(!!a.pinned)||b.updated-a.updated)){
  const d=day(t.updated),label=t.pinned?"置顶":d===now.toDateString()?"今天":d===yesterday.toDateString()?"昨天":"更早";
  const list=groups.get(label)||[];list.push(t);groups.set(label,list);
 }
 return Array.from(groups,([label,items])=>({label,items}));
}
const empty=():Thread=>({id:uid(),title:"新对话",messages:[],updated:Date.now()});
function load():Thread[]{
  try { const v=JSON.parse(localStorage.getItem(key)||"[]");return Array.isArray(v)?v.filter(x=>x&&typeof x.id==="string"&&Array.isArray(x.messages)):[]; } catch{return []}
}
type User={id:string;username:string;avatar?:string};
type Snapshot={revision:number;threads:Thread[];threadRevs?:Record<string,number>;recovered?:boolean};
async function requestApi(path:string,payload?:unknown,timeoutMs=0,account?:string){
 const controller=timeoutMs?new AbortController():undefined;
 const timer=controller?window.setTimeout(()=>controller.abort(),timeoutMs):undefined;
 try{
  const headers:Record<string,string>=account?{"X-May-Account":account}:{};
  const response=await fetch(apiUrl(path),payload===undefined?{cache:"no-store",headers,signal:controller?.signal}:{method:"POST",headers:{...headers,"Content-Type":"application/json","X-May-Request":"1"},body:JSON.stringify(payload),signal:controller?.signal});
  let result:any;
  try{result=await response.json()}catch{throw Error("服务接口返回的不是 JSON（HTTP "+response.status+"）：请检查反向代理和后端")}
  if(!response.ok)throw Object.assign(Error(typeof result?.error==="string"?result.error:"请求失败"),{status:response.status});
  return result;
 }catch(e){if(controller?.signal.aborted)throw Error("连接 May 服务超时，请检查服务器");throw e}
 finally{if(timer!==undefined)window.clearTimeout(timer)}
}
const api=requestApi;
function Root(){
 const [user,setUser]=useState<User|null>(null);
 const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
 const [registration,setRegistration]=useState(false);
 const [singleUser,setSingleUser]=useState<boolean|null>(null);
 const [register,setRegister]=useState(false);
 const [inviteRequired,setInviteRequired]=useState(true),[showPassword,setShowPassword]=useState(false),[repeat,setRepeat]=useState("");
 const [loading,setLoading]=useState(true);
 const [working,setWorking]=useState(false);
 const [error,setError]=useState("");
 const [username,setUsername]=useState("");
 const [password,setPassword]=useState("");
 const [invite,setInvite]=useState("");
 async function open(u:User,prefetched?:Snapshot){
  const data=prefetched??await api("threads",undefined,15000,u.id) as Snapshot;
  if(!u||typeof u.id!=="string"||typeof u.username!=="string"||!data||typeof data.revision!=="number"||!Array.isArray(data.threads)||data.threads.some(t=>!t||typeof t.id!=="string"||typeof t.title!=="string"||!Array.isArray(t.messages)||t.messages.some(m=>!m||typeof m.id!=="string"||typeof m.content!=="string"||!["user","assistant"].includes(m.role))))throw Error("历史接口格式异常，未修改任何原有记录");
  setUser(u);setSnapshot(data);
 }
 async function connect(){
  setLoading(true);setError("");
  // Bind the snapshot to the authenticated account, even when another tab changes the session.
  try{const a=await api("auth",undefined,15000);if(!a||typeof a.singleUser!=="boolean")throw Error("服务版本不匹配，请更新后端及前端");setSingleUser(a.singleUser===true);setRegistration(a.registration);setInviteRequired(a.inviteRequired!==false);if(a.user)await open(a.user);else if(a.singleUser)throw Error("个人服务未初始化")}
  catch(e){setError(e instanceof Error?e.message:"无法连接服务")}
  finally{setLoading(false)}
 }
 useEffect(()=>{void connect()},[]);
 // Reveal the real shell on its first paint; a slow API must not hold the splash.
 useLayoutEffect(()=>{finishSplash()},[]);
 async function submit(e:React.FormEvent){
  e.preventDefault();if(working)return;setError("");if(register&&password!==repeat){setError("两次输入的密码不一致");return}setWorking(true);
  try{const a=await api(register?"register":"login",{username:username.trim(),password,invite},15000);await open(a.user);setPassword("");setRepeat("");setInvite("")}catch(e){setError(e instanceof Error?e.message:"登录失败")}finally{setWorking(false)}
 }
 if(user&&snapshot)return <App key={user.id} user={user} snapshot={snapshot} singleUser={singleUser===true}/>;
 if(singleUser!==false)return <div className="app startup-chat"><aside className="sidebar"><div className="sidehead"><div className="product-brand"><MayMark size={27}/><b>May</b><span className="product-caption">智能助手</span></div></div></aside><main><header><div className="product-brand"><MayMark size={24}/><b>May</b><span className="product-caption">智能助手</span></div></header><div className="conversation"><div className="welcome"><MayMark size={42}/><h1>和 May 聊聊</h1><p role={loading?"status":"alert"}>{loading?"正在连接…":error||"无法连接服务"}</p>{!loading&&<button className="outline" onClick={()=>void connect()}>重试</button>}</div></div><div className="composer-wrap"><div className="composer"><div className="compose-line"><button className="icon may-add" disabled aria-label="添加内容"><Plus size={24}/></button><div className="composebox"><textarea rows={1} disabled placeholder="给 May 发消息" aria-label="连接中，暂不能发送"/><button className="send" disabled aria-label="发送"><ArrowUp size={22}/></button></div></div></div></div></main></div>;
 return <main className="auth-page"><section className="auth-form">
 <MayMark size={42} motion="draw"/>
 <h1>{register?"创建 May 账号":"欢迎来到 May"}</h1><p className="muted">一个账号，连接 May、Memo 与 MIO。</p>
 {loading?<p className="muted">正在连接服务…</p>:<form onSubmit={submit}>
 <label>用户名<input value={username} onChange={e=>setUsername(e.target.value)} autoComplete="username" autoCapitalize="none" spellCheck={false} required minLength={3} maxLength={32} disabled={working}/></label>
 <label htmlFor="may-auth-password">密码</label><div className="auth-password"><input id="may-auth-password" type={showPassword?"text":"password"} value={password} onChange={e=>setPassword(e.target.value)} autoComplete={register?"new-password":"current-password"} required minLength={8} maxLength={128} disabled={working}/><button type="button" className="icon" aria-label={showPassword?"隐藏密码":"显示密码"} onClick={()=>setShowPassword(v=>!v)}>{showPassword?<EyeOff size={19}/>:<Eye size={19}/>}</button></div>
 {register&&<label>确认密码<input type={showPassword?"text":"password"} value={repeat} onChange={e=>setRepeat(e.target.value)} autoComplete="new-password" required minLength={8} maxLength={128} disabled={working}/></label>}
 {register&&inviteRequired&&<label>邀请码<input type="password" value={invite} onChange={e=>setInvite(e.target.value)} required autoComplete="off" disabled={working}/></label>}
 {error&&<p className="error" role="alert">{error}</p>}
 <button type="submit" className="auth-submit" disabled={working}>{working?"正在连接":register?"注册":"登录"}</button>
 {registration&&<button className="text-link" type="button" disabled={working} onClick={()=>{setRegister(v=>!v);setError("");setPassword("");setRepeat("");setInvite("");setShowPassword(false)}}>{register?"已有账号，登录":"创建账号"}</button>}
 </form>}
 </section></main>
}
function App({user,snapshot,singleUser}:{user:User;snapshot:Snapshot;singleUser:boolean}){
 const api=useCallback((path:string,payload?:unknown,timeoutMs=0)=>requestApi(path,payload,timeoutMs,user.id),[user.id]);
 const [passwordEditing,setPasswordEditing]=useState(false),[currentPassword,setCurrentPassword]=useState(""),[newPassword,setNewPassword]=useState(""),[confirmPassword,setConfirmPassword]=useState(""),[passwordBusy,setPasswordBusy]=useState(false),[passwordError,setPasswordError]=useState("");
 const [noteSheet,setNoteSheet]=useState<RequestNote|null>(null),noteFromHub=useRef(false);
 function privateNotes(fromHub=false){
  noteFromHub.current=fromHub;
  setAddOpen(false);
  setNoteSheet({mode:"private",text:"",query:""})
 }
 const draftKey="may:drafts:"+user.id;
 const [drafts,setDrafts]=useState<Drafts>(()=>loadDrafts(draftKey));
 const [threads,setThreads]=useState<Thread[]>(()=>{
  const known=new Set(snapshot.threads.map(t=>t.id));
  const pending=Object.keys(drafts).filter(id=>!known.has(id)).map(id=>({...empty(),id}));
  const all=[...pending,...snapshot.threads];return all.some(t=>!t.archived&&owns(drafts,t.id))?all:[empty(),...all];
 });
 const [active,setActive]=useState(()=>(threads.find(t=>!t.archived&&owns(drafts,t.id))||threads.find(t=>!t.archived)||threads[0]).id);
 const draft=owns(drafts,active)?drafts[active]:{input:"",attachments:[],files:[]};
 const input=draft.input,attachments=draft.attachments,files=draft.files,refs=draft.refs||[];
 function changeDraft<K extends keyof Draft>(key:K,value:Draft[K]|((old:Draft[K])=>Draft[K])){
  setDrafts(prev=>{const old=owns(prev,active)?prev[active]:{input:"",attachments:[],files:[]};const next={...old,[key]:typeof value==="function"?(value as (old:Draft[K])=>Draft[K])(old[key]):value};const all={...prev};if(next.input||next.attachments.length||next.files.length||next.refs?.length)all[active]=next;else delete all[active];return all});
 }
 const setInput=(value:string|((old:string)=>string))=>changeDraft("input",value);
 const setAttachments=(value:string[]|((old:string[])=>string[]))=>changeDraft("attachments",value);
 const setFiles=(value:DocFile[]|((old:DocFile[])=>DocFile[]))=>changeDraft("files",value);
 const setRefs=(value:ContextRef[])=>changeDraft("refs",value);
 const [workspace,setWorkspace]=useState<{seed?:WorkSeed}|null>(null);
 const [library,setLibrary]=useState<AssetKind|null>(null);
 const [assetSearch,setAssetSearch]=useState(false);
 const [assetTarget,setAssetTarget]=useState<string|undefined>();
 const [recordChange,setRecordChange]=useState(0);
 const [watchOpen,setWatchOpen]=useState(false),[watchUnread,setWatchUnread]=useState(0),watchFromHub=useRef(false);
 function closeWatch(){setWatchOpen(false);if(watchFromHub.current){watchFromHub.current=false;setSettingsPage("home");setSettings(true)}}
 function closeNoteSheet(message?:string){setNoteSheet(null);if(noteFromHub.current){noteFromHub.current=false;setSettingsPage("home");setSettings(true)}if(message){setNotice(message);setRecordChange(n=>n+1)}}

 const updateWatch=useCallback((x:WatchData)=>setWatchUnread(x.unread||0),[]);
 const [attentionReports,setAttentionReports]=useState<{taskId:string;threadId:string;messageId:string;title:string;status:string;summary:string;created:number}[]>([]);
 const [memoryCandidates,setMemoryCandidates]=useState<{id:string;body:string;source:string;originRef:string;created:number}[]>([]);
 const [starters,setStarters]=useState<string[]>([]);
 const deliveredReports=useRef<Set<string>>(new Set());
 useEffect(()=>{
  let live=true;
  const read=()=>api("attention",undefined,8000).then(x=>{
   if(!live||!x||typeof x!=="object")return;
   if(typeof x.watchUnread==="number")setWatchUnread(x.watchUnread);
   const reps=Array.isArray(x.reports)?x.reports:[];
   setAttentionReports(reps);
   setMemoryCandidates(Array.isArray(x.memoryCandidates)?x.memoryCandidates:[]);
   for(const r of reps){
    if(r?.taskId&&r?.threadId&&r?.messageId&&r?.summary&&!deliveredReports.current.has(r.taskId)){
     deliveredReports.current.add(r.taskId);
     patch(r.threadId,r.messageId,m=>({...m,content:r.summary,stopped:false,error:undefined}));
     setNotice(r.status==="waiting_approval"?"后台任务等待你确认":"后台任务已完成，结果已回到原对话");
    }
   }
  }).catch(()=>api("watch/status",undefined,8000).then(x=>{if(live)updateWatch(x)}).catch(()=>{}));
  void read();
  const t=window.setInterval(()=>{if(document.visibilityState!=="hidden")void read()},15000);
  return()=>{live=false;window.clearInterval(t)};
 },[api,updateWatch]);
 async function openReport(r:{taskId:string;threadId:string;messageId:string;summary:string;title:string}){
  setSettings(false);setRecords(null);setMio(false);setWatchOpen(false);
  setActive(r.threadId);
  if(r.summary)patch(r.threadId,r.messageId,m=>({...m,content:r.summary,stopped:false,error:undefined}));
  setAttentionReports(p=>p.filter(x=>x.taskId!==r.taskId));
  await api("attention/seen",{taskId:r.taskId}).catch(()=>{});
 }
 async function resolveCandidate(id:string,decision:"accept"|"dismiss"){
  try{await api("memory/candidates",{id,decision});setMemoryCandidates(p=>p.filter(x=>x.id!==id));setNotice(decision==="accept"?"已记住":"已忽略")}
  catch(e){setNotice(e instanceof Error?e.message:"操作失败")}
 }
 const [confirmations,setConfirmations]=useState<PendingConfirmation[]>([]);
 useEffect(()=>{let alive=true;api("confirmations/pending").then(result=>{if(!alive||!Array.isArray(result.items))return;const items:PendingConfirmation[]=result.items.filter((x:any)=>typeof x?.token==="string"&&typeof x?.label==="string"&&typeof x?.preview==="string"&&typeof x?.tid==="string"&&typeof x?.mid==="string");setConfirmations(old=>[...old,...items.filter(x=>!old.some(y=>y.token===x.token))])}).catch(()=>{});return()=>{alive=false}},[]);
 const [confirming,setConfirming]=useState(false),[approvalDeferred,setApprovalDeferred]=useState(false);
 const approvalVisible=confirmations.length>0&&!approvalDeferred;
 useEffect(()=>{if(!confirmations.length)setApprovalDeferred(false)},[confirmations.length]);
 const confirmationLock=useRef(false);
 async function openTaskApprovals(id:string){const data=await api("confirmations/pending");if(!Array.isArray(data.items))throw Error("审批列表格式异常");const items:PendingConfirmation[]=data.items.filter((x:any)=>x.taskId===id&&typeof x.token==="string"&&typeof x.label==="string"&&typeof x.preview==="string"&&typeof x.tid==="string"&&typeof x.mid==="string");if(!items.length)throw Error("待审批操作已结束，请刷新任务");setConfirmations(old=>[...items,...old.filter(x=>x.taskId!==id)]);setApprovalDeferred(false)}
 function resumeTask(task:AgentTask){watchFromHub.current=false;if(!canGenerate(task.threadId)){setNotice("任务当前无法继续，请稍后再试");return}const target=threads.find(t=>t.id===task.threadId);setWatchOpen(false);setSettings(false);setRecords(null);setMio(false);setActive(task.threadId);if(target)void generate(target.id,target.messages,undefined,undefined,{taskId:task.id,mid:task.messageId});else{const recovered={...empty(),id:task.threadId,title:task.title||"恢复任务"};void generate(recovered.id,[{id:uid(),role:"user",content:task.title||"恢复任务"}],recovered,undefined,{taskId:task.id,mid:task.messageId})}}
 async function resolveConfirmation(item:PendingConfirmation,decision:"confirm"|"cancel"){
  if(confirmationLock.current)return;confirmationLock.current=true;setConfirming(true);
  try{const result=await api("confirmations/resolve",{token:item.token,decision});const action=decision==="confirm"&&["record","mio","watch","work","memory","task"].includes(result?.target);const addReceipt=(m:Message):Message=>action?{...m,systemActions:[...(m.systemActions||[]),{target:result.target,label:result.label,id:result.id}].slice(0,6)}:m;if(decision==="confirm"){if(action){patch(item.tid,item.mid,addReceipt);setRecordChange(n=>n+1);setMioChange(n=>n+1)}setNotice(result?.label||"操作已完成")}else setNotice("已取消操作，未修改数据");const target=threads.find(t=>t.id===item.tid);if(result?.resume===true&&target?.messages.at(-1)?.id===item.mid&&!confirmations.some(x=>x.token!==item.token&&x.tid===item.tid&&x.mid===item.mid)&&canGenerate(item.tid)){if(result.taskId){const data=await api("agent/tasks");const next=data.items?.find((x:AgentTask)=>x.id===result.taskId);if(next?.canResume)void generate(item.tid,target.messages.map(m=>m.id===item.mid?addReceipt(m):m),undefined,undefined,{taskId:next.id,mid:item.mid})}else void generate(item.tid,target.messages.map(m=>m.id===item.mid?addReceipt(m):m),undefined,undefined,{token:item.token,mid:item.mid})}}
  catch(e){setNotice(e instanceof Error?e.message:"操作失败，请重新发起")}
  finally{setConfirmations(p=>p.filter(x=>x.token!==item.token));confirmationLock.current=false;setConfirming(false)}
 }
 async function openHit(hit:AssetHit){
  if(hit.kind==="chat"){if(!threads.some(t=>t.id===hit.id))throw Error("对话已不存在");setActive(hit.id)}
  else if(hit.kind==="record"){const x=await api("records");const record=x.items.find((v:any)=>v.id===hit.id);if(!record)throw Error("记录已不存在");setRecords({seed:record,existing:true})}
  else if(hit.kind==="work"){const x=await api("artifacts/"+hit.id);setWorkspace({seed:x})}
  else{setAssetTarget(hit.id);setLibrary("file")}
  setAssetSearch(false);
 }
 const [mio,setMio]=useState(false);
 const [mioVisited,setMioVisited]=useState(false);
 const [mioChange,setMioChange]=useState(0);
 const [mioFocusChange,setMioFocusChange]=useState(0);
 type BriefPlan={id:string;revision:number;kind:"task"|"event";title:string;date:string;time:string;repeat:string;done:boolean};
 type BriefData={plans:BriefPlan[];latestDiary:{id:string;date:string;title:string;author?:string}|null;signals:{key:string;title:string;source:string;sourceUrl:string}[];focus:string[]};
 const [brief,setBrief]=useState<BriefData|null>(null);
 const [briefWorking,setBriefWorking]=useState<string|null>(null),briefLock=useRef(false);
 const [mioArticle,setMioArticle]=useState<MioItem|null>(null);
 const [signalWorking,setSignalWorking]=useState<string|null>(null),signalLock=useRef(false),signalAttempt=useRef(0);
 const [signalError,setSignalError]=useState<{key:string;message:string}|null>(null);
 function localToday(){const d=new Date();return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")}
 async function openBriefSignal(s:BriefData["signals"][number]){
  if(signalLock.current)return;const attempt=++signalAttempt.current;signalLock.current=true;setSignalWorking(s.key);setSignalError(null);
  try{const item=await api("mio/article/"+s.key,undefined,8000) as MioItem;if(attempt!==signalAttempt.current)return;if(!item||item.key!==s.key||typeof item.title!=="string")throw Error("资讯编号不匹配");
   navigate("mio",true);setMioArticle(item);
  }catch(e){if(attempt===signalAttempt.current)setSignalError({key:s.key,message:e instanceof Error?e.message:"暂时无法打开资讯，请刷新信息流"})}
  finally{if(attempt===signalAttempt.current){signalLock.current=false;setSignalWorking(null)}}
 }

 useEffect(()=>{let live=true;api("starters",undefined,8000).then(x=>{if(live&&Array.isArray(x?.items))setStarters(x.items.filter((s:unknown)=>typeof s==="string").slice(0,3))}).catch(()=>{});return()=>{live=false}},[api,recordChange,mioFocusChange]);
 useEffect(()=>{let live=true;api("brief",undefined,8000).then(x=>{if(live&&x&&typeof x==="object")setBrief({plans:Array.isArray(x.plans)?x.plans:[],latestDiary:x.latestDiary||null,signals:Array.isArray(x.signals)?x.signals:[],focus:Array.isArray(x.focus)?x.focus:[]})}).catch(()=>{});return()=>{live=false}},[api,recordChange,mioChange,mioFocusChange]);
 async function completeBriefPlan(p:BriefPlan){
  const today=localToday();
  if(briefLock.current||p.kind!=="task"||!!(p.repeat&&p.date>today))return;
  briefLock.current=true;setBriefWorking(p.id);
  try{
   const saved=await api("records/complete",{id:p.id,revision:p.revision,date:today,done:true});
   setBrief(old=>old?{...old,plans:p.repeat?old.plans.map(x=>x.id===p.id?{...x,date:saved.date,revision:saved.revision}:x):old.plans.filter(x=>x.id!==p.id)}:old);
   setRecordChange(n=>n+1);
   setNotice(p.repeat?"本次已完成 · 下次 "+saved.date:"已完成 · "+p.title);
  }catch(e){setNotice(e instanceof Error?e.message:"更新失败");setRecordChange(n=>n+1)}
  finally{briefLock.current=false;setBriefWorking(null)}
 }

 const [memoTab,setMemoTab]=useState<MemoTab>("diary");
 const [memoOverlay,setMemoOverlay]=useState({hideHub:false,blockSwipe:false});
 const [mioOverlay,setMioOverlay]=useState({hideHub:false,blockSwipe:false});
 const onMemoHeaderState=useCallback((hideHub:boolean,blockSwipe:boolean)=>setMemoOverlay(old=>old.hideHub===hideHub&&old.blockSwipe===blockSwipe?old:{hideHub,blockSwipe}),[]);
 const onMioHeaderState=useCallback((hideHub:boolean,blockSwipe:boolean)=>setMioOverlay(old=>old.hideHub===hideHub&&old.blockSwipe===blockSwipe?old:{hideHub,blockSwipe}),[]);
 const [mioReturn,setMioReturn]=useState<{tid:string;source:"MIO"|"Memo";recordId?:string}|null>(null);
 const [records,setRecords]=useState<{seed?:RecordSeed;returnAfterSave?:boolean;operation?:string;fromMio?:boolean;existing?:boolean}|null>(null);
 const shareOpening=useRef<string|undefined>(undefined);
 useEffect(()=>{
  const openShare=async()=>{
   const id=sharedId();if(!id||shareOpening.current===id)return;
   shareOpening.current=id;
   try{const seed=await readShared(id);if(!seed){setNotice("分享内容不存在或已过期，请重新分享");await clearShared(id);return}
    setMio(false);setRecords({seed,operation:"pwa-share:"+id,returnAfterSave:true});
   }catch{setNotice("读取分享内容失败，请重新分享")}finally{shareOpening.current=undefined}
  };
  void openShare();window.addEventListener("hashchange",openShare);return()=>window.removeEventListener("hashchange",openShare);
 },[]);
 function dismissShared(operation?:string){if(operation?.startsWith("pwa-share:"))void clearShared(operation.slice(10)).catch(()=>{})}
 function navigate(id:Destination,fromSignal=false){
  if(id!=="chat"&&approvalVisible&&!/删除|清空/.test(confirmations[0].label)&&!confirming)setApprovalDeferred(true);
  if(!fromSignal&&signalLock.current){signalAttempt.current++;signalLock.current=false;setSignalWorking(null);setSignalError(null)}
  setWatchOpen(false);setDrawer(false);setAddOpen(false);setLibrary(null);setAssetTarget(undefined);setAssetSearch(false);setWorkspace(null);setMio(id==="mio");if(id==="mio")setMioVisited(true);setRecords(id==="records"?{}:null);
  if(id!=="records")setMemoOverlay({hideHub:false,blockSwipe:false});
  if(id!=="mio")setMioOverlay({hideHub:false,blockSwipe:false});
 }
 const openCode=useCallback((seed:WorkSeed)=>setWorkspace({seed}),[]);
 const revision=useRef(snapshot.revision);
 const useIncremental=useRef(snapshot.threadRevs!==undefined);
 const threadRevs=useRef<Record<string,number>>(snapshot.threadRevs?{...snapshot.threadRevs}:{});
 const initialMap=useMemo(()=>{const m=new Map<string,string>();for(const t of snapshot.threads){if(t.messages.length)m.set(t.id,JSON.stringify(t))}return m},[snapshot]);
 const initialHistory=useMemo(()=>JSON.stringify(snapshot.threads.filter(t=>t.messages.length)),[snapshot]);
 const savedMap=useRef<Map<string,string>>(snapshot.recovered?new Map():new Map(initialMap));
 const saved=useRef(snapshot.recovered?"":initialHistory);
 const saving=useRef(false);
 const blocked=useRef(false);
 const [syncTick,setSyncTick]=useState(0);
 const [syncError,setSyncError]=useState("");
 const [syncStatus,setSyncStatus]=useState("已同步");
 const latest=useRef(saved.current);
 const latestMap=useRef<Map<string,string>>(new Map(initialMap));
 const [config,setConfig]=useState<Config>({available:false,vision:false,search:false});
 const [imageAvailable,setImageAvailable]=useState(false);
 const [imageMode,setImageMode]=useState(false);
 const model=config.available;
 const [useMemory,setUseMemory]=useState(true);
 const [interactive,setInteractive]=useState(()=>{try{return localStorage.getItem("may:interactive")!=="0"}catch{return true}});
 useEffect(()=>{try{localStorage.setItem("may:interactive",interactive?"1":"0")}catch{}},[interactive]);
 const [showArchived,setShowArchived]=useState(false);
 const [historyAction,setHistoryAction]=useState<string|null>(null);
 const [rename,setRename]=useState<{id:string;title:string}|null>(null);
 const documentInput=useRef<HTMLInputElement|null>(null);
 const [preview,setPreview]=useState<{name:string;text:string;truncated:boolean}|null>(null);
 const [sourceDetail,setSourceDetail]=useState<Source|null>(null);
 const [more,setMore]=useState<number|null>(null);
 const [uploading,setUploading]=useState(false);
 const fileInput=useRef<HTMLInputElement|null>(null);
 const [edit,setEdit]=useState<{index:number;text:string}|null>(null);
 const [drawer,setDrawer]=useState(false);
 function moveDrawer(open:boolean){if(drawer===open)return;sharedMotion(()=>setDrawer(open),[{name:"may-brand",from:()=>motionNode(open?".may-brand-menu .product-brand":"#may-sidebar .sidehead .product-brand"),to:()=>motionNode(open?"#may-sidebar .sidehead .product-brand":".may-brand-menu .product-brand")}])}
 const [avatar,setAvatar]=useState(user.avatar||""),[avatarBusy,setAvatarBusy]=useState(false);
 const avatarInput=useRef<HTMLInputElement|null>(null);
 async function cropAvatar(file:File):Promise<string>{
  const url=URL.createObjectURL(file);
  try{
   const img=await new Promise<HTMLImageElement>((res,rej)=>{const el=new window.Image();el.onload=()=>res(el);el.onerror=()=>rej(Error("图片读取失败"));el.src=url});
   const size=160,side=Math.min(img.naturalWidth,img.naturalHeight),sx=(img.naturalWidth-side)/2,sy=(img.naturalHeight-side)/2;
   const c=document.createElement("canvas");c.width=size;c.height=size;
   const ctx=c.getContext("2d");if(!ctx)throw Error("浏览器不支持裁剪头像");
   ctx.drawImage(img,sx,sy,side,side,0,0,size,size);
   let out=c.toDataURL("image/webp",0.84);
   if(!out.startsWith("data:image/webp")||out.length>110000)out=c.toDataURL("image/jpeg",0.82);
   if(out.length>118000)throw Error("图片过大，请换一张更小的图片");
   return out;
  }finally{URL.revokeObjectURL(url)}
 }
 async function uploadAvatar(file?:File){
  if(!file||avatarBusy)return;
  if(!/^image\/(jpeg|png|webp)$/.test(file.type)){setNotice("仅支持 JPG、PNG 或 WebP 图片");return}
  if(file.size>10*1024*1024){setNotice("图片不能超过 10 MB");return}
  setAvatarBusy(true);
  try{const dataUrl=await cropAvatar(file);const res=await api("account/avatar",{avatar:dataUrl});setAvatar(res.avatar||dataUrl);setNotice("头像已更新")}
  catch(e){setNotice(e instanceof Error?e.message:"头像更新失败")}
  finally{setAvatarBusy(false)}
 }
 async function clearAvatar(){
  if(avatarBusy)return;setAvatarBusy(true);
  try{await api("account/avatar",{avatar:""});setAvatar("");setNotice("已恢复默认头像")}
  catch(e){setNotice(e instanceof Error?e.message:"恢复失败")}
  finally{setAvatarBusy(false)}
 }
 function moveHub(open:boolean){if(settings===open)return;sharedMotion(()=>{if(open){setSettingsPage("home");setDrawer(false)}setSettings(open)},[{name:"may-hub",from:()=>motionNode(open?".hub-avatar":".settings-avatar-btn"),to:()=>motionNode(open?".settings-avatar-btn":".hub-avatar")}])}
 const [addOpen,setAddOpen]=useState(false);
 const [theme,setTheme]=useState<ThemeId>(readTheme),[themeOpen,setThemeOpen]=useState(false);
 useLayoutEffect(()=>{applyTheme(theme)},[theme]);
 useEffect(()=>{const sync=(e:StorageEvent)=>{if(e.key===themeKey||e.key===null)setTheme(readTheme())};window.addEventListener("storage",sync);return()=>window.removeEventListener("storage",sync)},[]);
 function changeTheme(id:ThemeId){applyTheme(id);setTheme(id);try{localStorage.setItem(themeKey,id)}catch{setNotice("本机主题保存失败，刷新后将恢复默认主题")}}
 const [settings,setSettings]=useState(false);
 const [settingsPage,setSettingsPage]=useState<"home"|"reply"|"memory"|"mcp"|"account"|"data">("home");
 const [running,setRunning]=useState<Record<string,string>>({});
 const busy=owns(running,active),status=running[active]||"";
 const anyBusy=Object.keys(running).length>0;
 const serialized=useRef(new WeakMap<Thread,{normal?:string;interrupted?:string}>());
 // Unchanged conversations are never re-serialized when another one streams.
 const runningIds=Object.keys(running).sort().join(",");
 const serializedSnapshot=useMemo(()=>{const parts:string[]=[];const map=new Map<string,string>();for(const t of threads){if(!t.messages.length)continue;const isRunning=owns(running,t.id),mode=isRunning?"interrupted":"normal";let memo=serialized.current.get(t);if(!memo){memo={};serialized.current.set(t,memo)}if(memo[mode]===undefined)memo[mode]=JSON.stringify(isRunning?{...t,messages:t.messages.map((m,i)=>i===t.messages.length-1&&m.role==="assistant"?{...m,error:"页面恢复时回复尚未完成，可继续生成",stopped:undefined,processingSince:undefined}:m)}:t);const item=memo[mode]!;parts.push(item);map.set(t.id,item)}return{body:"["+parts.join(",")+"]",map}},[threads,runningIds]);
 latest.current=serializedSnapshot.body;
 latestMap.current=serializedSnapshot.map;
 const [notice,setNotice]=useState("");
 const [configError,setConfigError]=useState("");
 const [ready,setReady]=useState(false);
 // Warm the cheap server snapshot after chat is ready; never block initial chat.
 useEffect(()=>{if(!ready||mioVisited)return;const timer=window.setTimeout(()=>setMioVisited(true),1200);return()=>window.clearTimeout(timer)},[ready,mioVisited]);
 const jobs=useRef(new Map<string,AbortController>());
 const [listening,setListening]=useState(false),[voiceFeedback,setVoiceFeedback]=useState("");
 const voiceTimer=useRef<ReturnType<typeof setTimeout>|null>(null),voiceRun=useRef(0);
 const recognition=useRef<{abort:()=>void}|null>(null);
 const scroll=useRef<HTMLDivElement|null>(null);
 const scrollContent=useRef<HTMLDivElement|null>(null);
 const textarea=useRef<HTMLTextAreaElement|null>(null);
 const [expandedComposer,setExpandedComposer]=useState(false);
 const speechAvailable=window.isSecureContext&&(typeof (window as any).SpeechRecognition==="function"||typeof (window as any).webkitSpeechRecognition==="function");
 const composing=useRef(false);
 useVisualViewport();
 const thread=threads.find(t=>t.id===active)||threads[0];
 const messages=thread?.messages||[];
 const {showBottom,onScroll,bottom:toBottom,followLatest}=useChatScroll(active,!!messages.length,scroll,scrollContent);
 const [reviewJump,setReviewJump]=useState<{id:string;message?:string}|null>(null);
 function openConversation(id:string,message?:string){if(uploading||listening)return;setActive(id);setRecords(null);setNotice("");setReviewJump({id,message})}
 useEffect(()=>{if(!reviewJump||reviewJump.id!==active)return;const frame=requestAnimationFrame(()=>{if(reviewJump.message){const target=Array.from(scroll.current?.querySelectorAll<HTMLElement>("[data-message-id]")||[]).find(n=>n.dataset.messageId===reviewJump.message);if(target){target.scrollIntoView({block:"start"});onScroll()}}setReviewJump(null)});return()=>cancelAnimationFrame(frame)},[reviewJump,active]);
 function canGenerate(id:string){if(jobs.current.has(id)||!model)return false;if(jobs.current.size>=2){setNotice("最多同时生成两个对话");return false}return true}
 function voice(){
  if(recognition.current||listening){voiceRun.current++;const rec=recognition.current;recognition.current=null;if(voiceTimer.current)clearTimeout(voiceTimer.current);voiceTimer.current=null;rec?.abort();setListening(false);setVoiceFeedback("已停止语音输入");return}
  const Recognition=(window as any).SpeechRecognition||(window as any).webkitSpeechRecognition;
  if(!speechAvailable||!Recognition){setVoiceFeedback("此浏览器不支持语音输入，请使用键盘");return}
  if(!confirm("语音识别可能由浏览器的在线服务处理，继续？")){setVoiceFeedback("尚未开启语音输入，可继续使用键盘");return}
  const run=++voiceRun.current;let completed=false,failed=false;const reset=()=>{if(run!==voiceRun.current)return;if(voiceTimer.current)clearTimeout(voiceTimer.current);voiceTimer.current=null;recognition.current=null;setListening(false)};
  try{
   const rec=new Recognition();recognition.current=rec;rec.lang=navigator.language||"zh-CN";rec.interimResults=false;
   setListening(true);setVoiceFeedback("正在请求麦克风权限…");
   voiceTimer.current=setTimeout(()=>{failed=true;rec.abort();reset();setVoiceFeedback("浏览器未开启麦克风，请检查权限，或使用键盘")},7000);
   rec.onstart=()=>{if(run!==voiceRun.current)return;if(voiceTimer.current)clearTimeout(voiceTimer.current);voiceTimer.current=setTimeout(()=>{failed=true;rec.abort();reset();setVoiceFeedback("未识别到语音，请重试或使用键盘")},20000);setVoiceFeedback("正在聆听，点击麦克风停止")};
   rec.onresult=(e:any)=>{if(run!==voiceRun.current)return;completed=true;const value=Array.from(e.results as ArrayLike<any>).map((x:any)=>x[0].transcript).join(" ");setInput(p=>p+(p?" ":"")+value);setVoiceFeedback("已转为文字，请确认后发送")};
   rec.onerror=(e:any)=>{if(run!==voiceRun.current)return;failed=true;setVoiceFeedback(e.error==="not-allowed"||e.error==="service-not-allowed"?"麦克风权限未获准，请在浏览器设置中允许，或使用键盘":e.error==="no-speech"?"未识别到语音，请重试":e.error==="aborted"?"已停止语音输入":"语音识别失败，请检查网络或使用键盘");reset()};
   rec.onend=()=>{if(run!==voiceRun.current)return;if(!completed&&!failed)setVoiceFeedback("未识别到语音，请重试");reset()};rec.start()
  }catch{reset();setVoiceFeedback("无法启动语音识别，请检查浏览器和麦克风权限")}
 }
 function speak(text:string){if(!("speechSynthesis" in window)){setNotice("此浏览器不支持朗读");return}window.speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(text.slice(0,30000));utterance.lang=navigator.language||"zh-CN";window.speechSynthesis.speak(utterance)}
 async function refreshConfig(){
  try{
   const capabilities=api("capabilities").then(x=>x.imageGeneration===true,()=>false);
   const c=await api("config") as Config;
   setConfig(c);setReady(true);setConfigError("");
   setImageAvailable(await capabilities)
  }catch(e){setConfigError(e instanceof Error?e.message:"无法连接 May 服务");throw e}
 }
 useEffect(()=>{void refreshConfig().catch(()=>{})},[]);
 useEffect(()=>{try{localStorage.setItem(draftKey,JSON.stringify(drafts, (key,v)=>key==="input"&&typeof v==="string"&&(sensitive(v)||noteRequest(v)?.mode==="private")?"":v))}catch{setNotice("本机草稿保存失败，刷新前请复制文本")}},[draftKey,drafts]);
 useInternalBack(!!(noteSheet||watchOpen||approvalVisible||themeOpen||settings||rename||historyAction||sourceDetail||preview||more!==null||edit||library||records||mio||workspace||assetSearch||addOpen||drawer||showArchived),()=>{
   if(noteSheet){closeNoteSheet();return}
   if(approvalVisible){if(!confirming)setApprovalDeferred(true);return}
   if(watchOpen){closeWatch();return}
   if(themeOpen){setThemeOpen(false);return}
   if(settings){if(settingsPage!=="home")setSettingsPage("home");else moveHub(false);return}
   if(rename){setRename(null);return}
   if(historyAction){setHistoryAction(null);return}
   if(sourceDetail){setSourceDetail(null);return}
   if(preview){setPreview(null);return}
   if(more!==null){setMore(null);return}
   if(edit){setEdit(null);return}
   if(library||records||mio||workspace||assetSearch){window.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));return}
   if(addOpen){setAddOpen(false);return}
   if(drawer){moveDrawer(false);setShowArchived(false);return}
   if(showArchived)setShowArchived(false);
 });
 useEffect(()=>{const esc=(e:KeyboardEvent)=>{if(e.key!=="Escape")return;if(approvalVisible){if(!confirming)setApprovalDeferred(true);return}if(watchOpen||workspace||records||library||assetSearch)return;if(mio)return;if(rename)setRename(null);else if(historyAction)setHistoryAction(null);else if(sourceDetail)setSourceDetail(null);else if(preview)setPreview(null);else if(more!==null)setMore(null);else if(edit)setEdit(null);else if(settings){if(settingsPage!=="home")setSettingsPage("home");else moveHub(false)}else if(addOpen)setAddOpen(false);else if(drawer)moveDrawer(false)};window.addEventListener("keydown",esc);return()=>window.removeEventListener("keydown",esc)},[rename,historyAction,sourceDetail,preview,more,edit,settings,settingsPage,addOpen,drawer,workspace,library,records,mio,assetSearch,watchOpen,approvalVisible,confirming]);
 const currentModel=config;
 async function uploadFiles(files:FileList|null){
  if(!files||busy||uploading||!currentModel?.vision)return;
  setUploading(true);setNotice("");
  try{
   const room=4-attachments.length;
   for(const file of Array.from(files).slice(0,room)){
    const data=await prepareImage(file);
    const res=await api("images",{data});
    setAttachments(p=>p.includes(res.id)?p:[...p,res.id]);
   }
   if(files.length>room)setNotice("每条消息最多 4 张图片");
  }catch(e){setNotice(e instanceof Error?e.message:"上传失败")}
  finally{setUploading(false);if(fileInput.current)fileInput.current.value=""}
 }

 async function uploadDocuments(list:FileList|null){
  if(!list||busy||uploading)return;
  setUploading(true);setNotice("");
  try{
   const room=4-files.length;
   for(const f of Array.from(list).slice(0,room)){
    const data=await readAttachment(f);
    const info=await api("files",{name:f.name,data}) as DocFile;
    setFiles(p=>p.some(x=>x.id===info.id)?p:[...p,info]);
   }
   if(list.length>room)setNotice("每条消息最多 4 个文件");
  }catch(e){setNotice(e instanceof Error?e.message:"文件读取失败")}
  finally{setUploading(false);if(documentInput.current)documentInput.current.value=""}
 }
 async function openFile(f:DocFile){
  try{setPreview(await api("files/"+f.id))}catch(e){setNotice(e instanceof Error?e.message:"文件读取失败")}
 }

 async function syncNow(){
  if(saving.current||blocked.current||latest.current===saved.current)return;
  saving.current=true;
  const body=latest.current;
  const nextMap=new Map(latestMap.current);
  setSyncStatus("同步中");setSyncError("");
  let succeeded=false;
  try{
   if(useIncremental.current){
    const upserts:Thread[]=[];const deletes:string[]=[];const revs:Record<string,number>={};
    for(const [id,str] of nextMap){
     if(savedMap.current.get(id)!==str){upserts.push(JSON.parse(str));if(owns(threadRevs.current,id))revs[id]=threadRevs.current[id]}
    }
    for(const id of savedMap.current.keys()){
     if(!nextMap.has(id)){deletes.push(id);if(owns(threadRevs.current,id))revs[id]=threadRevs.current[id]}
    }
    if(upserts.length||deletes.length){
     const result=await api("threads/sync",{upserts,deletes,threadRevs:revs});
     revision.current=result.revision;
     if(result.threadRevs&&typeof result.threadRevs==="object"){
      for(const [id,rev] of Object.entries(result.threadRevs)){if(typeof rev==="number")threadRevs.current[id]=rev}
     }
     for(const id of deletes)delete threadRevs.current[id];
    }
   }else{
    const result=await api("threads",{revision:revision.current,threads:JSON.parse(body)});
    revision.current=result.revision;
   }
   savedMap.current=nextMap;saved.current=body;succeeded=true;setSyncStatus("已同步");
  }catch(e){blocked.current=true;setSyncStatus("未同步");setSyncError(e instanceof Error?e.message:"同步失败")}
  finally{saving.current=false;if(succeeded&&latest.current!==saved.current)setSyncTick(v=>v+1)}
 }
 async function cleanupAssets(){
  if(anyBusy||saving.current||latest.current!==saved.current){setNotice("请先完成对话同步再清理附件");return}
  if(!confirm("清理所有未被已保存对话或当前草稿引用的上传图片和文档？此操作不可撤销。"))return;
  const keepImages=new Set<string>(),keepFiles=new Set<string>();
  for(const d of Object.values(drafts)){for(const x of d.attachments)keepImages.add(x);for(const f of d.files)keepFiles.add(f.id)}
  try{
   const res=await api("assets/cleanup",{keepImages:Array.from(keepImages),keepFiles:Array.from(keepFiles)});
   setNotice(`已清理 ${res.deletedImages||0} 张图片、${res.deletedFiles||0} 份文档`);
  }catch(e){setNotice(e instanceof Error?e.message:"清理失败")}
 }
 useEffect(()=>{
  if(anyBusy||blocked.current||saving.current||latest.current===saved.current)return;
  const timer=window.setTimeout(()=>void syncNow(),250);
  return ()=>window.clearTimeout(timer);
 },[threads,anyBusy,syncTick]);
 useEffect(()=>{
  if(!anyBusy)return;
  void syncNow();
  const timer=window.setInterval(()=>void syncNow(),3000);
  return ()=>window.clearInterval(timer);
 },[anyBusy]);
 useEffect(()=>{
  const unload=(e:BeforeUnloadEvent)=>{if(jobs.current.size||latest.current!==saved.current){e.preventDefault();e.returnValue=""}};
  window.addEventListener("beforeunload",unload);
  return ()=>window.removeEventListener("beforeunload",unload);
 },[]);
 function retrySync(){blocked.current=false;setSyncError("");setSyncTick(v=>v+1)}
 async function changePassword(e:React.FormEvent){
  e.preventDefault();if(passwordBusy||anyBusy||saving.current||latest.current!==saved.current){setPasswordError("请先完成对话同步");return}
  if(newPassword!==confirmPassword){setPasswordError("两次输入的新密码不一致");return}
  setPasswordBusy(true);setPasswordError("");try{await api("account/password",{current:currentPassword,password:newPassword},15000);window.location.reload()}catch(e){setPasswordError(e instanceof Error?e.message:"修改密码失败")}finally{setPasswordBusy(false)}
 }
 useEffect(()=>{const lock=()=>{if(document.hidden)lockVault()};document.addEventListener("visibilitychange",lock);return()=>{document.removeEventListener("visibilitychange",lock);lockVault()}},[user.id]);
 async function logout(){
  if(anyBusy||saving.current||latest.current!==saved.current){setNotice("还有未同步的对话，请先同步或导出");return}
  try{lockVault();await api("logout",{});window.location.reload()}catch(e){setNotice(e instanceof Error?e.message:"退出失败")}
 }
 useEffect(()=>{setAddOpen(false);setImageMode(false);setMore(null);setEdit(null);composing.current=false},[active]);
 useLayoutEffect(()=>{
  const n=textarea.current,line=n?.closest(".compose-line");if(!n||!line)return;
  let width=-1;
  function measure(){
   if(!n||!line)return;
   const wasExpanded=line.classList.contains("expanded"),scrollTop=n.scrollTop;
   // Always measure at the compact width, not the width produced by the previous decision.
   line.classList.remove("expanded");n.style.height="auto";
   const expand=n.value.includes("\n")||n.scrollHeight>54;
   line.classList.toggle("expanded",expand);
   n.style.height="auto";n.style.height=Math.min(n.scrollHeight,176)+"px";
   n.scrollTop=scrollTop;
   // Restore React's current class until its synchronous layout-state update.
   line.classList.toggle("expanded",wasExpanded);
   setExpandedComposer(old=>old===expand?old:expand);
  }
  measure();
  const resize=()=>{const next=line.getBoundingClientRect().width;if(next!==width){width=next;measure()}};
  width=line.getBoundingClientRect().width;
  const observer=typeof ResizeObserver==="function"?new ResizeObserver(resize):null;
  observer?.observe(line);window.addEventListener("resize",resize);
  return()=>{observer?.disconnect();window.removeEventListener("resize",resize)};
 },[input,active,expandedComposer,busy,speechAvailable]);
 useEffect(()=>{if(!addOpen)return;const close=(e:PointerEvent)=>{if(e.target instanceof Element&&!e.target.closest(".may-add-menu,.may-add"))setAddOpen(false)};document.addEventListener("pointerdown",close,true);return()=>document.removeEventListener("pointerdown",close,true)},[addOpen]);
 const mutate=(id:string,fn:(t:Thread)=>Thread)=>setThreads(prev=>prev.map(t=>t.id===id?fn(t):t));
 const patch=(tid:string,mid:string,fn:(m:Message)=>Message)=>mutate(tid,t=>({...t,messages:t.messages.map(m=>m.id===mid?fn(m):m)}));
 function fresh(){if(uploading||listening)return;setShowArchived(false);const t=empty();setThreads(p=>[t,...p.filter(x=>x.messages.length||drafts[x.id])]);setActive(t.id);setDrawer(false);setNotice("");}
 function renameThread(){if(!rename||!rename.title.trim())return;mutate(rename.id,t=>({...t,title:rename.title.trim().slice(0,100)}));setRename(null)}
 function archiveThread(id:string){const t=threads.find(x=>x.id===id);if(!t||jobs.current.has(id))return;mutate(id,x=>({...x,archived:!x.archived,pinned:x.archived?x.pinned:false}));setHistoryAction(null);setNotice(t.archived?"已取消归档":"已归档")}
 function remove(id:string){if(jobs.current.has(id)||uploading||listening||!confirm("删除这段对话？此操作不可撤销。"))return;setDrafts(p=>{const n={...p};delete n[id];return n});const next=threads.filter(t=>t.id!==id);if(!next.length)next.push(empty());setThreads(next);if(active===id)setActive(next[0].id)}
 async function generate(tid:string,history:Message[],newThread?:Thread,previous?:Message,resume?:{token?:string;taskId?:string;mid:string},background?:boolean){
  if(!resume&&history.some(m=>m.role==="user"&&sensitive(m.content))){setNotice("对话中可能有私密信息，请新建对话并使用私密便签");return}
  if(!canGenerate(tid))return;
  if(!previous&&history.at(-1)?.role==="user"&&!history.at(-1)?.sentAt)history=history.map((m,i)=>i===history.length-1?{...m,sentAt:Date.now()}:m);
  const mid=uid(),ctrl=new AbortController();jobs.current.set(tid,ctrl);
  let processingMs=0,processingSince:number|undefined=Date.now(),monotonicStart:number|undefined=performance.now();
  const setStatus=(text:string)=>setRunning(p=>owns(p,tid)?{...p,[tid]:text}:p);
  function startProcessing(text:string){if(monotonicStart===undefined){monotonicStart=performance.now();processingSince=Date.now();patch(tid,mid,m=>({...m,processingMs,processingSince}))}setStatus(text)}
  function stopProcessing(){if(monotonicStart===undefined)return;if(monotonicStart!==undefined){processingMs+=Math.max(0,performance.now()-monotonicStart);monotonicStart=undefined;processingSince=undefined;patch(tid,mid,m=>({...m,processingMs:Math.round(processingMs),processingSince:undefined}))}setStatus("")}
  setRunning(p=>({...p,[tid]:"正在连接"}));setNotice("");followLatest();
  const old=previous?allVersions(previous).slice(-4):[];
  const variant=old.length?{versions:old,version:old.length}:{};
  const update=(t:Thread):Thread=>({...t,title:t.title==="新对话"?(history.find(m=>m.role==="user")?.content.trim().slice(0,30)||"图片对话"):t.title,updated:Date.now(),messages:[...history,{id:mid,role:"assistant",content:"",processingMs:0,processingSince,...variant}]});
  if(newThread){setThreads(p=>[update(newThread),...p.filter(t=>t.messages.length||drafts[t.id])]);setActive(tid)}
  else mutate(tid,update);
  try{
   const response=await fetch(apiUrl("chat"),{method:"POST",headers:{"Content-Type":"application/json","X-May-Request":"1","X-May-Account":user.id},body:JSON.stringify({thread_id:tid,message_id:mid,resume,...(background?{background:true}:{}),memory:useMemory,interactive:resume?false:interactive,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,messages:(resume?[...history,{id:uid(),role:"user" as const,content:"根据实际审批结果继续完成原始请求。"}]:history).filter(m=>!m.error&&(m.content||m.images?.length||m.files?.length||m.components?.length)).map(({role,content,images,components,files,refs})=>({role,refs,content:content+(components?.length?"\n[此前展示的交互内容："+components.map(c=>c.title).join("；")+"]":""),images,files:files?.map(f=>f.id)}))}),signal:ctrl.signal});
   if(!response.ok){const j=await response.json().catch(()=>({}));throw Error(j.error||"请求失败 "+response.status)}
   if(!response.body)throw Error("浏览器不支持流式响应");
   if(!(response.headers.get("content-type")||"").includes("application/x-ndjson"))throw Error("聊天接口响应格式异常，请检查反向代理及后端版本");
   const reader=response.body.getReader(),decoder=new TextDecoder();
   let buffer="",done=false,reply="",painted="",frame:number|undefined,componentsReceived=0;
   const proposed:PendingConfirmation[]=[];
   function flush(){if(frame!==undefined){window.clearTimeout(frame);frame=undefined}if(painted!==reply){painted=reply;const content=reply;patch(tid,mid,m=>({...m,content}))}}
   function schedule(){if(frame===undefined)frame=window.setTimeout(flush,40)}
   function receive(line:string){
    if(!line.trim())return;
    let e:any;try{e=JSON.parse(line)}catch{throw Error("响应格式错误：服务没有返回有效的流式 JSON")}
    if(!e||typeof e!=="object"||typeof e.type!=="string")throw Error("响应事件格式错误");
    if(e.type==="delta"&&typeof e.text==="string"){if(e.text.trim())stopProcessing();const first=!reply;reply+=e.text;if(first)flush();else schedule()}
    else if(e.type==="status"&&typeof e.text==="string"){startProcessing(e.text);patch(tid,mid,m=>({...m,steps:[...new Set([...(m.steps||[]),e.text.slice(0,150)])].slice(0,16)}))}
    else if(e.type==="sources")patch(tid,mid,m=>({...m,sources:e.items}));
    else if(e.type==="component"&&e.item&&typeof e.item==="object"){componentsReceived++;patch(tid,mid,m=>({...m,components:[...(m.components||[]),e.item]}))}
    else if(e.type==="confirmation_required"&&typeof e.item?.token==="string"&&typeof e.item?.label==="string"&&typeof e.item?.preview==="string"){componentsReceived++;proposed.push({...e.item,tid,mid})}
    else if(e.type==="system_action"&&e.item&&typeof e.item.label==="string"&&["mio","record","watch","work","memory","task"].includes(e.item.target)){componentsReceived++;patch(tid,mid,m=>({...m,systemActions:[...(m.systemActions||[]),e.item].slice(0,6)}));setMioChange(n=>n+1);if(e.item.target==="mio"&&e.item.stream==="discover")setMioFocusChange(n=>n+1);if(e.item.target==="record")setRecordChange(n=>n+1)}
    else if(e.type==="memo_saved"&&e.item&&typeof e.item.id==="string"){componentsReceived++;patch(tid,mid,m=>({...m,memoSaved:e.item}));setRecordChange(n=>n+1)}
    else if(e.type==="context")patch(tid,mid,m=>({...m,contextInfo:"较早 "+e.omitted+" 条消息已压缩，保留 "+e.excerpts+" 段相关摘录"}));
    else if(e.type==="files")patch(tid,mid,m=>({...m,fileInfo:"已读取 "+e.count+" 个文件"+(e.partial?"的部分摘录":"")}));
    else if(e.type==="memory")patch(tid,mid,m=>({...m,memoryCount:e.count}));
    else if(e.type==="warning")patch(tid,mid,m=>({...m,warning:e.text}));
    else if(e.type==="transport"&&e.mode==="json")startProcessing("正在处理");
    else if(e.type==="delegated"&&typeof e.text==="string"){stopProcessing();componentsReceived++;reply=e.text;flush()}
    else if(e.type==="error")throw Error(e.text);
    else if(e.type==="done"){stopProcessing();done=true}
   }
   try{
    while(!done){const next=await reader.read();if(next.done)break;buffer+=decoder.decode(next.value,{stream:true});let i:number;while(!done&&(i=buffer.indexOf("\n"))>=0){receive(buffer.slice(0,i));buffer=buffer.slice(i+1)}}
    if(!done){buffer+=decoder.decode();if(buffer.trim())receive(buffer);}
    if(!done)throw Error("连接提前结束，已保留收到的内容");
    if(!reply.trim()&&!componentsReceived)throw Error("模型没有返回正文，请重试");
    if(proposed.length)setConfirmations(p=>[...p,...proposed.filter(x=>!p.some(y=>y.token===x.token))]);
   }finally{flush();await reader.cancel().catch(()=>{});reader.releaseLock()}
  }catch(e){
   if(ctrl.signal.aborted)patch(tid,mid,m=>({...m,stopped:true}));
   else patch(tid,mid,m=>({...m,error:(e instanceof Error?e.message:"连接中断，已保留收到的内容").slice(0,300)}));
  }finally{stopProcessing();if(jobs.current.get(tid)===ctrl){jobs.current.delete(tid);setRunning(p=>{const n={...p};delete n[tid];return n})}}
 }
 async function recordSeed(item:RecordProposal):Promise<RecordSeed>{
  const x=item.record;
  if(item.action==="create")return {kind:x.kind,title:x.title||"",body:x.body||"",date:x.date||"",time:x.time||"",end_time:x.end_time||"",done:x.done??false,origin:"对话"};
  const data=await api("records",undefined,12000);
  const current=Array.isArray(data.items)?data.items.find((v:any)=>v.id===x.id):null;
  if(!current||current.revision!==x.revision||current.kind!==x.kind)throw Error("原记录已改变或不存在，请重新让 May 查询");
  return {...current,...x,origin:current.origin};
 }
 async function openRecord(item:RecordProposal,operation:string){
  const seed=await recordSeed(item);setRecords({seed,operation,returnAfterSave:true});
 }
 async function saveRecord(item:RecordProposal,operation:string){
  if((await api("records/receipt",{token:operation})).saved)return;
  const seed=await recordSeed(item);
  if(!confirm((item.action==="create"?"确认新建":"确认修改")+"记录？\n"+seed.title))return;
  await api("records/save",{...seed,operation});setRecordChange(n=>n+1);setNotice("已保存到 Memo");
 }
 function askFromModule(body:string,source:"MIO"|"Memo",ref?:ContextRef){
  if(!model||jobs.current.size>=2||uploading||listening){setNotice("May 暂不可用，请稍后再试");return false}
  if(threads.filter(t=>t.messages.length).length>=200){setNotice("对话已达上限，请先清理历史");return false}
  const previous=ref?threads.find(t=>!t.messages.length&&drafts[t.id]?.refs?.some(x=>x.kind===ref.kind&&x.id===ref.id)):undefined;
  const t=previous||empty();setMio(false);setRecords(null);setMioReturn({tid:t.id,source,recordId:ref?.kind==="record"?ref.id:undefined});setImageMode(false);
  if(!previous){setThreads(p=>[t,...p.filter(x=>x.messages.length||drafts[x.id])]);setDrafts(p=>({...p,[t.id]:{input:body,attachments:[],files:[],refs:ref?[ref]:[]}}))}
  setActive(t.id);setNotice("");setDrawer(false);requestAnimationFrame(()=>textarea.current?.focus());return true;
 }
 async function saveArticle(item:import("./mio").MioItem){
  if(!item.key)throw Error("资讯编号缺失，请刷新信息流");
  const saved=await api("mio/save",{key:item.key});setRecordChange(n=>n+1);return saved;
 }
 async function saveMemory(body:string){const state=await api("memory");if(!state.enabled)throw Error("请先在设置中开启跨对话记忆");if(!confirm("确认写入记忆？\n"+body))throw Error("已取消");await api("memory",{action:"save",body})}
 async function generateImage(){
  if(!thread||!imageAvailable||busy||uploading||!input.trim()||jobs.current.size>=2)return;
  if(attachments.length||files.length||refs.length){setNotice("当前图片生成只支持文字，请移除附件或资料引用");return}
  const prompt=input.trim();if(prompt.length>2000){setNotice("图片描述最多 2000 字");return}
  const tid=thread.id,mid=uid(),ctrl=new AbortController();jobs.current.set(tid,ctrl);setRunning(p=>({...p,[tid]:"正在生成图片"}));
  setInput("");setImageMode(false);setAddOpen(false);setNotice("");followLatest();
  mutate(tid,t=>({...t,title:t.title==="新对话"?prompt.slice(0,30):t.title,updated:Date.now(),messages:[...t.messages,{id:uid(),role:"user",sentAt:Date.now(),content:"生成图片："+prompt},{id:mid,role:"assistant",content:"",imageTask:true}]}));
  try{const response=await fetch(apiUrl("image-generate"),{method:"POST",headers:{"Content-Type":"application/json","X-May-Request":"1","X-May-Account":user.id},body:JSON.stringify({prompt}),signal:ctrl.signal});const result=await response.json();if(!response.ok)throw Error(result.error||"图片生成失败");patch(tid,mid,m=>({...m,content:"图片已生成。",generatedImages:[result.id]}))}
  catch(e){patch(tid,mid,m=>({...m,content:ctrl.signal.aborted?"已停止等待图片；上游请求可能仍在计费。":"",error:ctrl.signal.aborted?undefined:e instanceof Error?e.message:"图片生成失败",stopped:ctrl.signal.aborted}))}
  finally{if(jobs.current.get(tid)===ctrl){jobs.current.delete(tid);setRunning(p=>{const n={...p};delete n[tid];return n})}}
 }
 function send(){
  if(composing.current)return;
  const capture=noteRequest(input);
  if(capture){
   if(attachments.length||files.length||refs.length){setNotice("请先移除附件或资料引用，再打开本机便签");return}
   setAddOpen(false);setInput("");setNoteSheet(capture);return
  }
  if(imageMode){void generateImage();return}
  const q=input;if((!q.trim()&&!attachments.length&&!files.length)||busy||uploading||!model||!thread||!canGenerate(thread.id))return;
  if((attachments.length||messages.some(m=>m.images?.length))&&!currentModel?.vision){setNotice("当前服务不支持图片，请开启纯文本对话");return}
  const history=messages.filter(m=>!(m.role==="assistant"&&!m.content));
  const id=uid(),origin=q.trim()&&!motionReduced()?textarea.current?.getBoundingClientRect():undefined;
  setInput("");setAttachments([]);setFiles([]);setRefs([]);setAddOpen(false);followLatest();void generate(thread.id,[...history,{id,role:"user",content:q||(!attachments.length&&files.length?"请阅读所附文件。":""),images:attachments.length?attachments:undefined,files:files.length?files:undefined,refs:refs.length?refs:undefined}]);
  if(origin)requestAnimationFrame(()=>{const bubble=Array.from(document.querySelectorAll<HTMLElement>(".message.user")).find(el=>el.dataset.messageId===id)?.querySelector<HTMLElement>(".user-bubble");if(!bubble)return;const viewport=bubble.closest(".conversation");if(viewport)viewport.scrollTop=viewport.scrollHeight;animateFromRect(bubble,origin,260)});
 }
 function submitComponent(index:number,value:string){
  if(busy||uploading||!thread||!model||index!==messages.length-1||!value.trim())return;
  if(input.trim()||attachments.length||files.length){setNotice("请先发送或清空输入框里的草稿，再提交组件");return}
  if(messages.some(m=>m.images?.length)&&!currentModel?.vision){setNotice("当前服务不支持图片");return}
  generate(thread.id,[...messages,{id:uid(),role:"user",content:value}]);
 }
 function versionOf(m:Message):ReplyVersion{const {content,sources,error,stopped,components,contextInfo,memoryCount,warning,fileInfo,steps}=m;return {content,sources,error,stopped,components,contextInfo,memoryCount,warning,fileInfo,steps}}
 function allVersions(m:Message):ReplyVersion[]{const list=[...(m.versions||[])];list.splice(m.version??list.length,0,versionOf(m));return list}
 function switchVersion(m:Message,delta:number){
  if(busy||!m.versions?.length||!thread)return;
  const list=allVersions(m),next=(m.version??list.length-1)+delta;
  if(next<0||next>=list.length)return;
  const value=list.splice(next,1)[0];
  const selected:Message={id:m.id,role:"assistant",...value,versions:list,version:next};
  const index=messages.findIndex(x=>x.id===m.id);
  if(index!==messages.length-1){if(threads.filter(t=>t.messages.length).length>=200||!confirm("更改早期回复版本将创建分支，保留后续原对话。继续？"))return;const t:Thread={id:uid(),title:"分支 · "+thread.title.slice(0,80),parent:thread.id,updated:Date.now(),messages:[...messages.slice(0,index),selected].map(x=>({...x,id:uid()}))};setThreads(p=>[t,...p]);setActive(t.id)}else patch(thread.id,m.id,()=>selected);
 }
 function continueReply(index:number){
  if(busy||uploading||!thread||!canGenerate(thread.id)||index!==messages.length-1)return;
  const partial=messages[index];if(partial.role!=="assistant"||!partial.content.trim()||partial.imageTask)return;
  const h=messages.slice(0,index+1).map((m,i)=>i===index?{...m,error:undefined}:m);
  void generate(thread.id,[...h,{id:uid(),role:"user",content:"请从上一条未完成的回答断点继续写，不要重复已输出的内容，不要重新执行任何工具，不要保存或记录任何数据。"}]);
 }
 function retry(index:number){
  if(busy||!thread||!canGenerate(thread.id))return;
  const h=messages.slice(0,index);if(h[h.length-1]?.role!=="user")return;
  if(index===messages.length-1)generate(thread.id,h,undefined,messages[index]);
  else {
   if(threads.filter(t=>t.messages.length).length>=200)return;
   const t:Thread={id:uid(),title:"分支 · "+thread.title.slice(0,80),parent:thread.id,updated:Date.now(),messages:[]};
   generate(t.id,h.map(m=>({...m,id:uid()})),t,messages[index]);
  }
 }
 function branch(index:number){
  if(busy||uploading||!thread)return;
  if(threads.filter(t=>t.messages.length).length>=200){setNotice("已达到 200 个对话上限");return}
  const t:Thread={id:uid(),title:"分支 · "+thread.title.slice(0,80),parent:thread.id,updated:Date.now(),messages:messages.slice(0,index+1).map(m=>({...m,id:uid()}))};
  setThreads(p=>[t,...p.filter(x=>x.messages.length||drafts[x.id])]);setActive(t.id);setNotice("已创建分支，原对话保留");
 }
 function submitEdit(){
  if(!edit||!thread||busy||uploading||!model||jobs.current.size>=2)return;
  const original=messages[edit.index];if(original?.role!=="user")return;
  if(sensitive(edit.text)){setNotice("疑似私密信息，请使用私密便签");return}
  const q=edit.text;if(!q.trim()&&!original.images?.length&&!original.files?.length)return;
  if(threads.filter(t=>t.messages.length).length>=200){setNotice("已达到 200 个对话上限");return}
  const t:Thread={id:uid(),title:"编辑 · "+(q.slice(0,30)||"图片对话"),parent:thread.id,updated:Date.now(),messages:[]};
  const history=[...messages.slice(0,edit.index).map(m=>({...m,id:uid()})),{...original,id:uid(),content:q}];
  setEdit(null);generate(t.id,history,t);
 }
 async function copy(value:string){try{await navigator.clipboard.writeText(value);setNotice("已复制");window.setTimeout(()=>setNotice(n=>n==="已复制"?"":n),1800)}catch{setNotice("复制失败，请手动选择文本")}}
 const activeTab:Destination=records?"records":mio?"mio":"chat";
 const otherOverlay=!!(settings||watchOpen||workspace||library||assetSearch||noteSheet||themeOpen||edit||more!==null||historyAction||rename||sourceDetail||preview);
 const inlineApproval=approvalVisible&&!otherOverlay&&activeTab==="chat"&&!/删除|清空/.test(confirmations[0].label);
 const modalApproval=approvalVisible&&!inlineApproval;
 const anyModal=otherOverlay||modalApproval;
 const hideGlobalHub=anyModal||drawer||(activeTab==="records"&&memoOverlay.hideHub)||(activeTab==="mio"&&mioOverlay.hideHub);
 const swipeBlocked=anyModal||drawer||addOpen||(activeTab==="records"&&memoOverlay.blockSwipe)||(activeTab==="mio"&&mioOverlay.blockSwipe);
 const swipeRef=useRef<{x:number;y:number;t:number;locked:"x"|"y"|null}|null>(null);
 const tabOrder:readonly Destination[]=["records","chat","mio"];
 function onSwipeStart(e:React.TouchEvent){
  if(swipeBlocked||e.touches.length!==1){swipeRef.current=null;return}
  const touch=e.touches[0],target=e.target instanceof Element?e.target:null;
  if(touch.clientX<18||touch.clientX>window.innerWidth-18){swipeRef.current=null;return}
  if(target?.closest("input,textarea,select,[contenteditable='true'],pre,code,.memo-tag-filter,.mio-board-switch,.record-calendar,.composer,.may-add-menu,.modal-backdrop,.action-sheet,.sidebar")){swipeRef.current=null;return}
  swipeRef.current={x:touch.clientX,y:touch.clientY,t:Date.now(),locked:null};
 }
 function onSwipeMove(e:React.TouchEvent){
  const s=swipeRef.current;if(!s||e.touches.length!==1)return;
  const dx=e.touches[0].clientX-s.x,dy=e.touches[0].clientY-s.y;
  if(!s.locked&&(Math.abs(dx)>10||Math.abs(dy)>10)){
   s.locked=Math.abs(dx)>Math.abs(dy)*1.4?"x":"y";
  }
 }
 function onSwipeEnd(e:React.TouchEvent){
  const s=swipeRef.current;swipeRef.current=null;
  if(!s||s.locked!=="x"||swipeBlocked||!e.changedTouches.length)return;
  const dx=e.changedTouches[0].clientX-s.x,dt=Math.max(1,Date.now()-s.t);
  const vel=Math.abs(dx)/dt;
  if(Math.abs(dx)<60&&!(vel>0.45&&Math.abs(dx)>32))return;
  const idx=tabOrder.indexOf(activeTab);
  const next=dx<0?tabOrder[idx+1]:tabOrder[idx-1];
  if(!next)return;
  const source=document.querySelector<HTMLElement>(".primary-nav .current .primary-nav-indicator");
  const nextLabel=next==="records"?"Memo":next==="chat"?"May":"MIO";
  sharedMotion(()=>navigate(next),[{name:"may-nav",from:()=>source,to:()=>motionNode(`.primary-nav button[aria-label="${nextLabel}"][aria-current="page"] .primary-nav-indicator`)}]);
 }
 return <div className="app" onTouchStart={onSwipeStart} onTouchMove={onSwipeMove} onTouchEnd={onSwipeEnd} onTouchCancel={()=>{swipeRef.current=null}}>
  {noteSheet&&<NoteSheet owner={user.id} api={api} request={noteSheet} close={closeNoteSheet} openNote={(id,title)=>{setNoteSheet(null);void openHit({kind:"record",id,title,excerpt:""}).catch(()=>setNotice("读取笔记失败"))}}/>}
  {drawer&&<button className="scrim" aria-label="关闭历史" onClick={()=>moveDrawer(false)}/>}
  <aside id="may-sidebar" className={"sidebar "+(drawer?"open":"")}>
   <div className="sidehead"><div className="product-brand"><MayMark size={27}/><b>May</b><span className="product-caption">智能助手</span></div><button className="icon mobile-only" aria-label="关闭" onClick={()=>moveDrawer(false)}><X size={21}/></button></div>
   <button className="new" onClick={fresh} disabled={uploading||listening}><SquarePen size={19}/>新对话</button>
   <button className="side-asset" onClick={()=>{setDrawer(false);setAssetSearch(true)}}><Search size={20}/>搜索</button>
   <div className="section-label history-heading"><span>{showArchived?"已归档":"历史对话"}</span><button className="text-link" type="button" onClick={()=>setShowArchived(v=>!v)}>{showArchived?"返回历史":"归档"}</button></div>
   <div className="history">{historyGroups(threads.filter(t=>(t.messages.length||owns(drafts,t.id))&&!!t.archived===showArchived)).map(group=><section className="history-group" key={group.label}><div className="history-group-label">{group.label}</div>{group.items.map(t=><div key={t.id} className={"history-row "+(t.id===active?"selected":"")}><button className="history-title" disabled={uploading||listening} onClick={()=>{setActive(t.id);setDrawer(false);setNotice("")}}><span>{t.title}</span>{owns(running,t.id)&&<span className="running-dot" aria-label="正在生成"/>}</button>{t.pinned&&<Pin size={13} className="pinned-indicator"/>}<button className="icon history-more" aria-label={"对话操作 "+t.title} onClick={()=>setHistoryAction(t.id)}><MoreHorizontal size={19}/></button></div>)}</section>)}</div>
  </aside>
  <main inert={activeTab!=="chat"} aria-hidden={activeTab!=="chat"}>
   <header className="may-home-header"><button type="button" className="mobile-only may-brand-menu" aria-label="历史对话" aria-expanded={drawer} aria-controls="may-sidebar" onClick={()=>moveDrawer(true)}><span className="product-brand"><MayMark key={active} size={24} motion="draw"/><b>May</b><span className="product-caption">智能助手</span></span><ChevronRight className="may-menu-glyph" size={16} aria-hidden="true"/></button><span className="desktop-thread-title" title={thread?.title}>{messages.length?thread?.title||"新对话":"May"}</span><div className="watch-header-actions"><button className="icon" aria-label="新对话" onClick={fresh} disabled={uploading||listening}><SquarePen size={22}/></button></div></header>
   <div className="conversation" ref={scroll} onScroll={onScroll}>
    {!messages.length?<div ref={scrollContent} className="welcome feed-reveal" key={active}><MayMark size={38} motion="draw"/><h1>{(()=>{const h=new Date().getHours();return h<6?"夜深了":h<12?"早上好":h<18?"下午好":"晚上好"})()}</h1>{configError?<p role="alert">{configError}</p>:ready&&!model?<p>服务暂未配置，请联系管理员。</p>:(()=>{const hasNow=!!((brief&&(brief.plans.length||brief.latestDiary||brief.signals.length))||attentionReports.length||memoryCandidates.length);const nowDay=`${new Date().getMonth()+1}月${new Date().getDate()}日`;return hasNow?<div className="may-now-brief" aria-label="此刻">{(attentionReports.length>0||memoryCandidates.length>0)&&<section className="may-now-section"><div className="may-now-label"><span>需要你</span><span>{nowDay}</span></div>{attentionReports.slice(0,2).map(r=><div className="may-now-row" key={r.taskId}><button type="button" className="may-now-link" onClick={()=>void openReport(r)}><span>后台汇报 · {r.title.slice(0,24)||"任务完成"}</span><span className="may-now-meta">查看</span></button></div>)}{memoryCandidates.slice(0,2).map(c=><div className="may-now-row" key={c.id}><span className="may-now-link"><span>记住：{c.body}</span></span><span className="may-now-actions"><button type="button" className="text-link" onClick={()=>void resolveCandidate(c.id,"accept")}>记住</button><button type="button" className="text-link" onClick={()=>void resolveCandidate(c.id,"dismiss")}>忽略</button></span></div>)}</section>}{!!brief?.plans.length&&<section className="may-now-section"><div className="may-now-label"><span>接下来</span><span>{attentionReports.length||memoryCandidates.length?"":nowDay}</span></div>{brief.plans.map(p=><div className="may-now-row" key={p.id}>{p.kind==="task"?<button type="button" className="may-now-check" aria-label={"完成 "+p.title} title={p.repeat&&p.date>localToday()?"未到计划日期":briefWorking===p.id?"正在完成":"完成计划"} disabled={!!briefWorking||!!(p.repeat&&p.date>localToday())} aria-busy={briefWorking===p.id} onClick={()=>void completeBriefPlan(p)}/>:<span className="may-now-event" title="日程" aria-label="日程"><CalendarDays size={16}/></span>}<button type="button" className="may-now-link" onClick={()=>void openHit({kind:"record",id:p.id,title:p.title,excerpt:""}).catch(()=>navigate("records"))}><span>{p.title}</span>{p.date&&<span className="may-now-meta">{p.repeat&&p.date>localToday()?"未到期 · ":""}{p.date.slice(5)}</span>}</button></div>)}</section>}{brief?.latestDiary&&<section className="may-now-section"><div className="may-now-label"><span>最近日记</span><span className="may-now-meta">{brief.latestDiary.date.slice(5)}</span></div><div className="may-now-row"><button type="button" className="may-now-link" onClick={()=>void openHit({kind:"record",id:brief.latestDiary!.id,title:brief.latestDiary!.title,excerpt:""}).catch(()=>navigate("records"))}><span>{brief.latestDiary.title}{brief.latestDiary.author&&<span className="may-now-author">{brief.latestDiary.author}</span>}</span></button></div></section>}{!!brief?.signals.length&&<section className="may-now-section"><div className="may-now-label"><span>值得一看</span></div>{brief.signals.map((s,i)=><div className="may-now-row" key={s.key||i}><button type="button" className="may-now-link" disabled={!!signalWorking} aria-busy={signalWorking===s.key} onClick={()=>void openBriefSignal(s)}><span>{s.title}</span><span className="may-now-meta">{signalWorking===s.key?"正在打开…":s.source}</span></button>{signalError?.key===s.key&&<div className="may-now-signal-error" role="alert">{signalError.message}<button type="button" className="text-link" onClick={()=>{setSignalError(null);navigate("mio")}}>查看信息流</button>{/^https?:\/\//i.test(s.sourceUrl)&&<a href={s.sourceUrl} target="_blank" rel="noopener noreferrer">打开原文</a>}</div>}</div>)}</section>}</div>:<><p>{nowDay}</p>{!!starters.length&&<div className="welcome-starters">{starters.map((s,i)=><button key={i} type="button" className="welcome-starter" onClick={()=>{setInput(s);requestAnimationFrame(()=>textarea.current?.focus())}}>{s}</button>)}</div>}</>})()}</div>:<div ref={scrollContent} className="messages">{messages.map((m,i)=><MessageBoundary key={active+":"+m.id+":"+(m.version??0)} message={m} retry={()=>retry(i)} canRetry={m.role==="assistant"&&!busy&&model&&!m.imageTask}><MessageContent render={()=><article data-message-id={m.id} className={"message "+m.role+(busy&&i===messages.length-1?" generating":"")}>
      {m.role==="user"?<div className="user-message">{!!m.images?.length&&<div className="message-images">{m.images.map(id=><a key={id} href={apiUrl("images/"+id)} target="_blank" rel="noopener noreferrer"><img src={apiUrl("images/"+id)} alt="用户上传的图片" loading="lazy"/></a>)}</div>}{!!m.files?.length&&<div className="message-files">{m.files.map(f=><FileCard key={f.id} file={f} open={()=>void openFile(f)}/>)}</div>}{m.refs?.length?<div className="context-links">{m.refs.map(ref=><span key={ref.kind+ref.id}><FileText size={15}/>{ref.kind==="record"?"Memo":"MIO"} · {ref.title}</span>)}</div>:null}{m.content&&<div className="user-bubble" dir="auto">{m.content}</div>}<div className="actions user-actions"><button className="icon user-edit" aria-label="编辑消息并创建分支" disabled={busy||uploading} onClick={()=>setEdit({index:i,text:m.content})}><Pencil size={16}/></button><button className="icon" aria-label="更多消息操作" disabled={busy||uploading} onClick={()=>setMore(i)}><MoreHorizontal size={19}/></button></div></div>:<><AssistantHeading message={m} generating={busy&&i===messages.length-1} status={busy&&i===messages.length-1?status:""} onBackground={busy&&i===messages.length-1&&!m.imageTask?()=>{const prior=messages.slice(0,i);if(!prior.some(x=>x.role==="user"))return;jobs.current.get(active)?.abort();window.setTimeout(()=>void generate(active,prior,undefined,undefined,undefined,true),60)}:undefined}/><div className="markdown"><RichText text={m.content} onOpenCode={openCode} sources={m.sources} onCitation={setSourceDetail}/>{!!m.generatedImages?.length&&<div className="generated-images">{m.generatedImages.map(id=><div key={id}><a href={apiUrl("images/"+id)} target="_blank" rel="noopener noreferrer"><img src={apiUrl("images/"+id)} alt="May 生成的图片" loading="lazy"/></a><button className="text-link" onClick={()=>{const link=document.createElement("a");link.href=apiUrl("images/"+id);link.download="may-image.jpg";link.click()}}>保存图片</button>{config.vision&&<button className="text-link" disabled={busy||uploading||attachments.length>=4} onClick={()=>setAttachments(p=>p.includes(id)?p:[...p,id])}>用于对话</button>}</div>)}</div>}</div>
      {m.systemActions?.map((a,i)=><div className="memo-saved-inline" key={i}>{a.target==="mio"?<Globe size={15}/>:a.target==="watch"?<Bell size={15}/>:a.target==="task"?<Clock size={15}/>:a.target==="memory"?<Brain size={15}/>:a.target==="work"?<FolderOpen size={15}/>:<FileText size={15}/>}<span>{a.label}</span><button className="text-link" onClick={()=>{if(a.target==="mio")navigate("mio");else if(a.target==="watch"||a.target==="task"){watchFromHub.current=false;setWatchOpen(true)}else if(a.target==="memory"){setSettingsPage("memory");setSettings(true)}else if(a.target==="work"){setWorkspace({})}else if(a.id&&!a.label.startsWith("已删除"))void openHit({kind:"record",id:a.id,title:a.label,excerpt:""}).catch(e=>setNotice(e.message));else navigate("records")}}>查看</button></div>)}
      {m.memoSaved&&<div className="memo-saved-inline"><FileText size={15}/><span>{m.memoSaved.created===false?"已在 Memo 中":"已保存到 Memo"} · {m.memoSaved.title}</span><button className="text-link" onClick={()=>void openHit({kind:"record",id:m.memoSaved!.id,title:m.memoSaved!.title,excerpt:""}).catch(e=>setNotice(e.message))}>查看</button>{m.memoSaved.created===false?null:<button className="text-link" disabled={busy} onClick={async()=>{try{if(!confirm("确认删除这条笔记？"))return;await api("records/delete",{id:m.memoSaved!.id,revision:m.memoSaved!.revision});patch(active,m.id,x=>{const {memoSaved,...rest}=x;return rest});setRecordChange(n=>n+1);setNotice("已撤销保存")}catch(e){setNotice(e instanceof Error?e.message:"撤销失败")}}}>撤销</button>}</div>}
      {!!m.components?.length&&<div className="gen-components">{m.components.map((item,k)=><ComponentView key={m.id+":"+(m.version??0)+":"+k} item={item} disabled={busy||uploading||(item.type!=="record"&&i!==messages.length-1)||!model} onSubmit={value=>submitComponent(i,value)} onOpenDocument={seed=>setWorkspace({seed})} onSaveMemory={saveMemory} onOpenRecord={v=>openRecord(v,"chat:"+m.id+":"+(m.version??0)+":"+k)} onSaveRecord={v=>saveRecord(v,"chat:"+m.id+":"+(m.version??0)+":"+k)} recordReceiptVersion={recordChange} onRecordReceipt={async()=>!!(await api("records/receipt",{token:"chat:"+m.id+":"+(m.version??0)+":"+k})).saved}/>)}</div>}
      {!!m.sources?.length&&<details className="sources"><summary>来源 · {m.sources.length}</summary>{m.sources.map(s=><a key={s.id} href={/^https?:\/\//i.test(s.url)?s.url:"#"} target="_blank" rel="noopener noreferrer">[{s.id}] {s.title}<small>{s.provider} {s.date}</small></a>)}</details>}
      {m.warning&&<p className="reply-warning" role="status">{m.warning}</p>}{m.error&&<div className="reply-error" role="alert"><span>{m.content?"回复未完整生成：":""}{m.error}</span>{!m.imageTask&&<button type="button" className="text-link" disabled={busy||!model} onClick={()=>retry(i)}>重试</button>}</div>}{m.stopped&&<small className="muted">已停止生成</small>}{!m.imageTask&&(m.stopped||m.error)&&!!m.content.trim()&&i===messages.length-1&&<button type="button" className="text-link" disabled={busy||!model} onClick={()=>continueReply(i)}>继续生成</button>}
      {!(busy&&i===messages.length-1)&&<div className="actions"><button className="icon" aria-label="复制回复" disabled={!m.content} onClick={()=>copy(m.content)}><Copy size={17}/></button><button className="icon" aria-label="更多回复操作" disabled={busy||uploading} onClick={()=>setMore(i)}><MoreHorizontal size={19}/></button>{!m.imageTask&&<button className="icon" aria-label="重新生成" disabled={busy} onClick={()=>retry(i)}><RotateCcw size={17}/></button>}{!!m.versions?.length&&<span className="version-switch"><button className="icon" aria-label="上一版" disabled={busy||m.version===0} onClick={()=>switchVersion(m,-1)}><ChevronLeft size={16}/></button><small>{(m.version??0)+1}/{m.versions.length+1}</small><button className="icon" aria-label="下一版" disabled={busy||m.version===m.versions.length} onClick={()=>switchVersion(m,1)}><ChevronRight size={16}/></button></span>}</div>}</>}
     </article>}/></MessageBoundary>)}</div>}
   </div>
   <div className="composer-wrap">{inlineApproval&&<section className="confirmation-inline feed-reveal" role="dialog" aria-label="确认操作"><div className="confirmation-inline-head"><div className="confirmation-inline-title"><b>{confirmations[0].label}</b>{(()=>{try{const d=JSON.parse(confirmations[0].preview);const s=d?.目标||d?.标题||d?.内容?.title||d?.内容?.body||d?.修改后||d?.操作||d?.事项||d?.信息流||"";return typeof s==="string"&&s.trim()?<span className="muted"> · {s.trim().slice(0,48)}</span>:null}catch{return null}})()}</div><div className="confirmation-inline-actions"><button type="button" className="text-link" disabled={confirming} onClick={()=>setApprovalDeferred(true)}>稍后处理</button><button type="button" className="text-link" disabled={confirming} onClick={()=>void resolveConfirmation(confirmations[0],"cancel")}>取消</button><button type="button" className="gen-submit" disabled={confirming} onClick={()=>void resolveConfirmation(confirmations[0],"confirm")}>{confirming?"处理中…":"确认"}</button></div></div><details className="confirmation-inline-details"><summary>查看详情</summary><div className="confirmation-scroll" key={confirmations[0].token}><ConfirmationPreview raw={confirmations[0].preview}/></div></details></section>}{approvalDeferred&&confirmations.length>0&&<button className="approval-return text-link" type="button" onClick={()=>setApprovalDeferred(false)}>{confirmations.length} 项操作待确认 · 查看</button>}{showBottom&&<div className="jump-wrap"><button className="jump-bottom" type="button" aria-label="跳到最新消息" onClick={toBottom}><ArrowDown size={19}/></button></div>}{syncError&&<div className="sync-warning" role="alert">{syncError} <button type="button" onClick={retrySync}>重试</button><button type="button" onClick={()=>{if(confirm("未同步记录将丢失，请先在设置中导出。确认重新加载？"))window.location.reload()}}>重新加载</button></div>}{notice&&<div role="status" className="notice">{notice}</div>}{voiceFeedback&&<div role="status" className="voice-feedback"><span>{voiceFeedback}</span><button type="button" className="icon" aria-label="关闭语音提示" onClick={()=>setVoiceFeedback("")}><X size={15}/></button></div>}<form className="composer" onSubmit={e=>{e.preventDefault();send()}}>{(()=>{const nr=noteRequest(input);return nr?<div className={"composer-vault-hint"+(nr.mode==="private"?" private":"")} role="status">{nr.mode==="private"?"🔒 仅本机加密处理，不发送给模型":nr.mode==="save"?"📒 将直接存入 Memo 记事":"🔎 本地检索 Memo 记事"}</div>:null})()}{!!refs.length&&<div className="context-draft" aria-label="待发送资料引用">{refs.map(ref=><div key={ref.kind+ref.id}><FileText size={15}/><span>{ref.kind==="record"?"Memo":"MIO"} · {ref.title}</span><button type="button" className="icon" aria-label="移除资料引用" onClick={()=>setRefs(refs.filter(x=>x.kind!==ref.kind||x.id!==ref.id))}><X size={15}/></button></div>)}</div>}{!!attachments.length&&<div className="attachment-tray">{attachments.map(id=><div key={id}><img src={apiUrl("images/"+id)} alt="待发送图片"/><button type="button" aria-label="移除图片" onClick={()=>setAttachments(p=>p.filter(x=>x!==id))}><X size={14}/></button></div>)}</div>}{!!files.length&&<div className="document-tray">{files.map(f=><FileCard key={f.id} file={f} open={()=>void openFile(f)} remove={()=>setFiles(p=>p.filter(x=>x.id!==f.id))}/>)}</div>}<input ref={documentInput} type="file" accept=".txt,.md,.markdown,.csv,.json,.log,.pdf,.docx,.xlsx" multiple hidden onChange={e=>void uploadDocuments(e.target.files)}/><input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={e=>void uploadFiles(e.target.files)}/>{addOpen&&<div className="may-add-menu feed-reveal" role="group" aria-label="添加内容与工具">{currentModel?.vision&&<button className="may-menu-row" type="button" disabled={busy||uploading||attachments.length>=4} onClick={()=>{setAddOpen(false);fileInput.current?.click()}}><Image size={20}/><span>上传图片</span></button>}<button className="may-menu-row" type="button" disabled={busy||uploading||files.length>=4} onClick={()=>{setAddOpen(false);documentInput.current?.click()}}><FileText size={20}/><span>上传文件</span></button>{imageAvailable&&<button className="may-menu-row" type="button" disabled={busy||uploading} onClick={()=>{setImageMode(v=>!v);setAddOpen(false)}}><ImagePlus size={20}/><span>生成图片</span></button>}</div>}{imageMode&&<div className="active-tools"><button className="active-tool" type="button" onClick={()=>setImageMode(false)}><ImagePlus size={14}/>生成图片<X size={13}/></button></div>}<div className={"compose-line "+(expandedComposer?"expanded":"")}><button type="button" className="icon may-add" aria-label="添加内容或工具" aria-expanded={addOpen} disabled={busy||uploading} onClick={()=>setAddOpen(v=>!v)}><Plus size={24}/></button><div className="composebox" onDragOver={e=>{e.preventDefault()}} onDrop={e=>{e.preventDefault();if(e.dataTransfer.files.length){if(Array.from(e.dataTransfer.files).every(f=>f.type.startsWith("image/")))void uploadFiles(e.dataTransfer.files);else void uploadDocuments(e.dataTransfer.files)}}}><textarea ref={textarea} rows={1} value={input} onCompositionStart={()=>{composing.current=true}} onCompositionEnd={e=>{composing.current=false;setInput(e.currentTarget.value)}} onChange={e=>setInput(e.target.value)} placeholder={imageMode?"描述要生成的图片":"给 May 发消息"} aria-label="消息" autoComplete="off" onPaste={e=>{if(e.clipboardData.files.length&&Array.from(e.clipboardData.files).every(f=>f.type.startsWith("image/"))){e.preventDefault();void uploadFiles(e.clipboardData.files)}}} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!composing.current&&!e.nativeEvent.isComposing&&e.keyCode!==229&&!window.matchMedia("(max-width: 700px)").matches){e.preventDefault();send()}}}/>{speechAvailable&&!busy&&!input.trim()&&<button className={"icon voice-input"+(listening?" listening":"")} type="button" aria-label={listening?"停止语音输入":"语音输入"} onClick={voice}><Mic size={19}/></button>}{busy?<button className="send" type="button" aria-label="停止生成" onClick={()=>jobs.current.get(active)?.abort()}><Square size={16} fill="currentColor"/></button>:<button className="send" type="submit" aria-label="发送" disabled={noteRequest(input)?uploading:imageMode?(!input.trim()||!imageAvailable||uploading):(!input.trim()&&!attachments.length&&!files.length)||!model||uploading}><ArrowUp size={22}/></button>}</div></div></form></div>
   {mioReturn?.tid===active&&<div className="module-return"><button className="text-link" onClick={async()=>{if(mioReturn.source==="Memo"&&mioReturn.recordId){try{await openHit({kind:"record",id:mioReturn.recordId,title:"",excerpt:""})}catch{navigate("records")}}else navigate(mioReturn.source==="MIO"?"mio":"records");setMioReturn(null)}}><ArrowLeft size={16}/>返回 {mioReturn.source}</button><button className="icon" aria-label="关闭来源入口" onClick={()=>setMioReturn(null)}><X size={16}/></button></div>}<PrimaryNav active="chat" onChange={navigate}/>
  </main>
  {edit&&<div className="modal-backdrop" onClick={()=>setEdit(null)}><section role="dialog" aria-modal="true" aria-label="编辑消息" className="modal" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>编辑消息</h2><button className="icon" onClick={()=>setEdit(null)} aria-label="关闭"><X/></button></div><p className="muted">从这条消息创建新对话，原对话保持不变。</p><textarea className="edit-message" value={edit.text} onChange={e=>setEdit({...edit,text:e.target.value})} rows={5}/><button className="auth-submit" disabled={busy||!model||(!edit.text.trim()&&!messages[edit.index]?.images?.length&&!messages[edit.index]?.files?.length)} onClick={submitEdit}>创建分支并发送</button></section></div>}

  {more!==null&&messages[more]&&<div className="modal-backdrop action-backdrop" onClick={()=>setMore(null)}><section className="action-sheet" role="dialog" aria-modal="true" aria-label="消息操作" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>消息操作</h2><button className="icon" aria-label="关闭" onClick={()=>setMore(null)}><X size={20}/></button></div><button className="sheet-row" disabled={!messages[more].content} onClick={()=>{void copy(messages[more].content);setMore(null)}}><Copy size={19}/>复制文本</button><button className="sheet-row" disabled={!messages[more].content} onClick={()=>{setInput(p=>p+(p?"\n\n":"")+messages[more].content.split("\n").map(x=>"> "+x).join("\n")+"\n\n");setMore(null);requestAnimationFrame(()=>textarea.current?.focus())}}><Quote size={19}/>引用到输入框</button><button className="sheet-row" disabled={!messages[more].content} onClick={()=>{setRecords({seed:{kind:"note",title:"",body:messages[more].content,origin:"对话"}});setMore(null)}}><FileText size={19}/>保存为笔记</button>{messages[more].role==="user"&&<button className="sheet-row" onClick={()=>{setEdit({index:more,text:messages[more].content});setMore(null)}}><Pencil size={19}/>编辑消息</button>}<button className="sheet-row" disabled={!messages[more].content} onClick={()=>{speak(messages[more].content);setMore(null)}}><Volume2 size={19}/>朗读</button><button className="sheet-row" disabled={!messages[more].content} onClick={()=>{setWorkspace({seed:{title:"对话摘录",body:messages[more].content,language:"markdown"}});setMore(null)}}><FolderOpen size={19}/>在工作区打开</button><button className="sheet-row" onClick={()=>{branch(more);setMore(null)}}><GitBranch size={19}/>从此处创建分支</button></section></div>}
  {historyAction&&threads.some(t=>t.id===historyAction)&&<div className="modal-backdrop action-backdrop" onClick={()=>setHistoryAction(null)}><section className="action-sheet" role="dialog" aria-modal="true" aria-label="对话操作" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>{threads.find(t=>t.id===historyAction)?.title}</h2><button className="icon" aria-label="关闭" onClick={()=>setHistoryAction(null)}><X size={20}/></button></div><button className="sheet-row" onClick={()=>{const t=threads.find(x=>x.id===historyAction)!;setRename({id:t.id,title:t.title});setHistoryAction(null)}}><Pencil size={19}/>重命名</button>{!threads.find(t=>t.id===historyAction)?.archived&&<button className="sheet-row" onClick={()=>{mutate(historyAction,t=>({...t,pinned:!t.pinned}));setHistoryAction(null)}}><Pin size={19}/>{threads.find(t=>t.id===historyAction)?.pinned?"取消置顶":"置顶"}</button>}<button className="sheet-row" disabled={jobs.current.has(historyAction)} onClick={()=>archiveThread(historyAction)}><Archive size={19}/>{threads.find(t=>t.id===historyAction)?.archived?"取消归档":"归档对话"}</button><button className="sheet-row" disabled={jobs.current.has(historyAction)||uploading} onClick={()=>{remove(historyAction);setHistoryAction(null)}}><Trash2 size={19}/>删除对话</button></section></div>}
  {rename&&<div className="modal-backdrop" onClick={()=>setRename(null)}><section className="modal" role="dialog" aria-modal="true" aria-label="重命名对话" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>重命名对话</h2><button className="icon" aria-label="关闭" onClick={()=>setRename(null)}><X size={20}/></button></div><form onSubmit={e=>{e.preventDefault();renameThread()}}><input className="rename-input" aria-label="对话名称" autoFocus value={rename.title} maxLength={100} onChange={e=>setRename({...rename,title:e.target.value})}/><button className="auth-submit" disabled={!rename.title.trim()}>保存</button></form></section></div>}
  {sourceDetail&&<div className="modal-backdrop" onClick={()=>setSourceDetail(null)}><section className="modal source-detail" role="dialog" aria-modal="true" aria-label="来源详情" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>来源 {sourceDetail.id}</h2><button className="icon" aria-label="关闭" onClick={()=>setSourceDetail(null)}><X size={20}/></button></div><h3>{sourceDetail.title}</h3><p className="muted">{sourceDetail.provider} {sourceDetail.date}</p><p>{sourceDetail.snippet||"没有可用摘要。"}</p>{/^https?:\/\//i.test(sourceDetail.url)&&<a className="auth-submit source-open" href={sourceDetail.url} target="_blank" rel="noopener noreferrer">打开原网页</a>}</section></div>}
  {preview&&<div className="modal-backdrop" onClick={()=>setPreview(null)}><section className="modal file-preview" role="dialog" aria-modal="true" aria-label="文件文本预览" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>{preview.name}</h2><button className="icon" aria-label="关闭" onClick={()=>setPreview(null)}><X size={20}/></button></div><p className="muted">提取的文字{preview.truncated?"（已截断）":""}</p><pre>{preview.text}</pre></section></div>}
  {assetSearch&&<AssetSearch api={api} close={()=>setAssetSearch(false)} open={openHit}/>}
  {workspace&&<Workspace seed={workspace.seed} api={api} close={()=>setWorkspace(null)} useInChat={body=>{setInput(p=>p+(p?"\n\n":"")+body);setWorkspace(null);requestAnimationFrame(()=>textarea.current?.focus())}}/>}
  {mioVisited&&<div hidden={!mio}><Mio initialArticle={mioArticle} onInitialArticleOpened={()=>setMioArticle(null)} changeVersion={mioChange} focusVersion={mioFocusChange} visible={mio} close={()=>setMio(false)} api={api} nav={<PrimaryNav active="mio" onChange={navigate}/>} onHeaderState={onMioHeaderState} disabled={!model||uploading||listening||jobs.current.size>=2} ask={(body,item)=>askFromModule(item.key?"请分析这条 MIO 资讯的要点与价值，并区分事实和推断："+item.title:body,"MIO",item.key?{kind:"article",id:item.key,title:item.title}:undefined)} save={saveArticle} openSaved={seed=>{setMio(false);setRecords({seed,fromMio:true,existing:true})}}/></div>}
  {records&&<Records privateNotes={privateNotes} api={api} threads={threads} summaryReady={model&&!anyBusy&&syncStatus==="已同步"&&latest.current===saved.current} openConversation={openConversation} seed={records.seed} existing={records.existing} initialTab={memoTab} onTab={setMemoTab} operation={records.operation} onSaved={()=>{dismissShared(records.operation);setRecordChange(n=>n+1);if(records.returnAfterSave||records.fromMio){setRecords(null);if(records.fromMio)setMio(true);else setNotice("已保存到 Memo")}}} close={()=>{dismissShared(records.operation);setRecords(null);if(records.fromMio)setMio(true)}} ask={(body,record)=>askFromModule(record?.id?"帮我分析这条 Memo 记录："+record.title:"帮我分析这条 Memo 记录：\n"+body,"Memo",record?.id?{kind:"record",id:record.id,title:record.title}:undefined)} nav={<PrimaryNav active="records" onChange={navigate}/>} onHeaderState={onMemoHeaderState} useInChat={body=>{setInput(p=>p+(p?"\n\n":"")+body);setRecords(null);requestAnimationFrame(()=>textarea.current?.focus())}}/>}
  <div className={"global-hub-anchor"+(hideGlobalHub?" is-hidden":"")} aria-hidden={hideGlobalHub} inert={hideGlobalHub}><HubAvatar label={singleUser?"May":user.username} avatar={avatar} unread={watchUnread+confirmations.length+attentionReports.length+memoryCandidates.length} onClick={()=>moveHub(true)}/></div>
  {library&&<Library key={library+":"+assetTarget} kind={library} initialId={assetTarget} api={api} threads={threads} close={()=>setLibrary(null)} vision={config.vision} disabled={busy||uploading||listening} openThread={id=>{if(uploading||listening)return;setActive(id);setLibrary(null);setNotice("")}} addFile={f=>{if(files.length>=4&&!files.some(x=>x.id===f.id)){setNotice("每条消息最多 4 个文件");setLibrary(null);return}setFiles(prev=>prev.some(x=>x.id===f.id)?prev:[...prev,f]);setLibrary(null)}} addImage={id=>{if(attachments.length>=4&&!attachments.includes(id)){setNotice("每条消息最多 4 张图片");setLibrary(null);return}setAttachments(prev=>prev.includes(id)?prev:[...prev,id]);setLibrary(null)}}/>}
  {settings&&<section className="settings-screen" aria-label="设置"><header><button className="icon" aria-label="返回" onClick={()=>settingsPage==="home"?moveHub(false):setSettingsPage("home")}><ArrowLeft size={23}/></button><b>{({home:"管理中心",reply:"回复方式",memory:"个性化与记忆",mcp:"外部 Agent（MCP）",account:"账号",data:"数据管理"})[settingsPage]}</b><span className="settings-header-spacer"/></header><div className="settings-content">
  {settingsPage==="home"?<><div className="settings-profile"><input ref={avatarInput} hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>{const f=e.target.files?.[0];e.target.value="";void uploadAvatar(f)}}/><button type="button" className="settings-avatar-btn" aria-label="更换头像" disabled={avatarBusy} onClick={()=>avatarInput.current?.click()}>{avatar?<img className="hub-avatar-img" src={avatar} alt=""/>:<MayMark size={30}/>}</button><div><b>{singleUser?"May":user.username}</b><p className="muted">{singleUser?"个人空间 · ":""}{syncStatus}</p><div className="settings-profile-actions"><button type="button" className="text-link" disabled={avatarBusy} onClick={()=>avatarInput.current?.click()}>{avatarBusy?"保存中…":"更换头像"}</button>{avatar&&<button type="button" className="text-link" disabled={avatarBusy} onClick={()=>void clearAvatar()}>恢复默认</button>}</div></div></div>
  <p className="settings-group-label">Agent 与连接</p>{approvalDeferred&&confirmations.length>0&&<button className="settings-link" onClick={()=>{setSettings(false);setApprovalDeferred(false)}}><div><b>{confirmations.length} 项待确认操作</b><small>稍后处理的操作尚未执行</small></div><ChevronRight size={19}/></button>}
  {attentionReports.map(r=><button key={r.taskId} className="settings-link" onClick={()=>void openReport(r)}><div><b>后台汇报 · {r.title.slice(0,22)||"任务完成"}</b><small>{r.status==="waiting_approval"?"等待你确认操作":r.status==="failed"?"执行遇到问题，点开查看":"已完成，点开回到原对话"}</small></div><span className="hub-link-tail"><span className="hub-badge">新</span><ChevronRight size={19}/></span></button>)}
  {!!memoryCandidates.length&&memoryCandidates.map(c=><div key={c.id} className="hub-candidate"><div className="hub-candidate-text">要记住吗：{c.body}</div><div className="hub-candidate-actions"><button type="button" className="text-link" onClick={()=>void resolveCandidate(c.id,"accept")}>记住</button><button type="button" className="text-link" onClick={()=>void resolveCandidate(c.id,"dismiss")}>忽略</button></div></div>)}
  <button className="settings-link" onClick={()=>{watchFromHub.current=true;setSettings(false);setWatchOpen(true)}}><div><b>任务与持续关注</b><small>执行进度、审批、时间提醒与公开监测</small></div><span className="hub-link-tail">{watchUnread>0&&<span className="hub-badge">{watchUnread}</span>}<ChevronRight size={19}/></span></button>
  <button className="settings-link" onClick={()=>setSettingsPage("mcp")}><div><b>外部 Agent（MCP）</b><small>连接 Muse 等 Agent 写日记</small></div><ChevronRight size={19}/></button>
  <p className="settings-group-label">记忆与隐私</p>
  <button className="settings-link" onClick={()=>{setSettings(false);privateNotes(true)}}><div><b>本机保险箱</b><small>加密保存 Key、账号和密码（不上传）</small></div><ChevronRight size={19}/></button>
  <button className="settings-link" onClick={()=>setSettingsPage("memory")}><div><b>长期记忆</b><small>管理跨对话记忆</small></div><ChevronRight size={19}/></button>
  <button className="settings-link" onClick={()=>setSettingsPage("data")}><div><b>数据管理</b><small>导入、导出、清理附件</small></div><ChevronRight size={19}/></button>
  <p className="settings-group-label">偏好与外观</p>
  <button className="settings-link" type="button" aria-label="主题颜色" aria-haspopup="dialog" aria-expanded={themeOpen} onClick={()=>setThemeOpen(true)}><div><b>主题颜色</b><small>{themeFor(theme).label}</small></div><span className="theme-entry-value"><i aria-hidden="true" style={{background:themeFor(theme).accent}}/><ChevronRight size={19}/></span></button>
  <button className="settings-link" onClick={()=>setSettingsPage("reply")}><div><b>回复方式</b><small>交互组件</small></div><ChevronRight size={19}/></button>
  {!singleUser&&<><p className="settings-group-label">账号</p><button className="settings-link" onClick={()=>setSettingsPage("account")}><div><b>账号</b><small>修改密码与退出登录</small></div><ChevronRight size={19}/></button></>}
  <p className="settings-version">MyMoo · 0.24.0</p></>:settingsPage==="reply"?<><label className="memory-toggle"><span>允许交互组件</span><input type="checkbox" checked={interactive} disabled={busy} onChange={e=>setInteractive(e.target.checked)}/></label><p className="muted">需要时由模型生成选择、表单、图表和文档。提交前由你确认。</p></>:settingsPage==="memory"?<MemorySettings api={api} disabled={busy} useMemory={useMemory} setUseMemory={setUseMemory}/>:settingsPage==="mcp"?<McpSettings api={api}/>:settingsPage==="account"?<><h3>{user.username}</h3><p className="muted">账号已登录 · {syncStatus}</p><button className="settings-link" disabled={busy||passwordBusy} onClick={()=>{setPasswordEditing(v=>!v);setCurrentPassword("");setNewPassword("");setConfirmPassword("");setPasswordError("")}}><div><b>修改密码</b></div><ChevronRight size={19}/></button>{passwordEditing&&<form className="account-password-form" onSubmit={changePassword}><label>当前密码<input type="password" autoComplete="current-password" value={currentPassword} onChange={e=>setCurrentPassword(e.target.value)} minLength={8} maxLength={128} required/></label><label>新密码<input type="password" autoComplete="new-password" value={newPassword} onChange={e=>setNewPassword(e.target.value)} minLength={8} maxLength={128} required/></label><label>确认新密码<input type="password" autoComplete="new-password" value={confirmPassword} onChange={e=>setConfirmPassword(e.target.value)} minLength={8} maxLength={128} required/></label><p className="muted">修改后需要重新登录，其他设备会退出。</p>{passwordError&&<p role="alert" className="error">{passwordError}</p>}<button className="auth-submit" disabled={passwordBusy||busy||latest.current!==saved.current}>确认修改</button></form>}<button className="outline" disabled={busy||passwordBusy||latest.current!==saved.current} onClick={logout}>退出登录</button></>:<><h3>资料与对话</h3><p className="muted">历史记录保存在服务器，可跨设备读取。JSON 导出不包含附件原始数据。</p><button className="settings-link" onClick={()=>{setSettings(false);setAssetTarget(undefined);setLibrary("file")}}><div><b>文件</b></div><ChevronRight size={19}/></button><button className="settings-link" onClick={()=>{setSettings(false);setAssetTarget(undefined);setLibrary("image")}}><div><b>图片</b></div><ChevronRight size={19}/></button><button className="settings-link" onClick={()=>{setSettings(false);setWorkspace({})}}><div><b>作品</b></div><ChevronRight size={19}/></button><button className="settings-link" onClick={()=>{const b=new Blob([JSON.stringify(threads,null,2)],{type:"application/json"});const url=URL.createObjectURL(b);const a=document.createElement("a");a.href=url;a.download="may-history.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}}><div><b>导出对话</b><small>JSON 文件</small></div><ChevronRight size={19}/></button><button className="settings-link" disabled={anyBusy} onClick={()=>void cleanupAssets()}><div><b>清理未引用附件</b><small>移除已删除对话不再使用的图片与文档</small></div><ChevronRight size={19}/></button></>}
  </div></section>}

  {watchOpen&&<Watch api={api} close={closeWatch} onData={updateWatch} resume={resumeTask} openApprovals={openTaskApprovals} ask={()=>{watchFromHub.current=false;setWatchOpen(false);setInput(p=>p||"帮我持续关注 ");requestAnimationFrame(()=>textarea.current?.focus())}}/>}
  {themeOpen&&<ThemeSheet value={theme} change={changeTheme} close={()=>setThemeOpen(false)}/>}
  {modalApproval&&<div className="modal-backdrop confirmation-backdrop"><section className="modal confirmation-dialog" role="dialog" aria-modal="true" aria-label="确认操作"><div className="confirmation-heading"><div className="confirmation-heading-row"><h2>{confirmations[0].label}</h2><button type="button" className="text-link" disabled={confirming} onClick={()=>setApprovalDeferred(true)}>稍后处理</button></div><p>确认后才会修改数据。</p></div><div className="confirmation-scroll" key={confirmations[0].token}><ConfirmationPreview raw={confirmations[0].preview}/></div><div className="confirmation-footer"><button className="confirmation-cancel" disabled={confirming} onClick={()=>void resolveConfirmation(confirmations[0],"cancel")}>取消</button><button className="confirmation-accept" disabled={confirming} onClick={()=>void resolveConfirmation(confirmations[0],"confirm")}>{confirming?"处理中…":"确认"}</button></div></section></div>}
 </div>
}
function ConfirmationPreview({raw}:{raw:string}){
 const labels:Record<string,string>={kind:"类型",title:"标题",body:"正文",date:"日期",time:"开始时间",end_time:"结束时间",done:"已完成"};
 function display(v:unknown):string{return v===null||v===undefined||v===""?"无":typeof v==="boolean"?v?"是":"否":({note:"笔记",task:"待办",event:"日程"} as Record<string,string>)[String(v)]||String(v)}
 function block(v:unknown,heading:string,depth=0):React.ReactNode{
  if(v===null||v===undefined)return null;
  if(typeof v==="object"){
   const obj=v as Record<string,unknown>,isNote=obj.kind==="note";
   return <section key={heading} className="confirmation-group">{depth===0&&heading!=="内容"&&heading&&<h3>{heading}</h3>}{Object.entries(obj).filter(([k,x])=>x!==null&&!(isNote&&["date","time","end_time","done"].includes(k))&&!(k==="kind"&&depth>0)).map(([k,x])=>block(x,labels[k]||k,depth+1))}</section>
  }
  if(heading==="正文"||heading==="摘要"||heading==="内容"||heading==="修改前"||heading==="修改后"||heading==="变更前"||heading==="变更后")return <section key={heading} className="confirmation-text"><h3>{heading}</h3><div className="markdown"><RichText text={display(v)}/></div></section>;
  if(heading==="目标"||heading==="标题")return <div className="confirmation-value confirmation-target" key={heading}><span>{heading}</span><strong>{display(v)}</strong></div>;
  return <div className="confirmation-value" key={heading}><span>{heading}</span><span>{display(v)}</span></div>
 }
 try{const data=JSON.parse(raw);if(data&&typeof data==="object"&&!Array.isArray(data))return <>{Object.entries(data).filter(([k,v])=>v!==null&&!(k==="目标"&&typeof data.内容==="object"&&data.内容?.title===v)).map(([k,v])=>block(v,k))}</>}catch{}
 return <div className="markdown"><RichText text={raw}/></div>
}
function AssistantHeading({message:m,generating,status,onBackground}:{message:Message;generating:boolean;status?:string;onBackground?:()=>void}){
 const working=generating&&!!(status||m.processingSince);
 const [slow,setSlow]=useState(false);
 useEffect(()=>{if(!working){setSlow(false);return}const t=window.setTimeout(()=>setSlow(true),3000);return()=>window.clearTimeout(t)},[working,m.id]);
 const ms=m.processingMs||0;
 const seconds=Math.floor(ms/1000);
 const elapsed=seconds>=60?Math.floor(seconds/60)+"分"+seconds%60+"秒":seconds+"s";
 const phase=status&&/搜索|检索网页|联网|找到.+来源|整理回答|读取|个人空间|MIO|Memo|工具/.test(status)?status:status&&/思考/.test(status)?"正在思考":"正在处理";
 const steps=(m.steps||[]).filter(step=>step!=="正在生成");
 const hasInfo=!!(steps.length||m.contextInfo||m.memoryCount||m.fileInfo);
 const label=<><MayMark size={19} motion={working?"working":"static"}/><b>May</b>{working?<span className="may-processing-time may-breathing" role="status">{phase}</span>:seconds>=2?<span className="may-processing-time">{elapsed}</span>:null}</>;
 const bgBtn=working&&slow&&onBackground?<button type="button" className="text-link may-to-bg" onClick={onBackground}>转后台</button>:null;
 if(!hasInfo)return <div className="assistant-label">{label}{bgBtn}</div>;
 return <div className="assistant-label-row"><details className="assistant-info"><summary className="assistant-label" aria-label="May · 查看处理详情">{label}<ChevronDown className="assistant-disclosure" size={13}/></summary><div className="assistant-info-body">{!!steps.length&&<div><h4>处理过程</h4>{steps.map((step,j)=><p key={j}>{step}</p>)}</div>}{(m.contextInfo||m.memoryCount||m.fileInfo)?<div><h4>使用的上下文</h4>{m.fileInfo&&<p>{m.fileInfo}</p>}{m.contextInfo&&<p>{m.contextInfo}</p>}{!!m.memoryCount&&<p>引用了 {m.memoryCount} 条已保存记忆</p>}</div>:null}</div></details>{bgBtn}</div>;
}
// A broken historical attachment or generated component must never unmount the chat shell.
function MessageContent({render}:{render:()=>React.ReactNode}){return <>{render()}</>}
class MessageBoundary extends React.Component<{message:Message;retry:()=>void;canRetry:boolean;children:React.ReactNode},{failed:boolean}>{
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true}}
 componentDidCatch(error:Error){console.error("May message render failed:",error.name)}
 render(){const {message:m}=this.props;return this.state.failed?<article className={"message "+m.role}><div className="plain-reply">{m.content}</div><div className="reply-error" role="status"><span>这条消息的部分内容无法显示，原记录仍保留。</span>{this.props.canRetry&&<button className="text-link" onClick={this.props.retry}>重新生成</button>}</div></article>:this.props.children}
}
class StartupBoundary extends React.Component<{children:React.ReactNode},{failed:boolean}>{
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true}}
 componentDidCatch(error:Error){finishSplash(true);console.error("May render failed:",error.name,error.message)}
 render(){
  if(this.state.failed)return <main className="auth-page"><section className="auth-form"><MayMark size={42}/><h1>May 暂时无法显示</h1><p role="alert">页面初始化或渲染失败。你的历史记录没有因此被删除。</p><button className="outline" onClick={()=>this.setState({failed:false})}>重试进入</button><button className="text-link" onClick={()=>window.location.reload()}>重新加载</button><details><summary>诊断信息</summary><p className="muted">May 0.24.0 · 页面渲染异常。请将浏览器控制台首条错误交给部署者。</p></details></section></main>;
  return this.props.children;
 }
}
createRoot(document.getElementById("root")!).render(<StartupBoundary><Root/></StartupBoundary>);

