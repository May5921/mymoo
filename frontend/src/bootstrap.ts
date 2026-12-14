import {finishSplash} from "./splash";
// Provide modern built-ins before loading React and Markdown dependencies.
if(typeof Object.hasOwn!=="function"){
 Object.defineProperty(Object,"hasOwn",{configurable:true,writable:true,value:(value:object,key:PropertyKey)=>Object.prototype.hasOwnProperty.call(value,key)});
}
if(typeof Array.prototype.at!=="function"){
 Object.defineProperty(Array.prototype,"at",{configurable:true,writable:true,value:function<T>(this:T[],index:number){const len=this.length;let n=Math.trunc(index)||0;if(n<0)n+=len;return n<0||n>=len?undefined:this[n]}});
}
// Keep the static shell visible when a production bundle fails to load.
import("./main").catch((error:unknown)=>{
 finishSplash(true);
 console.error("May startup bundle failed",error);
 const message=document.getElementById("may-startup-message");
 if(message)message.textContent="加载失败，请重试。";
 document.getElementById("may-startup")?.classList.add("failed");
});

// The share worker only handles local share intents and does not cache API data.
if("serviceWorker" in navigator && window.isSecureContext){
 void navigator.serviceWorker.register(new URL("./sw.js",document.baseURI)).catch(error=>console.warn("May share target registration failed",error));
}
