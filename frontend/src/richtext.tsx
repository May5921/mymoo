// Keep the large Markdown, KaTeX and highlighting runtime off the initial chat shell.
import {lazy,Suspense,memo,Component,type ReactNode,type ComponentProps} from "react";
export type {Citation} from "./richtext-render";
const Renderer=lazy(()=>import("./richtext-render").then(m=>({default:m.RichText})));
type Props=ComponentProps<typeof Renderer>;
class LoadBoundary extends Component<{text:string;children:ReactNode},{failed:boolean}>{
 state={failed:false};static getDerivedStateFromError(){return {failed:true}}
 render(){return this.state.failed?<div className="plain-reply">{this.props.text}</div>:this.props.children}
}
export const RichText=memo(function RichText(props:Props){
 if(!props.text)return null;
 const fallback=<div className="plain-reply">{props.text}</div>;
 return <LoadBoundary text={props.text}><Suspense fallback={fallback}><Renderer {...props}/></Suspense></LoadBoundary>
});
