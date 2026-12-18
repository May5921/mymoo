import type {RecordSeed} from "./records";
type Shared={id:string;at:number;title:string;text:string;url:string};
function openInbox():Promise<IDBDatabase>{return new Promise((resolve,reject)=>{const r=indexedDB.open("may-share-inbox-v1",1);r.onupgradeneeded=()=>{if(!r.result.objectStoreNames.contains("shares"))r.result.createObjectStore("shares",{keyPath:"id"})};r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)})}
export function sharedId(){const m=location.hash.match(/^#may-share=([0-9a-f-]{36})$/i);return m?.[1]}
export async function readShared(id:string):Promise<RecordSeed|null>{
 const db=await openInbox();
 try{
  const v=await new Promise<Shared|undefined>((resolve,reject)=>{const r=db.transaction("shares","readonly").objectStore("shares").get(id);r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});
  if(!v||v.at<Date.now()-86400000)return null;
  const url=typeof v.url==="string"&&/^https?:\/\//i.test(v.url)?v.url:"";
  const text=typeof v.text==="string"?v.text:"";
  const body=[text,url&&!text.includes(url)?url:""].filter(Boolean).join("\n\n")||v.title;
  if(!body)return null;
  return {kind:"note",title:(v.title||text.split("\n")[0]||url||"来自分享的内容").slice(0,160),body:body.slice(0,12000),origin:"导入"};
 }finally{db.close()}
}
export async function clearShared(id:string){
 const db=await openInbox();
 try{await new Promise<void>((resolve,reject)=>{const tx=db.transaction("shares","readwrite");tx.objectStore("shares").delete(id);tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error)})}finally{db.close()}
 if(sharedId()===id)window.history.replaceState(window.history.state,"",location.pathname+location.search);
}
