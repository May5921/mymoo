import {useLayoutEffect,useRef,type ReactNode} from "react";
import {ChevronRight,X} from "lucide-react";

export function ModuleBrand({mark,name,caption,expanded,onClick}:{mark:ReactNode;name:string;caption:string;expanded:boolean;onClick:()=>void}){
 return <button type="button" className="module-brand-trigger" aria-label={name+" 功能菜单"} aria-haspopup="dialog" aria-expanded={expanded} onClick={onClick}><span className="product-brand">{mark}<b>{name}</b><span className="product-caption">{caption}</span></span><ChevronRight size={16} className="module-brand-chevron" aria-hidden="true"/></button>
}
export function ModuleDrawer({name,caption,mark,close,children}:{name:string;caption:string;mark:ReactNode;close:()=>void;children:ReactNode}){
 const dialog=useRef<HTMLDialogElement>(null);
 useLayoutEffect(()=>{const el=dialog.current;if(!el)return;el.showModal();return()=>{if(el.open)el.close()}},[]);
 return <dialog ref={dialog} className="module-drawer" aria-label={name+" 功能菜单"} onCancel={e=>{e.preventDefault();close()}} onKeyDown={e=>{if(e.key==="Escape")e.stopPropagation()}} onClick={e=>{if(e.target===e.currentTarget)close()}}>
  <div className="module-drawer-panel"><div className="module-drawer-header"><span className="product-brand">{mark}<b>{name}</b><span className="product-caption">{caption}</span></span><button className="icon" type="button" aria-label="关闭功能菜单" onClick={close}><X size={20}/></button></div><div className="module-drawer-content">{children}</div></div>
 </dialog>
}
export function DrawerRow({icon,label,active,disabled,onClick}:{icon:ReactNode;label:string;active?:boolean;disabled?:boolean;onClick:()=>void}){
 return <button type="button" className={"module-drawer-row"+(active?" current":"")} aria-current={active?"page":undefined} disabled={disabled} onClick={onClick}>{icon}<span>{label}</span>{active&&<span className="module-drawer-active" aria-hidden="true"/>}</button>
}
