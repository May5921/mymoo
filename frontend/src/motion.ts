import {flushSync} from "react-dom";

type MotionNode=HTMLElement|null|undefined;
type Pair={name:string;from:()=>MotionNode;to:()=>MotionNode};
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
/** Change state immediately; never put a native snapshot over live controls.
 * Only decorative nav indicator motion remains, without intercepting touches. */
export function sharedMotion(change:()=>void,pairs:Pair[]){
 const rects=motionReduced()?[]:pairs.filter(p=>p.name==="may-nav").map(p=>({p,rect:p.from()?.getBoundingClientRect()})).filter(x=>x.rect?.width);
 flushSync(change);
 for(const x of rects)animateFromRect(x.p.to(),x.rect!,160);
}
