import {useEffect,useLayoutEffect,useRef} from "react";
import {Check,X} from "lucide-react";
export const themes=[
 {id:"mono",label:"默认",accent:"#202124",soft:"#e9e9e9",hover:"#dedede",pressed:"#d4d4d4",onSoft:"#202124"},
 {id:"blue",label:"海蓝",accent:"#1967d2",soft:"#d3e3fd",hover:"#c4d8f7",pressed:"#b6cdef",onSoft:"#041e49"},
 {id:"purple",label:"淡紫",accent:"#7653a6",soft:"#eaddff",hover:"#dfcef7",pressed:"#d2c0ee",onSoft:"#321653"},
 {id:"orange",label:"暖橙",accent:"#a65320",soft:"#ffdfca",hover:"#f5d2ba",pressed:"#efc4a7",onSoft:"#472006"},
 {id:"rose",label:"玫瑰",accent:"#a04766",soft:"#ffdce7",hover:"#f3cfdb",pressed:"#e9c0cf",onSoft:"#50142c"},
] as const;
export type ThemeId=typeof themes[number]["id"];
export const themeKey="may:theme";
export function themeFor(value:unknown){return themes.find(t=>t.id===value)||themes[0]}
export function readTheme():ThemeId{try{return themeFor(localStorage.getItem(themeKey)).id}catch{return "mono"}}
export function applyTheme(id:ThemeId){const t=themeFor(id),root=document.documentElement;root.dataset.mayTheme=t.id;for(const [key,value] of Object.entries({"--accent":t.accent,"--accent-container":t.soft,"--accent-container-hover":t.hover,"--accent-container-pressed":t.pressed,"--on-accent-container":t.onSoft}))root.style.setProperty(key,value)}
export function ThemeSheet({value,change,close}:{value:ThemeId;change:(id:ThemeId)=>void;close:()=>void}){
 const sheet=useRef<HTMLElement>(null);
 const closeRef=useRef(close);closeRef.current=close;
 useLayoutEffect(()=>{const previous=document.activeElement as HTMLElement|null;sheet.current?.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus();return()=>{if(previous?.isConnected)previous.focus()}},[]);
 useEffect(()=>{const handler=(e:KeyboardEvent)=>{if(e.key==="Escape"){e.preventDefault();e.stopImmediatePropagation();closeRef.current()}else if(e.key==="Tab"){const nodes=Array.from(sheet.current?.querySelectorAll<HTMLElement>("button:not(:disabled)")||[]);if(!nodes.length)return;const first=nodes[0],last=nodes[nodes.length-1];if(e.shiftKey&&(document.activeElement===first||!sheet.current?.contains(document.activeElement))){e.preventDefault();last.focus()}else if(!e.shiftKey&&(document.activeElement===last||!sheet.current?.contains(document.activeElement))){e.preventDefault();first.focus()}}};window.addEventListener("keydown",handler,true);return()=>window.removeEventListener("keydown",handler,true)},[]);
 return <div className="modal-backdrop action-backdrop theme-backdrop" onClick={close}><section ref={sheet} className="action-sheet theme-sheet" role="dialog" aria-modal="true" aria-label="主题颜色" onClick={e=>e.stopPropagation()}><div className="modal-head"><h2>主题颜色</h2><button type="button" className="icon" aria-label="关闭主题颜色" onClick={close}><X size={21}/></button></div><p className="theme-hint">应用于 May、Memo 和 MIO</p><div className="theme-options" role="group" aria-label="选择强调色">{themes.map(t=><button type="button" key={t.id} aria-label={t.label+"主题"} aria-pressed={value===t.id} className="theme-option" onClick={()=>change(t.id)}><span className="theme-swatch" style={{background:t.soft}}><span style={{background:t.accent}}>{value===t.id&&<Check size={17} strokeWidth={2.5}/>}</span></span><span>{t.label}</span></button>)}</div></section></div>
}
