import {useLayoutEffect,useRef} from "react";
const KEY="mayInternalBack";
function marked(){return history.state?.[KEY]===true}
function arm(){if(!marked())history.pushState({...history.state,[KEY]:true},"",location.href)}
/** Keep one same-URL entry while an internal surface is open. Native Back closes
 * the current surface; at the May root, ordinary browser history resumes. */
export function useInternalBack(active:boolean,back:()=>void){
 const current=useRef({active,back}),armed=useRef(false),cleanup=useRef(false);
 current.current={active,back};
 useLayoutEffect(()=>{
   const onPop=()=>{
     if(cleanup.current){cleanup.current=false;armed.current=false;if(current.current.active){arm();armed.current=true}return}
     if(!armed.current)return;
     if(marked())return;
     if(current.current.active){arm();armed.current=true;current.current.back()}else armed.current=false;
   };
   window.addEventListener("popstate",onPop);
   return()=>window.removeEventListener("popstate",onPop);
 },[]);
 useLayoutEffect(()=>{
   if(cleanup.current)return;
   if(active){arm();armed.current=true}
   else if(marked()){cleanup.current=true;history.back()}
   else armed.current=false;
 },[active]);
}
