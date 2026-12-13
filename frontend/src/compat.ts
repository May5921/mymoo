// Conversation IDs are not authentication tokens. getRandomValues works on HTTP.
export function newId():string{
 const c=globalThis.crypto;
 if(c&&typeof c.randomUUID==="function")return c.randomUUID();
 if(c&&typeof c.getRandomValues==="function"){
  const bytes=c.getRandomValues(new Uint8Array(16));
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const hex=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
  return hex.slice(0,8)+"-"+hex.slice(8,12)+"-"+hex.slice(12,16)+"-"+hex.slice(16,20)+"-"+hex.slice(20);
 }
 // Old WebViews lacking Web Crypto: local record identifiers only.
 return "local-"+Date.now().toString(36)+"-"+Math.random().toString(36).slice(2)+"-"+Math.random().toString(36).slice(2);
}
export const owns=(value:object,key:PropertyKey)=>Object.prototype.hasOwnProperty.call(value,key);
