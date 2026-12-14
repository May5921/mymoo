import {flushSync} from "react-dom";

type MotionNode=HTMLElement|null|undefined;
type Pair={name:string;from:()=>MotionNode;to:()=>MotionNode};
type NativeTransition={finished:Promise<unknown>;ready:Promise<unknown>;updateCallbackDone:Promise<unknown>;skipTransition:()=>void};
type MotionDocument=Document&{startViewTransition?:(update:()=>void)=>NativeTransition};
let active:NativeTransition|undefined;
let cancelPending:(()=>void)|undefined;
let serial=0;
export const motionReduced=()=>window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export function motionNode(selector:string,root:ParentNode=document):HTMLElement|null{
 return Array.from(root.querySelectorAll<HTMLElement>(selector)).reverse().find(el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(el).visibility!=="hidden"})||null;
}
export function animateFromRect(node:MotionNode,from:DOMRect,duration=280){
 if(!node||motionReduced()||typeof node.animate!=="function")return;
 const to=node.getBoundingClientRect();
 if(!to.width||!to.height||!from.width||!from.height)return;
 if(to.bottom<0||to.top>window.innerHeight)return;
 const x=from.left-to.left,y=from.top-to.top;
 const sx=Math.min(3,Math.max(.05,from.width/to.width)),sy=Math.min(3,Math.max(.05,from.height/to.height));
 node.animate([{transformOrigin:"0 0",transform:`translate(${x}px,${y}px) scale(${sx},${sy})`,opacity:.65},{transformOrigin:"0 0",transform:"none",opacity:1}],{duration,easing:"cubic-bezier(.2,0,0,1)"});
}
/** Match only explicitly chosen elements. Navigation remains functional without the API. */
export function sharedMotion(change:()=>void,pairs:Pair[]){
 if(motionReduced()){change();return}
 const d=document as MotionDocument;
 if(active){cancelPending?.();active.skipTransition();change();return}
 const matches=pairs.map(p=>({p,source:p.from()})).filter(x=>x.source&&x.source.getBoundingClientRect().width);
 if(!matches.length){change();return}
 if(typeof d.startViewTransition!=="function"){
  const rects=matches.map(x=>({p:x.p,rect:x.source!.getBoundingClientRect()}));
  document.documentElement.classList.add("may-shared-motion");
  try{flushSync(change);for(const x of rects)animateFromRect(x.p.to(),x.rect)}finally{document.documentElement.classList.remove("may-shared-motion")}
  return
 }
 const ticket=++serial,root=document.documentElement;
 const marked=new Set<HTMLElement>();
 function mark(el:MotionNode,name:string){if(el){el.style.setProperty("view-transition-name",name);marked.add(el)}}
 function clear(){for(const el of marked)el.style.removeProperty("view-transition-name");marked.clear()}
 let changed=false,cancelled=false;
 try{
  root.classList.add("may-shared-motion");
  for(const x of matches)mark(x.source,x.p.name);
  const transition=d.startViewTransition(()=>{
   clear();if(cancelled)return;changed=true;flushSync(change);
   for(const x of matches)mark(x.p.to(),x.p.name);
  });
  active=transition;cancelPending=()=>{cancelled=true};
  transition.ready.catch(()=>{});
  transition.updateCallbackDone.catch(()=>{});
  transition.finished.catch(()=>{}).finally(()=>{if(ticket===serial){clear();root.classList.remove("may-shared-motion");active=undefined;cancelPending=undefined}});
 }catch{
  clear();root.classList.remove("may-shared-motion");active=undefined;
  if(!changed)change();
 }
}
