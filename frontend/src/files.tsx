import {FileText,X} from "lucide-react";
export type DocFile={id:string;name:string;size:number;chars:number;truncated:boolean};
export function readAttachment(file:File):Promise<string>{
 if(file.size>4*1024*1024||!file.size)throw Error("文件必须小于 4 MB 且非空");
 return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onerror=()=>reject(Error("无法读取文件"));reader.onload=()=>{const value=String(reader.result||"").split(",")[1];if(value)resolve(value);else reject(Error("无法读取文件"))};reader.readAsDataURL(file)});
}
export function FileCard({file,open,remove}:{file:DocFile;open:()=>void;remove?:()=>void}){
 return <div className="file-card"><button type="button" onClick={open} className="file-card-main"><FileText size={23}/><span><b>{file.name}</b><small>{(file.size/1024).toFixed(1)} KB · {file.truncated?"部分文本":"已提取文本"}</small></span></button>{remove&&<button className="icon" type="button" aria-label="移除文件" onClick={remove}><X size={16}/></button>}</div>
}
