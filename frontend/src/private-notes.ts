export type PrivateNote={title:string;value:string};
export type RequestNote={mode:"private"|"save"|"find";text:string;query:string};
const secret=/\b(?:sk-|tvly-|gh[pousr]_|github_pat_|AIza|AKIA|xox[baprs]-|eyJ[\w-]+\.)[\w.-]+|(?:api[ _-]?key|access[ _-]?token|password|passwd|secret|密钥|密码|口令|令牌|账号|token|bearer)\s*(?:是|为|[:：=]|\s)\s*\S+|-----BEGIN .*PRIVATE KEY|\b[\w.+-]{1,128}@[\w.-]+\.[a-z]{2,}(?:\s|[-:：|,])+\S+|\b(?=[A-Za-z0-9_-]{24,})(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[a-z])[A-Za-z0-9_-]{24,}/i;
export const sensitive=(text:string)=>secret.test(text);
const privateTopic=/私密便签|密钥|密码|口令|账号|账户|api\s*key|令牌|token|\bapi\b/i;
const saving=/帮我记|记下|记住|保存|存到|存入|存一下|替换|更新|修改|换成|新的/;
const looking=/找|查|给我|哪|什么|多少|之前|以前|上次|列出|复制|看看|显示|打开|获取|拿到/;
export function service(text:string){
 const brand=text.match(/deepseek|tavily|openai|github|google|gemini|anthropic|claude|openrouter|groq|moonshot|kimi|zhipu|智谱|qwen|通义|nvidia|huggingface|cloudflare|vercel|supabase|stripe|notion|linear|discord|telegram|aws|azure|cursor|apple|steam|阿里云|腾讯云|硅基流动|华为云|gmail|serper/i);
 return brand?.[0]||(/tvly-/i.test(text)?"Tavily":/gh[pousr]_|github_pat_/i.test(text)?"GitHub":/AIza/i.test(text)?"Google":/AKIA/i.test(text)?"AWS":"");
}
export function noteRequest(input:string):RequestNote|null{
 const t=input.trim(),name=service(t);
 const save=saving.test(t),lookup=looking.test(t);
 const specific=!!name||/私密|密钥|密码|口令|账号|账户|令牌|之前|存过|上次|我的|以前|找一下|找找|给我|复制|保存的|搜索\s*API/i.test(t);
 const data=sensitive(t);
 const accountLine=/(?:账号|帐号|账户|密码|密钥|口令|私钥|api[ _-]?key)[：:=]|(?:密码|口令|密钥)[A-Za-z0-9]{3,}/i.test(t);
 if(data||accountLine||privateTopic.test(t)&&(save||lookup&&specific||/私密便签/.test(t))){
  const token=t.match(/\b(?:sk-|tvly-|ghp_|github_pat_)[\w.-]{8,}/i);
  const question=lookup&&!save&&!token&&/(?:是什么|是多少|在哪里|有哪|哪个|找一下|查一下|看看)/.test(t)&&!/[：:=@]/.test(t);
  const text=question?"":token&&t.split(token[0]).length===2&&!/(账号|密码|口令|https?:|@|\n)/i.test(t)&&!/(?:sk-|tvly-|ghp_|github_pat_)/i.test(t.replace(token[0],""))?token[0]:data||accountLine||save&&(!lookup||/替换|换成|更新为|修改为/.test(t))?t:"";
  return {mode:"private",text,query:name||(!text&&/搜索/.test(t)?"搜索":"")};
 }
 const body=t.match(/^(?:请)?(?:帮我)?(?:(?:记一下|存入便签|存到便签|保存到便签|保存便签)[：:\s]*|便签[：:\s]+)([\s\S]+)/);
 if(body&&body[1].trim())return {mode:"save",text:body[1],query:""};
 if(/便签/.test(t)&&lookup)return {mode:"find",text:"",query:t.replace(/请|帮我|找一下|查一下|找找|搜索|查找|打开|看看|我的|之前|上次|保存|里面|里|关于|给我|的|便签|[：:？?]/g,"").trim()};
 return null;
}
// Only ciphertext and key derivation parameters are persisted, never the passphrase.
const encoder=new TextEncoder();
const bytes=(n:number)=>crypto.getRandomValues(new Uint8Array(n));
const encode=(v:Uint8Array)=>Array.from(v,x=>x.toString(16).padStart(2,"0")).join("");
const decode=(s:string)=>Uint8Array.from(s.match(/../g)||[],x=>parseInt(x,16));
export async function derive(pass:string,salt:string){
 const material=await crypto.subtle.importKey("raw",encoder.encode(pass),"PBKDF2",false,["deriveKey"]);
 return crypto.subtle.deriveKey({name:"PBKDF2",salt:decode(salt),iterations:600000,hash:"SHA-256"},material,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
}
export type Vault={key:CryptoKey;salt:string;raw:string|null;items:PrivateNote[]};
export async function unlock(owner:string,pass:string,raw:string|null):Promise<Vault>{
 const data=raw===null?null:JSON.parse(raw);
 if(raw!==null&&data?.v!==1)throw Error();
 const salt:string=data?data.salt:encode(bytes(16));
 const key=await derive(pass,salt);
 const plain=data?await crypto.subtle.decrypt({name:"AES-GCM",iv:decode(data.iv),additionalData:encoder.encode(owner)},key,decode(data.ct)):null;
 return {key,salt,raw,items:plain?JSON.parse(new TextDecoder().decode(plain)):[]};
}
export async function persist(owner:string,v:Vault,items:PrivateNote[]):Promise<Vault>{
 const iv=bytes(12);
 const ct=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:encoder.encode(owner)},v.key,encoder.encode(JSON.stringify(items)));
 const raw=JSON.stringify({v:1,salt:v.salt,iv:encode(iv),ct:encode(new Uint8Array(ct))});
 const commit=()=>{
  if(localStorage.getItem(owner)!==v.raw)throw Error("conflict");
  localStorage.setItem(owner,raw);
 };
 if(navigator.locks)await navigator.locks.request(owner,commit);else commit();
 return {...v,items,raw};
}
const VAULT_TTL_MS=300000;
let cachedVault:{owner:string;vault:Vault;expires:number}|null=null;
export function getCachedVault(owner:string,raw:string|null):Vault|null{
 if(!cachedVault||cachedVault.owner!==owner)return null;
 if(Date.now()>=cachedVault.expires||cachedVault.vault.raw!==raw){cachedVault=null;return null}
 return cachedVault.vault;
}
export function setCachedVault(owner:string,vault:Vault){
 cachedVault={owner,vault,expires:Date.now()+VAULT_TTL_MS};
}
export function lockVault(owner?:string){
 if(!owner||cachedVault?.owner===owner)cachedVault=null;
}

