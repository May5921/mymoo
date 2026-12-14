/* Only handle incoming share intents. Never cache authentication, chats, or personal data. */
const DB="may-share-inbox-v1",STORE="shares";
function openInbox(){return new Promise((resolve,reject)=>{const req=indexedDB.open(DB,1);req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains(STORE))req.result.createObjectStore(STORE,{keyPath:"id"})};req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error)})}
async function saveShare(item){
 const db=await openInbox();
 try{await new Promise((resolve,reject)=>{const tx=db.transaction(STORE,"readwrite"),store=tx.objectStore(STORE);store.put(item);const scan=store.openCursor();scan.onsuccess=()=>{const c=scan.result;if(c){if(c.value.at<Date.now()-86400000)c.delete();c.continue()}};tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error)})}finally{db.close()}
}
self.addEventListener("install",event=>event.waitUntil(self.skipWaiting()));
self.addEventListener("activate",event=>event.waitUntil(self.clients.claim()));
self.addEventListener("fetch",event=>{
 const route=new URL("share",self.registration.scope);
 if(event.request.method!=="POST"||new URL(event.request.url).pathname!==route.pathname)return;
 event.respondWith((async()=>{
  try{
   const form=await event.request.formData();
   const field=(name,max)=>String(form.get(name)||"").trim().slice(0,max);
   const item={id:crypto.randomUUID(),at:Date.now(),title:field("title",160),text:field("text",12000),url:field("url",2048)};
   if(!item.title&&!item.text&&!item.url)throw Error("empty");
   await saveShare(item);
   return Response.redirect(new URL("./#may-share="+item.id,self.registration.scope).href,303);
  }catch{return new Response("分享接收失败，请重新分享或复制内容到 Memo。",{status:400,headers:{"Content-Type":"text/plain; charset=utf-8","Cache-Control":"no-store"}})}
 })())
});
