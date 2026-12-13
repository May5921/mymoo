import {useState,useMemo} from "react";
import DOMPurify from "dompurify";
const policy="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-may-preview'; img-src data:; connect-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'";
const runtime="document.addEventListener('click',function(e){var b=e.target.closest('[data-may-toggle]');if(!b)return;var el=document.getElementById(b.getAttribute('data-may-toggle'));if(el){el.hidden=!el.hidden;b.setAttribute('aria-expanded',String(!el.hidden))}});document.addEventListener('input',function(e){var el=e.target;if(!el.matches('input[data-may-output]'))return;var out=document.getElementById(el.getAttribute('data-may-output'));if(out)out.textContent=el.value});";
export function previewHtml(body:string,interactive:boolean){
 const safe=DOMPurify.sanitize(body,{FORBID_TAGS:["script","iframe","object","embed","link","meta","base","form","svg","math","audio","video"],FORBID_ATTR:["src","srcset","href","action","formaction","ping","poster","background","target","autofocus"],ALLOW_DATA_ATTR:false,ADD_ATTR:["data-may-toggle","data-may-output"],FORBID_CONTENTS:["script","style","iframe","object","embed"]});
 return '<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="'+policy+'"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{font:15px system-ui;margin:16px;overflow-wrap:anywhere}button,input,select{font:inherit}img{max-width:100%}</style></head><body>'+safe+(interactive?'<script nonce="may-preview">'+runtime+'</script>':'')+'</body></html>';
}
export function HtmlPreview({body}:{body:string}){
 const [interactive,setInteractive]=useState(false),[revision,setRevision]=useState(0);
 const doc=useMemo(()=>previewHtml(body,interactive),[body,interactive]);
 return <div className="html-stage"><div className="preview-toolbar"><label><input type="checkbox" checked={interactive} onChange={e=>setInteractive(e.target.checked)}/>交互预览</label><button className="text-link" onClick={()=>setRevision(v=>v+1)}>重置</button></div><iframe key={revision+":"+interactive} title="HTML 预览" className="html-preview" sandbox={interactive?"allow-scripts":""} referrerPolicy="no-referrer" srcDoc={doc}/><p className="muted">支持原生表单控件，以及 May 的折叠和滑块交互。模型提供的脚本不执行。</p></div>
}
