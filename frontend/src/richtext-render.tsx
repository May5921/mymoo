import {owns} from "./compat";
import {mathDelimiters} from "./format";
import {Component,memo,useState,useRef,useEffect,type ReactNode} from "react";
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
 const lang=owns(known,language.toLowerCase())?known[language.toLowerCase()]:"text";
 async function copy(){
  try{await navigator.clipboard.writeText(source);setCopied(true);setError("");window.clearTimeout(timer.current);timer.current=window.setTimeout(()=>setCopied(false),1600)}
  catch{setError("复制失败，请手动选择代码")}
 }
 function download(){const url=URL.createObjectURL(new Blob([source],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="may-code."+extensions[lang];a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000)}
 return <div className="code-frame"><div className="code-toolbar"><span>{language||"代码"}</span><button type="button" onClick={()=>void copy()} aria-label="复制代码">{copied?<Check size={15}/>:<Copy size={15}/>}<span>{copied?"已复制":"复制"}</span></button><button type="button" aria-label="下载代码" onClick={download}><Download size={15}/></button>{onOpenCode&&<button type="button" aria-label="在工作区打开代码" onClick={()=>onOpenCode({title:(language||"代码")+" 片段",body:source,language:lang})}><FolderOpen size={16}/></button>}</div><pre>{children}</pre>{error&&<p className="error" role="alert">{error}</p>}</div>
}
export type Citation={id:string;title:string;url:string;snippet:string;date?:string;provider?:string};
type MdNode={type:string;value?:string;url?:string;children?:MdNode[]};
function citationPlugin({ids}:{ids:string[]}){
 const allowed=new Set(ids);
 return (tree:MdNode)=>{
  function walk(node:MdNode){
   if(["link","linkReference","image","imageReference","code","inlineCode","math","inlineMath","html"].includes(node.type)||!node.children)return;
   node.children=node.children.flatMap(child=>{
    if(child.type!=="text"||typeof child.value!=="string"){walk(child);return [child]}
    const out:MdNode[]=[];let end=0;
    for(const m of child.value.matchAll(/\[(\d{1,2})\]/g)){
     if(!allowed.has(m[1]))continue;const at=m.index;
     if(at>end)out.push({type:"text",value:child.value.slice(end,at)});
     out.push({type:"link",url:"#may-citation-"+m[1],children:[{type:"text",value:m[1]}]});end=at+m[0].length;
    }
    if(!end)return [child];if(end<child.value.length)out.push({type:"text",value:child.value.slice(end)});return out;
   });
  }
  walk(tree);
 }
}
const RichTextBody=memo(function RichTextBody({text,onOpenCode,sources,onCitation}:{text:string;onOpenCode?:(seed:WorkSeed)=>void;sources?:Citation[];onCitation?:(source:Citation)=>void}){
 const components:Components={
  a:({node,...props})=>{const source=props.href?.startsWith("#may-citation-")?sources?.find(s=>s.id===props.href?.slice(14)):undefined;return source&&onCitation?<button type="button" className="inline-citation" aria-label={"查看来源 "+source.id} onClick={()=>onCitation(source)}>{source.id}</button>:<a {...props} target="_blank" rel="noopener noreferrer"/>},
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
 return <Markdown remarkPlugins={[remarkGfm,remarkMath,[citationPlugin,{ids:sources?.map(s=>s.id)||[]}]]} rehypePlugins={[[rehypeKatex,{trust:false,strict:"ignore",maxExpand:500,maxSize:20}],[rehypeHighlight,{detect:false}]]} skipHtml components={components}>{mathDelimiters(text)}</Markdown>
});

class RenderBoundary extends Component<{text:string;children:ReactNode},{failed:boolean}>{
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true}}
 componentDidUpdate(previous:Readonly<{text:string;children:ReactNode}>){if(previous.text!==this.props.text&&this.state.failed)this.setState({failed:false})}
 render(){return this.state.failed?<div className="plain-reply">{this.props.text}</div>:this.props.children}
}
export const RichText=memo(function RichText(props:Parameters<typeof RichTextBody>[0]){
 return <RenderBoundary text={props.text}><RichTextBody {...props}/></RenderBoundary>
});
