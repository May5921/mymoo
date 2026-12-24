import {MayMark} from "./brand";
import {sharedMotion,motionNode} from "./motion";
export type Destination="records"|"chat"|"mio";
// Original marks: self-reader/memo.svg and MIO/frontend/index.html.
export function MemoMark({size=25}:{size?:number}){return <svg width={size} height={size} viewBox="0 0 100 100" fill="none" aria-hidden="true"><path d="M21 27 H79 M21 50 H64 M21 73 H48" stroke="currentColor" strokeWidth="8" strokeLinecap="round"/><circle cx="79" cy="73" r="6" fill="currentColor"/></svg>}
export function MioMark({size=23}:{size?:number}){return <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true"><path d="M51 16 A24 24 0 1 0 53 44" fill="none" stroke="currentColor" strokeWidth="7" strokeLinecap="round"/><circle cx="54" cy="27" r="4.5" fill="currentColor"/></svg>}
const items=[{id:"records",label:"Memo"},{id:"chat",label:"May"},{id:"mio",label:"MIO"}] as const;
export function PrimaryNav({active,onChange}:{active:Destination;onChange:(id:Destination)=>void}){
 return <nav className="primary-nav" aria-label="主导航">{items.map(({id,label})=><button key={id} type="button" aria-current={active===id?"page":undefined} aria-label={label} title={label} className={active===id?"current":""} onClick={e=>{if(active===id)return;const source=e.currentTarget.closest("nav")?.querySelector<HTMLElement>(".current .primary-nav-indicator");sharedMotion(()=>onChange(id),[{name:"may-nav",from:()=>source,to:()=>motionNode(`.primary-nav button[aria-label="${label}"][aria-current="page"] .primary-nav-indicator`)}])}}><span className="primary-nav-indicator" aria-hidden="true"/><span className="primary-nav-icon" aria-hidden="true">{id==="records"?<MemoMark size={29}/>:id==="chat"?<MayMark size={29}/>:<MioMark size={25}/>}</span></button>)}</nav>
}
export function HubAvatar({label,avatar,unread=0,onClick}:{label:string;avatar?:string;unread?:number;onClick:()=>void}){
 const ch=(label.trim()[0]||"M").toUpperCase();
 return <button type="button" className="hub-avatar" aria-label="管理中心" title="管理中心" onClick={onClick}>{avatar?<img className="hub-avatar-img" src={avatar} alt=""/>:<span aria-hidden="true">{ch}</span>}{unread>0&&<i aria-label={unread+"条未读"}/>}</button>
}

