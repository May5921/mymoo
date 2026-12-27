import type {DocFile} from "./files";
export type ContextRef={kind:"record"|"article";id:string;title:string};
export type Draft={input:string;attachments:string[];files:DocFile[];refs?:ContextRef[]};
export type Drafts=Record<string,Draft>;
export function loadDrafts(key:string):Drafts{
 try{
  const raw=JSON.parse(localStorage.getItem(key)||"{}"),out:Drafts=Object.create(null);
  for(const [id,item] of Object.entries(raw).slice(0,200)){
   if(["__proto__","constructor","prototype"].includes(id)||!/^[a-zA-Z0-9_-]{1,100}$/.test(id)||!item||typeof item!=="object")continue;
   const d=item as Draft;
   if(typeof d.input!=="string"||!Array.isArray(d.attachments)||!Array.isArray(d.files))continue;
   const images=d.attachments.filter(x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x)).slice(0,4);
   const files=d.files.filter(x=>x&&typeof x.name==="string"&&typeof x.id==="string"&&/^[a-f0-9]{64}$/.test(x.id)).slice(0,4);
   const refs=Array.isArray(d.refs)?d.refs.filter(x=>x&&(x.kind==="record"||x.kind==="article")&&typeof x.id==="string"&&/^[a-f0-9]{32,64}$/.test(x.id)&&typeof x.title==="string"&&x.title.length<=300).slice(0,4):[];
   if(d.input||images.length||files.length||refs.length)out[id]={input:d.input,attachments:images,files,refs};
  }
  return out;
 }catch{return {}}
}
