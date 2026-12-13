import {memo,useState,useRef,useEffect,type ReactNode} from "react";
import Markdown,{type Components} from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import rehypeHighlight from "rehype-highlight";
import "katex/dist/katex.min.css";
import {Copy,Check,FolderOpen,Download} from "lucide-react";
import type {WorkSeed} from "./workspace";
type NodeShape={type?:string;tagName?:string;value?:string;properties?:{className?:unknown};children?:NodeShape[]};
const nodeText=(node:NodeShape):string=>node.type==="text"?node.value||"":(node.children||[]).map(nodeText).join("");
const known:Record<string,WorkSeed["language"]>={md:"markdown",markdown:"markdown",txt:"text",text:"text",python:"python",py:"python",javascript:"javascript",js:"javascript",typescript:"typescript",ts:"typescript",html:"html",xml:"html",css:"css",json:"json",sql:"sql",sh:"shell",bash:"shell",shell:"shell"};
const extensions:Record<WorkSeed["language"],string>={markdown:"md",text:"txt",python:"py",javascript:"js",typescript:"ts",html:"html",css:"css",json:"json",sql:"sql",shell:"sh"};
function CodeFrame({source,language,children,onOpenCode}:{source:string;language:string;children:ReactNode;onOpenCode?:(seed:WorkSeed)=>void}){
 const [copied,setCopied]=useState(false),[error,setError]=useState("");
 const timer=useRef<number|undefined>(undefined);
 useEffect(()=>()=>window.clearTimeout(timer.current),[]);
 const lang=Object.hasOwn(known,language.toLowerCase())?known[language.toLowerCase()]:"text";
 async function copy(){
  try{await navigator.clipboard.writeText(source);setCopied(true);setError("");window.clearTimeout(timer.current);timer.current=window.setTimeout(()=>setCopied(false),1600)}
  catch{setError("复制失败，请手动选择代码")}
 }
 function download(){const url=URL.createObjectURL(new Blob([source],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="may-code."+extensions[lang];a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000)}
 return <div className="code-frame"><div className="code-toolbar"><span>{language||"代码"}</span><button type="button" onClick={()=>void copy()} aria-label="复制代码">{copied?<Check size={15}/>:<Copy size={15}/>}<span>{copied?"已复制":"复制"}</span></button><button type="button" aria-label="下载代码" onClick={download}><Download size={15}/></button>{onOpenCode&&<button type="button" aria-label="在工作区打开代码" onClick={()=>onOpenCode({title:(language||"代码")+" 片段",body:source,language:lang})}><FolderOpen size={16}/></button>}</div><pre>{children}</pre>{error&&<p className="error" role="alert">{error}</p>}</div>
}
export const RichText=memo(function RichText({text,onOpenCode}:{text:string;onOpenCode?:(seed:WorkSeed)=>void}){
 const components:Components={
  a:({node,...props})=><a {...props} target="_blank" rel="noopener noreferrer"/>,
  img:({src,alt})=><span className="remote-image">{alt||"外部图片"} {typeof src==="string"&&/^https?:\/\//i.test(src)&&<a href={src} target="_blank" rel="noopener noreferrer">打开图片</a>}</span>,
  pre:({node,children})=>{
   const code=(node as NodeShape|undefined)?.children?.find(n=>n.tagName==="code");
   if(!code)return <pre>{children}</pre>;
   const cls=code.properties?.className;
   const names=Array.isArray(cls)?cls.filter((x):x is string=>typeof x==="string"):typeof cls==="string"?cls.split(" "):[];
   const lang=names.find(x=>x.startsWith("language-"))?.slice(9)||"";
   return <CodeFrame source={nodeText(code).replace(/\n$/,"")} language={lang} onOpenCode={onOpenCode}>{children}</CodeFrame>
  }
 };
 return <Markdown remarkPlugins={[remarkGfm,remarkMath]} rehypePlugins={[[rehypeKatex,{trust:false,strict:"ignore",maxExpand:500,maxSize:20}],[rehypeHighlight,{detect:false}]]} skipHtml components={components}>{text}</Markdown>
});
