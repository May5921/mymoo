import {useEffect,useRef,useState,type ReactNode} from "react";
import {RefreshCw,ArrowUpRight,Bookmark,MessageCircle,ChevronLeft} from "lucide-react";
import {MioMark} from "./navigation";
export type MioItem={id:string;title:string;summary:string;sourceUrl:string;source:string;publishedAt:string;category:string;cover:string};
type Stream="today"|"discover";
function excerpt(x:MioItem){return x.title+"\n"+[x.summary,x.sourceUrl].filter(Boolean).join("\n\n")}
export function Mio({api,nav,ask,save,disabled}:{api:(path:string,payload?:unknown)=>Promise<any>;nav:ReactNode;ask:(body:string)=>void;save:(item:MioItem)=>void;disabled:boolean}){
 const [stream,setStream]=useState<Stream>("today"),[items,setItems]=useState<MioItem[]>([]),[selected,setSelected]=useState<MioItem|null>(null),[page,setPage]=useState(1),[total,setTotal]=useState(0),[loading,setLoading]=useState(true),[error,setError]=useState("");
 const serial=useRef(0);
 async function load(kind:Stream,p=1){const token=++serial.current;setLoading(true);setError("");if(p===1)setItems([]);try{const response=await api("mio/"+kind+"/"+p,undefined);if(token!==serial.current)return;if(!Array.isArray(response.items))throw Error("MIO 信息源格式异常");setItems(old=>p===1?response.items:[...old,...response.items.filter((x:MioItem)=>!old.some(o=>o.id===x.id))]);setTotal(response.total);setPage(p)}catch(e){if(token===serial.current)setError(e instanceof Error?e.message:"无法连接 MIO")}finally{if(token===serial.current)setLoading(false)}}
 useEffect(()=>{void load(stream);return()=>{serial.current++}},[stream]);
 return <section className="workspace-screen mio-screen" aria-label="MIO"><header>{selected?<button className="icon" aria-label="返回发现" onClick={()=>setSelected(null)}><ChevronLeft size={24}/></button>:<div className="product-brand"><MioMark size={25}/><b>MIO</b></div>}<b>{selected?"详情":""}</b><button className="icon" aria-label="刷新信息流" disabled={loading||!!selected} onClick={()=>void load(stream)}><RefreshCw size={20}/></button></header>
 <div className="workspace-content">
 {selected?<article className="mio-reader"><h1>{selected.title}</h1><p className="muted">{[selected.source,selected.publishedAt.slice(0,10)].filter(Boolean).join(" · ")}</p>{selected.cover&&<img src={selected.cover} alt="" loading="lazy" referrerPolicy="no-referrer" onError={e=>{e.currentTarget.hidden=true}}/>}<p className="mio-summary">{selected.summary||"暂无摘要，请阅读原文。"}</p>{selected.sourceUrl&&<a className="text-link" href={selected.sourceUrl} target="_blank" rel="noopener noreferrer">阅读原文 <ArrowUpRight size={16}/></a>}<div className="mio-actions"><button className="outline" onClick={()=>save(selected)}><Bookmark size={17}/>保存到 Memo</button><button className="outline" disabled={disabled} onClick={()=>ask("帮我分析这条信息：\n"+excerpt(selected))}><MessageCircle size={17}/>问 May</button></div></article>:<>
 <div className="library-filters mio-tabs" aria-label="信息流">{(["today","discover"] as const).map(k=><button key={k} className={stream===k?"current":""} aria-pressed={stream===k} onClick={()=>setStream(k)}>{k==="today"?"今日":"发现"}</button>)}</div>
 {error&&<div className="mio-empty" role="alert"><p>{error}</p><button className="text-link" onClick={()=>void load(stream,items.length?page+1:1)}>重试</button></div>}
 {items.map(x=><button key={x.id} className="mio-feed-row" onClick={()=>setSelected(x)}><span><small>{[x.source,x.publishedAt.slice(0,10)].filter(Boolean).join(" · ")}</small><b>{x.title}</b>{x.summary&&<p>{x.summary}</p>}</span>{x.cover&&<img src={x.cover} alt="" loading="lazy" referrerPolicy="no-referrer" onError={e=>{e.currentTarget.hidden=true}}/>}</button>)}
 {loading&&<p className="mio-empty" role="status">正在读取真实信息流…</p>}{!loading&&!error&&!items.length&&<p className="mio-empty">当前没有已发布内容</p>}{!loading&&!error&&items.length<total&&items.length>0&&<button className="text-link mio-more" onClick={()=>void load(stream,page+1)}>加载更多</button>}
 </>}
 </div>{!selected&&nav}</section>
}
