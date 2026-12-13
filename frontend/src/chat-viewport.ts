import {useEffect,useLayoutEffect,useRef,useState,type RefObject} from "react";
export function useVisualViewport(){
 useEffect(()=>{
  const v=window.visualViewport;if(!v)return;
  const root=document.documentElement;let frame=0;
  function update(){cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{
   if(!window.matchMedia("(max-width:700px)").matches||Math.abs(v!.scale-1)>.05){root.style.removeProperty("--may-visible-height");root.style.removeProperty("--may-visible-top");return}
   root.style.setProperty("--may-visible-height",Math.round(v!.height)+"px");root.style.setProperty("--may-visible-top",Math.max(0,Math.round(v!.offsetTop))+"px")
  })}
  update();v.addEventListener("resize",update);v.addEventListener("scroll",update);window.addEventListener("resize",update);
  return()=>{cancelAnimationFrame(frame);v.removeEventListener("resize",update);v.removeEventListener("scroll",update);window.removeEventListener("resize",update);root.style.removeProperty("--may-visible-height");root.style.removeProperty("--may-visible-top")}
 },[])
}
export function useChatScroll(active:string,hasMessages:boolean,container:RefObject<HTMLDivElement|null>,content:RefObject<HTMLDivElement|null>){
 const positions=useRef(new Map<string,{top:number;follow:boolean}>()),follow=useRef(true);
 const [showBottom,setShowBottom]=useState(false);
 function bottom(){follow.current=true;setShowBottom(false);const n=container.current;if(n)n.scrollTop=n.scrollHeight}
 function onScroll(){const n=container.current;if(!n)return;follow.current=n.scrollHeight-n.clientHeight-n.scrollTop<=80;positions.current.set(active,{top:n.scrollTop,follow:follow.current});setShowBottom(!follow.current)}
 useLayoutEffect(()=>{const n=container.current;if(!n)return;const p=positions.current.get(active);follow.current=p?.follow??true;n.scrollTop=follow.current?n.scrollHeight:p!.top;setShowBottom(!follow.current)},[active]);
 useLayoutEffect(()=>{
  const n=container.current,c=content.current;if(!n)return;let frame=0;
  function adjust(){cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{if(!n)return;if(follow.current)n.scrollTop=n.scrollHeight;setShowBottom(n.scrollHeight-n.clientHeight-n.scrollTop>80)})}
  const observer=typeof ResizeObserver==="function"?new ResizeObserver(adjust):null;observer?.observe(n);if(c)observer?.observe(c);window.addEventListener("resize",adjust);adjust();
  return()=>{cancelAnimationFrame(frame);observer?.disconnect();window.removeEventListener("resize",adjust)}
 },[active,hasMessages,container,content]);
 function followLatest(){follow.current=true;positions.current.set(active,{top:container.current?.scrollTop||0,follow:true});setShowBottom(false)}
 return {showBottom,onScroll,bottom,followLatest}
}
