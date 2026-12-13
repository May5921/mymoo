import {MessageCircle,FolderOpen,LibraryBig} from "lucide-react";
export type Destination="chat"|"workspace"|"library";
const items=[{id:"chat",label:"对话",Icon:MessageCircle},{id:"workspace",label:"工作区",Icon:FolderOpen},{id:"library",label:"资料库",Icon:LibraryBig}] as const;
export function PrimaryNav({active,onChange}:{active:Destination;onChange:(id:Destination)=>void}){
 return <nav className="primary-nav" aria-label="主导航">{items.map(({id,label,Icon})=><button key={id} type="button" aria-current={active===id?"page":undefined} className={active===id?"current":""} onClick={()=>{if(active!==id)onChange(id)}}><Icon size={21} strokeWidth={1.8}/><span>{label}</span></button>)}</nav>
}
