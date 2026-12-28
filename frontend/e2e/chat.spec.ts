import {test,expect} from "@playwright/test";
test.beforeEach(async({page})=>{
 await page.route("**/api/**",async route=>{
  const request=route.request(),path=new URL(request.url()).pathname;
  const data=(value:unknown)=>route.fulfill({json:value});
  if(path==="/api/auth")return data({user:{id:"test",username:"may"},singleUser:true,registration:false});
  if(path==="/api/config")return data({available:true,vision:true,search:true});
  if(path==="/api/capabilities")return data({imageGeneration:false,webRead:true});
  if(path==="/api/threads")return data(request.method()==="POST"?{revision:1}:{revision:0,threads:[]});
  if(path==="/api/artifacts")return data({items:[]});
  if(path==="/api/memory")return data({enabled:false,items:[]});
  if(path==="/api/chat")return route.fulfill({contentType:"application/x-ndjson",body:[
   {type:"status",text:"正在搜索"},
   {type:"sources",items:[{id:"1",title:"测试来源",url:"https://example.com",snippet:"测试摘要",provider:"Test"}]},
   {type:"delta",text:"回答 [1]\n\n\x60\x60\x60python\nprint(1)\n\x60\x60\x60"},
   {type:"component",item:{type:"calculator",title:"费用计算",inputs:[{id:"x",label:"数量",min:1,max:10,step:1,value:2}],expression:{op:"mul",args:[{ref:"x"},3]},unit:"元"}},
   {type:"done"}
  ].map(x=>JSON.stringify(x)).join("\n")+"\n"});
  return route.fulfill({status:404,json:{error:"not mocked"}});
 });
 await page.goto("/");
});
test("personal chat, citation and calculation",async({page})=>{
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await expect(input).toBeVisible();
 await input.fill("测试问题");
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.getByText("回答",{exact:false}).first()).toBeVisible();
 await page.getByRole("button",{name:"查看来源 1"}).click();
 await expect(page.getByRole("dialog",{name:"来源详情"})).toContainText("测试摘要");
 await page.getByRole("dialog",{name:"来源详情"}).getByRole("button",{name:"关闭"}).click();
 await expect(page.getByRole("button",{name:"复制代码"})).toBeVisible();
 await expect(page.locator(".calc-result")).toContainText("6");
 await page.getByRole("slider").fill("5");
 await expect(page.locator(".calc-result")).toContainText("15");
 await page.getByRole("button",{name:"在工作区打开代码"}).click();
 await expect(page.getByRole("textbox",{name:"文档内容"})).toHaveValue("print(1)");
});
test("mobile/desktop drafts do not vanish after reload",async({page})=>{
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await input.fill("未发送草稿");
 await expect(input).toHaveValue("未发送草稿");
 await expect.poll(()=>page.evaluate(()=>Object.keys(localStorage).some(k=>k.startsWith("may:drafts:")&&localStorage.getItem(k)?.includes("未发送草稿")))).toBeTruthy();
 await page.reload();
 await expect(input).toHaveValue("未发送草稿");
});

test("rename and archive history",async({page})=>{
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await input.fill("历史管理测试");
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.getByRole("button",{name:"复制代码"})).toBeVisible();
 const menu=page.getByRole("button",{name:"历史对话",exact:true});
 if(await menu.isVisible())await menu.click();
 await page.getByRole("button",{name:"对话操作 历史管理测试",exact:true}).click();
 await page.getByRole("button",{name:"重命名",exact:true}).click();
 await page.getByRole("textbox",{name:"对话名称"}).fill("新的名字");
 await page.getByRole("dialog",{name:"重命名对话"}).getByRole("button",{name:"保存",exact:true}).click();
 await page.getByRole("button",{name:"对话操作 新的名字",exact:true}).click();
 await page.getByRole("button",{name:"归档对话",exact:true}).click();
 await expect(page.getByRole("button",{name:"对话操作 新的名字",exact:true})).toHaveCount(0);
 await page.getByRole("button",{name:"归档",exact:true}).click();
 await expect(page.getByRole("button",{name:"对话操作 新的名字",exact:true})).toBeVisible();
});

test("opens without secure-context randomUUID or modern Object.hasOwn",async({page})=>{
 await page.addInitScript(()=>{
  Object.defineProperty(Crypto.prototype,"randomUUID",{value:undefined,configurable:true});
  Object.defineProperty(Object,"hasOwn",{value:undefined,configurable:true});
  Object.defineProperty(Array.prototype,"at",{value:undefined,configurable:true});
 });
 await page.reload();
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await expect(input).toBeVisible();
 await input.fill("HTTP 兼容测试");
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.getByRole("button",{name:"复制代码"})).toBeVisible();
});
test("unavailable API shows diagnostic instead of white screen",async({page})=>{
 await page.route("**/api/auth",route=>route.fulfill({status:502,contentType:"text/html",body:"Bad Gateway"}));
 await page.reload();
 await expect(page.getByText("服务接口返回的不是 JSON",{exact:false})).toBeVisible();
 await expect(page.getByRole("button",{name:"重试",exact:true})).toBeVisible();
});
test("malformed history is not silently overwritten",async({page})=>{
 await page.route("**/api/threads",route=>route.fulfill({json:{revision:0,threads:null}}));
 await page.reload();
 await expect(page.getByText("历史接口格式异常",{exact:false})).toBeVisible();
});
test("failed entry bundle keeps visible startup shell",async({page})=>{
 await page.route("**/src/main.tsx*",route=>route.abort());
 await page.reload();
 await expect(page.getByText("加载失败，请重试。",{exact:true})).toBeVisible();
 await expect(page.locator("#may-splash")).toHaveCount(0);
});

test("input preserves indentation, line breaks and IME confirmation",async({page})=>{
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 let sent:any;
 await page.route("**/api/chat",async route=>{sent=route.request().postDataJSON();await route.fulfill({contentType:"application/x-ndjson",body:JSON.stringify({type:"delta",text:"收到"})+"\n"+JSON.stringify({type:"done"})+"\n"})});
 const raw="  第一行\n    第二行\n";
 await input.fill(raw);
 await input.dispatchEvent("compositionstart");
 await input.press("Enter");
 expect(sent).toBeUndefined();
 await input.dispatchEvent("compositionend");
 await input.fill(raw);
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.locator(".user-bubble")).toBeVisible();
 expect(await page.locator(".user-bubble").textContent()).toBe(raw);
 expect(sent.messages.at(-1).content).toBe(raw);
});
test("common LaTeX formats render and code stays literal",async({page})=>{
 await page.route("**/api/chat",route=>route.fulfill({contentType:"application/x-ndjson",body:JSON.stringify({type:"delta",text:"行内 \\(x^2\\)\n\n\\[\\frac{1}{2}\\]\n\n\x60\x60\x60text\n\\(literal\\)\n\x60\x60\x60"})+"\n"+JSON.stringify({type:"done"})+"\n"}));
 await page.getByRole("textbox",{name:"消息",exact:true}).fill("公式");
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.locator(".katex")).toHaveCount(2);
 await expect(page.locator(".code-frame pre")).toContainText("\\(literal\\)");
});


test("opens a fresh chat despite a malformed historical interactive message",async({page})=>{
 const history=[{id:"legacy",title:"历史记录",updated:1,messages:[{id:"old-user",role:"user",content:"旧问题"},{id:"old-reply",role:"assistant",content:"原有回复",components:[{type:"choice",title:"旧组件"}]}]}];
 const writes:unknown[]=[];
 await page.route("**/api/threads",route=>{if(route.request().method()==="POST"){writes.push(route.request().postDataJSON());return route.fulfill({json:{revision:2}})}return route.fulfill({json:{revision:1,threads:history}})});
 await page.reload();
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await expect(page.getByRole("heading",{name:/^(夜深了|早上好|下午好|晚上好)$/})).toBeVisible();
 const menu=page.getByRole("button",{name:"历史对话",exact:true});if(await menu.isVisible())await menu.click();
 await page.getByRole("button",{name:"历史记录",exact:true}).click();
 await expect(page.getByText("原有回复",{exact:true})).toBeVisible();
 await expect(page.getByText("这条消息的部分内容无法显示，原记录仍保留。",{exact:true})).toBeVisible();
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await page.getByRole("button",{name:"新对话",exact:true}).last().click();
 await expect(page.getByRole("heading",{name:/^(夜深了|早上好|下午好|晚上好)$/})).toBeVisible();
 expect(writes).toEqual([]);
});


test("first-paint shell is visible before slow authentication completes",async({page})=>{
 let release!:()=>void;const gate=new Promise<void>(resolve=>{release=resolve});
 await page.route("**/api/auth",async route=>{await gate;await route.fulfill({json:{user:{id:"test",username:"may"},singleUser:true,registration:false}})});
 try{
  await page.reload({waitUntil:"domcontentloaded"});
  await expect(page.locator(".startup-chat")).toBeVisible();
  await expect(page.locator("#may-splash")).toHaveCount(0);
  await expect(page.getByRole("textbox",{name:"连接中，暂不能发送"})).toBeDisabled();
 }finally{release()}
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await expect(page.locator("#may-splash")).toHaveCount(0);
});


test("primary destinations preserve draft and reuse a historical attachment",async({page})=>{
 const file={id:"a".repeat(64),name:"资料.txt",size:1024,chars:10,truncated:false};
 await page.route("**/api/threads",route=>route.fulfill({json:{revision:1,threads:[{id:"source",title:"来源对话",updated:1,messages:[{id:"msg",role:"user",content:"资料",files:[file]}]}]}}));
 await page.reload();
 const input=page.getByRole("textbox",{name:"消息",exact:true});await input.fill("保留草稿");
 const nav=()=>page.getByRole("navigation",{name:"主导航"}).filter({visible:true}).last();
 const openData=async()=>{await page.getByRole("button",{name:"管理中心",exact:true}).click();await page.getByRole("button",{name:"数据管理",exact:false}).click()};
 await openData();await page.getByRole("button",{name:"作品",exact:true}).click();await expect(page.getByRole("region",{name:"作品"})).toBeVisible();
 await page.getByRole("region",{name:"作品"}).getByRole("button",{name:"返回",exact:true}).click();
 await openData();
 await page.route("**/api/assets",route=>route.fulfill({json:{files:[file],images:[],exports:[]}}));
 await page.getByRole("button",{name:"文件",exact:true}).click();await expect(page.getByRole("region",{name:"文件"})).toBeVisible();
 await page.getByRole("textbox",{name:"搜索资料"}).fill("资料.txt");
 await page.getByRole("button",{name:"添加到当前对话 资料.txt",exact:true}).click();
 await expect(input).toHaveValue("保留草稿");await expect(page.locator(".document-tray")).toContainText("资料.txt");
});


test("records supports notes and one plan timeline with direct editor",async({page})=>{
 let items:any[]=[];await page.route("**/api/records**",route=>{const path=new URL(route.request().url()).pathname;if(path.endsWith("/save")){const p=route.request().postDataJSON(),item={...p,id:p.id||String(items.length+1),revision:(p.revision??-1)+1,updated:Date.now()};items=[item,...items.filter(x=>x.id!==item.id)];return route.fulfill({json:item})}if(path.endsWith("/complete")){const p=route.request().postDataJSON(),old=items.find(x=>x.id===p.id);expect(Object.keys(p).sort()).toEqual(["date","done","id","revision"]);expect(p.revision).toBe(old.revision);const item={...old,done:p.done,revision:old.revision+1};items=items.map(x=>x.id===item.id?item:x);return route.fulfill({json:item})}return route.fulfill({json:{items}})});
 await page.getByRole("navigation",{name:"主导航"}).getByRole("button",{name:"Memo",exact:true}).click();
 await page.getByRole("button",{name:"便签",exact:true}).click();
 await expect(page.getByText("还没有笔记",{exact:true})).toBeVisible();await page.getByRole("button",{name:"新建笔记"}).click();await page.getByRole("textbox",{name:"笔记正文"}).fill("测试笔记");await page.getByRole("textbox",{name:"标题"}).fill("笔记标题");await page.getByRole("button",{name:"保存",exact:true}).click();await expect(page.getByText("笔记标题",{exact:true})).toBeVisible();
 await page.getByRole("button",{name:"计划",exact:true}).click();await page.getByRole("button",{name:"新建计划"}).click();await expect(page.getByRole("region",{name:"计划时间线"})).toHaveCount(0);await expect(page.getByRole("button",{name:"新建待办"})).toHaveCount(0);await page.getByRole("textbox",{name:"标题"}).fill("测试任务");await page.getByRole("button",{name:"保存",exact:true}).click();await page.getByRole("button",{name:"完成计划 测试任务"}).click();await expect(page.getByRole("button",{name:"恢复计划 测试任务"})).toBeVisible();
 await page.getByRole("button",{name:"新建计划"}).click();await expect(page.getByRole("button",{name:"新建日程"})).toHaveCount(0);await expect(page.getByLabel("开始时间",{exact:true})).toHaveCount(0);await page.getByRole("button",{name:"添加时间、重复或备注"}).click();await page.getByLabel("开始时间",{exact:true}).fill("09:00");await page.getByRole("textbox",{name:"标题"}).fill("测试日程");await page.getByRole("button",{name:"保存",exact:true}).click();await expect(page.getByText("测试日程",{exact:true})).toBeVisible();
});


test("three original brand destinations and MIO to May and Memo",async({page})=>{
 const item={id:"one",key:"a".repeat(64),title:"测试资讯",summary:"测试摘要",sourceUrl:"https://example.org/article",source:"测试来源",publishedAt:"2026-12-14",category:"科技",cover:""};await page.route("**/api/mio/**",route=>route.fulfill({json:{total:1,items:[item],boards:[{id:"test",title:"测试热榜",items:[item],updated:1,status:"live"}]}}));
 const nav=page.getByRole("navigation",{name:"主导航"}).last();
 await expect(nav.getByRole("button")).toHaveCount(3);for(const [i,name] of ["Memo","May","MIO"].entries()){await expect(nav.getByRole("button").nth(i)).toHaveAccessibleName(name);await expect(nav.getByRole("button").nth(i)).toHaveText("");}await expect(nav.getByRole("button",{name:"May",exact:true})).toHaveAttribute("aria-current","page");
 await page.route("**/api/mio/save",route=>{expect(route.request().postDataJSON()).toEqual({key:item.key});return route.fulfill({json:{id:"saved",kind:"note",title:item.title,body:item.summary,origin:"导入",revision:0,updated:1}})});
 await page.getByRole("textbox",{name:"消息",exact:true}).fill("原有草稿");
 await nav.getByRole("button",{name:"MIO",exact:true}).click();await page.getByRole("button",{name:/测试资讯/}).click();await page.getByRole("button",{name:"问 May"}).click();await expect(page.getByLabel("待发送资料引用")).toContainText("测试资讯");await expect(page.locator(".user-bubble")).toHaveCount(0);await page.getByRole("textbox",{name:"消息",exact:true}).fill("这条测试资讯有什么价值？");const sent=page.waitForRequest(r=>r.url().endsWith("/api/chat")&&r.method()==="POST");await page.getByRole("button",{name:"发送",exact:true}).click();expect((await sent).postDataJSON().messages.at(-1).refs).toEqual([{kind:"article",id:item.key,title:item.title}]);await expect(page.locator(".user-bubble")).toContainText("测试资讯");
 await expect(page.getByRole("button",{name:"返回 MIO",exact:true})).toBeVisible();await page.getByRole("button",{name:"返回 MIO",exact:true}).click();
 await expect(page.getByRole("heading",{name:"测试资讯"})).toBeVisible();await page.getByRole("button",{name:"保存到 Memo"}).click();await expect(page.getByRole("button",{name:"已保存 · 查看",exact:true})).toBeVisible();await page.getByRole("button",{name:"已保存 · 查看",exact:true}).click();await expect(page.getByRole("button",{name:"编辑标题"})).toHaveText("测试资讯");await page.getByRole("button",{name:"编辑标题"}).click();await expect(page.getByRole("textbox",{name:"标题"})).toHaveValue("测试资讯");
});


test("personal space lists server assets without requiring a source conversation",async({page})=>{
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 const id="a".repeat(64);
 await page.route("**/api/assets",route=>route.fulfill({json:{files:[{id,name:"独立资料.txt",size:10,chars:5,truncated:false}],images:[{id:"b".repeat(64)}],exports:[{id:"c".repeat(64),name:"报告.pdf",size:20,updated:1}]}}));
 await page.route("**/api/files/"+id,route=>route.fulfill({json:{text:"文本内容",truncated:false}}));
 const openData=async()=>{await page.getByRole("button",{name:"管理中心",exact:true}).click();await page.getByRole("button",{name:"数据管理",exact:false}).click()};await openData();
 const space=page.getByRole("region",{name:"设置"});for(const name of ["文件","图片","作品"])await expect(space.getByRole("button",{name,exact:true})).toBeVisible();
 await space.getByRole("button",{name:"文件",exact:true}).click();await page.getByRole("button",{name:/独立资料.txt/}).first().click();
 await expect(page.getByText("文本内容",{exact:true})).toBeVisible();await page.getByRole("button",{name:"返回列表"}).click();
 await expect(page.getByRole("link",{name:"下载 报告.pdf"})).toBeVisible();await page.getByRole("button",{name:"返回对话"}).click();
 await openData();await space.getByRole("button",{name:"图片",exact:true}).click();
 await expect(page.getByText("已保存图片",{exact:true})).toBeVisible();await expect(page.getByText("独立资料.txt",{exact:true})).toHaveCount(0);
});


test("MIO interest description persists and article feedback hides a source",async({page})=>{
 let brief="",hidden=false;const item={id:"one",key:"a".repeat(64),title:"开源资讯",summary:"真实摘要",sourceUrl:"https://example.org/article",source:"测试来源",publishedAt:"2026-12-14",category:"AI",cover:""};
 await page.route("**/api/mio/**",route=>{const path=new URL(route.request().url()).pathname;if(path.endsWith("/preferences")){if(route.request().method()==="POST")brief=route.request().postDataJSON().brief;return route.fulfill({json:{brief,revision:1,votes:{}}})}if(path.endsWith("/feedback")){hidden=route.request().postDataJSON().vote==="hide";return route.fulfill({json:{brief,revision:1,votes:{}}})}return route.fulfill({json:{total:hidden?0:1,items:hidden?[]:[item],selection:brief?"ai":"source"}})});
 await page.getByRole("navigation",{name:"主导航"}).getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:"观察",exact:true}).click();await page.getByRole("button",{name:"定制兴趣",exact:true}).click();const input=page.getByRole("textbox",{name:"我的信息偏好"});await input.fill("喜欢开源项目");
 await page.getByRole("button",{name:"保存",exact:true}).click();await expect(page.locator(".mio-discover-toolbar")).toContainText("May 观察");
 expect(brief).toBe("喜欢开源项目");await page.getByRole("button",{name:/开源资讯/}).click();
 await page.locator(".mio-reader-more > summary").click();
 await page.getByRole("button",{name:"不感兴趣",exact:true}).click();await expect(page.getByText("已减少类似内容",{exact:false})).toBeVisible();await expect(page.getByRole("button",{name:/开源资讯/})).toHaveCount(0);
 await page.getByRole("button",{name:"撤销",exact:true}).click();await expect(page.getByRole("button",{name:/开源资讯/})).toBeVisible();
});


test("conversation history remains searchable without a duplicated Memo review tab",async({page})=>{
 await page.route("**/api/records",r=>r.fulfill({json:{items:[]}}));
 const input=page.getByRole("textbox",{name:"消息",exact:true});await input.fill("回顾验收问题");await page.getByRole("button",{name:"发送",exact:true}).click();await expect(page.locator(".markdown").first()).toContainText("回答");
 await input.fill("同一会话的第二个问题");await page.getByRole("button",{name:"发送",exact:true}).click();await expect(page.locator(".markdown").last()).toContainText("回答");
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();await expect(page.getByRole("button",{name:"回顾",exact:true})).toHaveCount(0);
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"May",exact:true}).click();
 await page.route("**/api/assets/search",r=>{const q=r.request().postDataJSON().query;return r.fulfill({json:{items:q.includes("回顾验收问题")?[{kind:"chat",id:"unused",title:"回顾验收问题",excerpt:"回答"}]:[]}})});
 const opener=page.getByRole("button",{name:"历史对话",exact:true});if(await opener.isVisible())await opener.click();
 const history=page.locator(".history-title").filter({hasText:"回顾验收问题"});await expect(history).toHaveCount(1);await history.click();
 await expect(page.locator(".user-bubble").first()).toContainText("回顾验收问题");await expect(page.locator(".user-bubble").last()).toContainText("第二个问题");
});

test("theme selection persists and applies across May Memo and MIO",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 await page.route("**/api/records",r=>r.fulfill({json:{items:[]}}));
 await page.route("**/api/mio/**",r=>r.fulfill({json:{items:[],boards:[],total:0,brief:"",revision:0,votes:{}}}));
 const root=page.locator("html"),entry=page.getByRole("button",{name:"主题颜色",exact:true});
 await expect(root).toHaveAttribute("data-may-theme","mono");
 const show=async()=>{await page.getByRole("button",{name:"管理中心",exact:true}).click();await expect(entry).toBeVisible();await entry.click()};
 await show();
 const dialog=page.getByRole("dialog",{name:"主题颜色",exact:true});
 await dialog.getByRole("button",{name:"淡紫主题"}).click();
 await expect(root).toHaveAttribute("data-may-theme","purple");
 await expect(dialog.getByRole("button",{name:"淡紫主题"})).toHaveAttribute("aria-pressed","true");
 await dialog.getByRole("button",{name:"关闭主题颜色"}).click();
 await page.getByRole("region",{name:"设置"}).getByRole("button",{name:"返回",exact:true}).click();
 await page.getByRole("textbox",{name:"消息",exact:true}).fill("主题测试");
 await expect(page.getByRole("button",{name:"发送",exact:true})).toHaveCSS("background-color","rgb(118, 83, 166)");
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 await page.getByRole("button",{name:"便签",exact:true}).click();
 await expect(page.getByRole("button",{name:"新建笔记",exact:true})).toHaveCSS("background-color","rgb(234, 221, 255)");
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await expect(page.locator(".mio-tabs button.current")).toHaveCSS("color","rgb(118, 83, 166)");
 await page.reload();await expect(root).toHaveAttribute("data-may-theme","purple");
 await show();await dialog.getByRole("button",{name:"默认主题"}).click();
 await expect(root).toHaveAttribute("data-may-theme","mono");
});

test("MIO native back returns from article to unified trends to May",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 const items=Array.from({length:7},(_,i)=>({id:String(i),title:"榜单条目 "+(i+1),summary:"真实测试摘要",sourceUrl:"https://example.org/"+i,source:"测试榜单",publishedAt:"",category:"热榜",cover:""}));
 await page.route("**/api/mio/**",r=>r.fulfill({json:{total:items.length,items,boards:[{id:"test",title:"测试榜单",items,updated:1,status:"live"}],brief:"",revision:0,votes:{}}}));
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:"趋势",exact:true}).click();
 await page.getByRole("button",{name:/榜单条目 6/}).click();
 
 await expect(page.locator(".mio-reader h1")).toHaveText("榜单条目 6");
 await page.goBack();await expect(page.getByRole("button",{name:/榜单条目 6/})).toBeVisible();
 await page.goBack();await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
});
test("MIO does not disguise a legacy feed as a public leaderboard",async({page})=>{
 await page.route("**/api/mio/**",r=>r.fulfill({json:{total:1,items:[{id:"old",title:"旧版资讯",summary:"",publishedAt:"",source:"测试来源",sourceUrl:"https://example.org/old",category:"",cover:""}]}}));
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:"趋势",exact:true}).click();
 await expect(page.getByRole("alert")).toContainText("旧版信息流接口");
 await expect(page.getByText("旧版资讯",{exact:true})).toHaveCount(0);
});

test("account login and invited registration entry",async({page})=>{
 await page.route("**/api/auth",route=>route.fulfill({json:{user:null,singleUser:false,registration:true,inviteRequired:true}}));
 await page.route("**/api/register",route=>route.fulfill({json:{user:{id:"test",username:"newuser"}}}));
 await page.reload();
 await expect(page.getByRole("heading",{name:"欢迎来到 May"})).toBeVisible();
 await page.getByRole("button",{name:"创建账号",exact:true}).click();
 await page.getByLabel("用户名").fill("newuser");
 await page.getByLabel("密码",{exact:true}).fill("new-password");
 await page.getByLabel("确认密码").fill("wrong-password");
 await page.getByLabel("邀请码").fill("test-invite");
 await page.getByRole("button",{name:"注册",exact:true}).click();
 await expect(page.getByRole("alert")).toContainText("两次输入的密码不一致");
 await page.getByLabel("确认密码").fill("new-password");
 await page.getByRole("button",{name:"注册",exact:true}).click();
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
});

test("watch inbox displays reminders and possible evidence separately",async({page})=>{
 const now=Math.floor(Date.now()/1000);
 let unread=2;
 const tasks=[{id:"reminder",title:"提交报告",query:"",interval:"once",active:0,next_due:now,last_checked:now,status:"delivered"},{id:"watch",title:"版本发布",query:"版本更新",criterion:"正式发布新版本",interval:"daily",active:0,next_due:now,last_checked:now,status:"matched"}];
 const events=[{id:"r",task_id:"reminder",created:now,kind:"reminder",items:[],read:false},{id:"w",task_id:"watch",created:now,kind:"matched",items:[{title:"版本发布公告",url:"https://example.org/release",snippet:"正式发布",date:"2026-12-14",provider:"test"}],read:false}];
 const data=()=>({tasks,events,unread,available:true,remindersAvailable:true});
 await page.route("**/api/watch",r=>r.fulfill({json:data()}));
 await page.route("**/api/watch/status",r=>r.fulfill({json:{unread}}));
 await page.route("**/api/watch/change",r=>{if(r.request().postDataJSON().action==="read_all"){unread=0;events.forEach(x=>x.read=true)}return r.fulfill({json:data()})});
 await page.getByRole("button",{name:"管理中心",exact:true}).click();
 await page.getByRole("button",{name:/持续关注/}).click();
 const screen=page.getByRole("region",{name:"持续关注"});
 await expect(screen.getByText("提交报告 · 时间提醒")).toBeVisible();
 await expect(screen.getByText("版本发布 · 可能满足条件")).toBeVisible();
 await expect(screen.getByRole("link",{name:"版本发布公告"})).toHaveAttribute("href","https://example.org/release");
 await screen.getByRole("button",{name:"全部已读"}).click();
 await expect(screen.getByRole("button",{name:"全部已读"})).toHaveCount(0);
 await screen.getByRole("button",{name:"返回",exact:true}).click();
 const hub=page.getByRole("region",{name:"设置"});await expect(hub.getByRole("button",{name:/任务与持续关注/})).toBeVisible();
 await hub.getByRole("button",{name:/本机保险箱/}).click();await page.getByRole("dialog",{name:"私密便签"}).getByRole("button",{name:"关闭",exact:true}).click();await expect(hub.getByRole("button",{name:/任务与持续关注/})).toBeVisible();
 await hub.getByRole("button",{name:"返回",exact:true}).click();await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
});

test("MIO compact overview and cached refresh keep content visible",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 const make=(id:string)=>Array.from({length:8},(_,i)=>({id:id+i,title:id+" 条目 "+(i+1),summary:"摘要",sourceUrl:"https://example.org/"+id+i,source:id,publishedAt:"",category:"热榜",cover:""}));
 const a=make("A"),b=make("B");
 let hold=false;let release:()=>void=()=>{};const gate=new Promise<void>(resolve=>release=resolve);
 await page.route("**/api/mio/**",async r=>{
   const p=new URL(r.request().url()).pathname;
   if(p.endsWith("/preferences"))return r.fulfill({json:{brief:"",revision:0,votes:{}}});
   if(p.endsWith("/discover/1"))return r.fulfill({json:{total:1,items:[a[0]],selection:"source"}});
   if(hold)await gate;
   return r.fulfill({json:{total:16,items:[...a,...b],boards:[{id:"a",title:"A 榜",items:a,updated:Date.now()/1000,status:"live"},{id:"b",title:"B 榜",items:b,updated:Date.now()/1000,status:"stale"}]}});
 });
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:"趋势",exact:true}).click();
 const grid=page.locator(".mio-unified-trends");
 await expect(grid.locator(".mio-rank-item")).toHaveCount(16);
 await expect(grid.getByRole("button",{name:/B 条目 1/})).toContainText("上次榜单");
 await expect(grid.locator(".mio-rank-item").nth(0)).toContainText("A 条目 1");await expect(grid.locator(".mio-rank-item").nth(1)).toContainText("B 条目 1");
 await grid.getByRole("button",{name:/A 条目 1/}).click();await expect(page.locator(".mio-reader h1")).toHaveText("A 条目 1");
 await page.getByRole("button",{name:"返回信息流"}).click();
 hold=true;await page.getByRole("button",{name:"刷新信息流",exact:true}).click();await expect(page.getByText("正在刷新信息流…",{exact:true})).toBeVisible();await expect(grid.locator(".mio-rank-item")).toHaveCount(16);
 release();
 await expect(page.getByRole("button",{name:"刷新信息流",exact:true})).toBeEnabled();await expect(page.getByText("刷新完成，部分来源暂不可用，已保留可用结果",{exact:true})).toBeVisible();
});

test("MIO read later and history stay separate from Memo",async({page})=>{
 const item={id:"shelf-test",key:"a".repeat(64),title:"值得稍后阅读",summary:"内容摘要",source:"测试来源",sourceUrl:"https://example.org/article",publishedAt:"",category:"生活",cover:""};
 let later=false,opened=false,historyEnabled=true,memoWrites=0;
 await page.route("**/api/records/save",route=>{memoWrites++;return route.fulfill({json:{id:"note"}})});
 await page.route("**/api/mio/**",route=>{
   const path=new URL(route.request().url()).pathname;
   if(path.endsWith("/save")){memoWrites++;return route.fulfill({json:{id:"note"}})}
   if(path.endsWith("/preferences"))return route.fulfill({json:{brief:"",revision:0,votes:{}}});
   if(path.includes("/read/"))return route.fulfill({json:{mode:"extracted",body:"文章正文"}});
   if(path.endsWith("/library")){
     if(route.request().method()==="POST"){
       const p=route.request().postDataJSON();
       if(p.action==="open"&&historyEnabled)opened=true;
       if(p.action==="save")later=true;
       if(p.action==="remove")later=false;
       if(p.action==="clear_history")opened=false;
       if(p.action==="settings")historyEnabled=p.historyEnabled;
       return route.fulfill({json:{later,historyEnabled,ok:true}});
     }
     const row={...item,later,savedAt:Date.now(),openedAt:Date.now()};
     return route.fulfill({json:{later:later?[row]:[],history:opened?[row]:[],historyEnabled,saveLimit:200}});
   }
   return route.fulfill({json:{total:1,items:[item],boards:[{id:"shelf",title:"测试榜",items:[item],updated:Date.now()/1000,status:"live"}]}});
 });
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:/值得稍后阅读/}).click();
 await page.locator(".mio-reader-more > summary").click();
 await page.getByRole("button",{name:"稍后阅读",exact:true}).click();
 await expect(page.getByRole("button",{name:"取消稍后阅读",exact:true})).toHaveAttribute("aria-pressed","true");
 await page.getByRole("button",{name:"返回信息流",exact:true}).click();
 await page.getByRole("button",{name:"我的阅读",exact:true}).click();
 const shelf=page.getByRole("region",{name:"我的阅读"});
 await expect(shelf.getByRole("button",{name:/值得稍后阅读/}).first()).toBeVisible();
 await shelf.getByRole("button",{name:"浏览历史",exact:true}).click();
 await expect(shelf.getByRole("button",{name:/值得稍后阅读/}).first()).toBeVisible();
 await shelf.getByRole("checkbox",{name:"记录浏览历史"}).click();
 await expect(shelf.getByRole("checkbox",{name:"记录浏览历史"})).not.toBeChecked();
 expect(memoWrites).toBe(0);
});

test("Memo pins and filters notes, imports text without AI",async({page})=>{
 let items:any[]=[{id:"note1",revision:0,updated:1,kind:"note",title:"旧笔记",body:"已有正文",origin:"手动",date:"",time:"",end_time:"",done:false,tags:["学习"]}];
 await page.route("**/api/records**",route=>{const path=new URL(route.request().url()).pathname;if(path.endsWith("/save")){const p=route.request().postDataJSON(),item={...p,id:p.id||"note"+(items.length+1),revision:(p.revision??-1)+1,updated:Date.now()};items=[item,...items.filter(x=>x.id!==item.id)];return route.fulfill({json:item})}return route.fulfill({json:{items}})});
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 await page.getByRole("button",{name:"便签",exact:true}).click();
 await page.getByRole("button",{name:/旧笔记/}).click();
 await page.locator(".memo-note-more summary").click();
 await page.getByRole("button",{name:"置顶",exact:true}).click();
 await page.locator(".memo-note-more summary").click();
 await expect(page.getByRole("button",{name:"取消置顶",exact:true})).toBeVisible();
 await page.locator(".memo-note-more summary").click();
 await page.getByRole("button",{name:"返回",exact:true}).click();
 await page.getByRole("button",{name:"学习",exact:true}).click();
 await expect(page.getByRole("button",{name:/旧笔记/})).toBeVisible();
 await page.getByRole("button",{name:"全部",exact:true}).click();
 await page.getByRole("button",{name:"新建笔记",exact:true}).click();const chooser=page.waitForEvent("filechooser");await page.getByRole("button",{name:"导入笔记",exact:true}).click();await (await chooser).setFiles({name:"导入测试.md",mimeType:"text/markdown",buffer:Buffer.from("记录测试正文")});
 await expect(page.getByRole("textbox",{name:"笔记正文"})).toHaveValue("记录测试正文");
 await page.getByRole("textbox",{name:"笔记标签"}).fill("工作、生活");
 await page.getByRole("button",{name:"保存",exact:true}).click();
 await expect(page.getByRole("button",{name:/导入测试/})).toBeVisible();
 expect(items.find(x=>x.title==="导入测试").tags).toEqual(["工作","生活"]);
});

test("Memo and MIO expose contextual tools inline without drawers or extra tabs",async({page})=>{
 await page.route("**/api/records**",r=>r.fulfill({json:{items:[]}}));
 await page.route("**/api/mio/**",r=>r.fulfill({json:{items:[],boards:[],total:0,brief:"",votes:{}}}));
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 for(const name of ["日记","计划","便签"])await expect(page.getByRole("button",{name,exact:true})).toBeVisible();
 await expect(page.locator(".memo-tabs button")).toHaveCount(3);
 const memo=page.getByRole("region",{name:"Memo",exact:true});
 await page.getByRole("button",{name:"便签",exact:true}).click();
 await expect(memo.getByRole("button",{name:"导入笔记",exact:true})).toHaveCount(0);
 await expect(memo.getByRole("button",{name:"备份全部记录",exact:true})).toHaveCount(0);
 await page.getByRole("button",{name:"计划",exact:true}).click();
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 for(const name of ["趋势","观察"])await expect(page.getByRole("button",{name,exact:true})).toBeVisible();
 await expect(page.locator(".mio-tabs button")).toHaveCount(2);
 await expect(page.getByRole("button",{name:"观察",exact:true})).toHaveAttribute("aria-pressed","true");
 await expect(page.getByRole("button",{name:"推荐",exact:true})).toHaveCount(0);
 const mio=page.getByRole("region",{name:"MIO",exact:true});
 await expect(mio.getByRole("button",{name:"定制兴趣",exact:true})).toBeVisible();
 await expect(mio.getByRole("button",{name:"刷新信息流",exact:true})).toBeVisible();
 await expect(page.locator(".module-drawer")).toHaveCount(0);
});

test("MIO search morph expands left in the same header and restores Discover",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 await page.setViewportSize({width:page.viewportSize()!.width,height:480});
 const item={id:"one",key:"a".repeat(64),title:"精选文章",summary:"摘要",sourceUrl:"https://example.org/a",source:"来源",publishedAt:"",category:"开源",cover:""};
 const hit={...item,id:"search",key:"b".repeat(64),title:"搜索结果文章"};
 const rows=Array.from({length:8},(_,i)=>({...item,id:"one"+i,key:String(i).repeat(64),title:i?"精选文章 "+i:"精选文章",summary:"可读摘要。".repeat(40)}));
 await page.route("**/api/mio/**",r=>{const p=new URL(r.request().url()).pathname;if(p.endsWith("/preferences"))return r.fulfill({json:{brief:"开源",revision:1,votes:{}}});if(p.endsWith("/search"))return r.fulfill({json:{items:[hit],total:1}});return r.fulfill({json:{items:rows,total:8,selection:"personal"}})});
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 const mio=page.getByRole("region",{name:"MIO",exact:true}),form=mio.locator(".mio-morph-search"),header=mio.locator("header");
 await expect(mio.getByRole("button",{name:/精选文章/}).first()).toBeVisible();
 const before=await form.boundingBox(),height=(await header.boundingBox())!.height;
 const content=mio.locator(".workspace-content");await content.evaluate(e=>{e.scrollTop=240});const origin=await content.evaluate(e=>e.scrollTop);expect(origin).toBeGreaterThan(0);
 await expect(mio.getByRole("textbox",{name:"搜索互联网"})).toHaveCount(0);
 await mio.getByRole("button",{name:"搜索",exact:true}).click();
 const input=mio.getByRole("textbox",{name:"搜索互联网"});
 await expect(input).toBeFocused();
 await expect(mio.locator(".mio-header-brand")).toHaveCSS("opacity","0");
 const after=await form.boundingBox();
 expect(after!.width).toBeGreaterThan(before!.width*3);
 expect(after!.x+after!.width).toBeLessThanOrEqual((await header.boundingBox())!.x+(await header.boundingBox())!.width);
 expect(after!.x+after!.width).toBeGreaterThanOrEqual(before!.x+before!.width);
 expect((await header.boundingBox())!.height).toBe(height);
 await input.fill("开源工具");await input.press("Enter");
 await expect(mio.getByRole("button",{name:/搜索结果文章/})).toBeVisible();
 await mio.getByRole("button",{name:"关闭搜索",exact:true}).click();
 await expect(mio.getByRole("button",{name:/精选文章/}).first()).toBeVisible();
 await expect(mio.locator(".mio-header-brand")).toHaveCSS("opacity","1");
 await expect.poll(()=>content.evaluate(e=>e.scrollTop)).toBe(origin);
 await expect(mio.getByRole("textbox",{name:"搜索互联网"})).toHaveCount(0);
});
test("MIO interest expands inline, keeps tabs and feed, and collapses after save",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 let brief="开源";const item={id:"one",title:"精选条目",summary:"摘要",sourceUrl:"https://example.org/a",source:"来源",publishedAt:"",category:"开源",cover:""};
 await page.route("**/api/mio/**",r=>{const p=new URL(r.request().url()).pathname;if(p.endsWith("/preferences")){if(r.request().method()==="POST")brief=r.request().postDataJSON().brief;return r.fulfill({json:{brief,revision:1,votes:{}}})}return r.fulfill({json:{items:[item],total:1,selection:"personal"}})});
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 const mio=page.getByRole("region",{name:"MIO",exact:true});
 await mio.getByRole("button",{name:"定制兴趣",exact:true}).click();
 const panel=mio.getByRole("region",{name:"定制兴趣",exact:true});
 await expect(panel).toBeVisible();await expect(mio.getByRole("button",{name:"趋势",exact:true})).toBeVisible();
 await expect(mio.getByRole("button",{name:/精选条目/})).toBeVisible();
 await panel.getByRole("textbox",{name:"我的信息偏好"}).fill("开源与设计");
 await panel.getByRole("button",{name:"保存",exact:true}).click();
 await expect(panel).toHaveCount(0);
 expect(brief).toBe("开源与设计");
 await expect(mio.getByRole("button",{name:"定制兴趣",exact:true})).toBeVisible();
});

test("MIO inline preferences cancel without extra confirmation and keep a single entry point",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 let writes=0;
 await page.route("**/api/mio/**",r=>{const p=new URL(r.request().url()).pathname;if(p.endsWith("/preferences")){if(r.request().method()==="POST")writes++;return r.fulfill({json:{brief:"开源",revision:1,votes:{}}})}return r.fulfill({json:{items:[],total:0,selection:"personal",empty_reason:"no_match"}})});
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 const mio=page.getByRole("region",{name:"MIO",exact:true});
 await expect(mio.getByRole("button",{name:"定制兴趣",exact:true})).toHaveCount(1);
 await expect(mio.getByRole("button",{name:"刷新信息流",exact:true})).toHaveCount(1);
 await expect(mio.getByRole("button",{name:"调整兴趣",exact:true})).toHaveCount(0);
 await mio.getByRole("button",{name:"定制兴趣",exact:true}).click();
 const panel=mio.getByRole("region",{name:"定制兴趣",exact:true});
 await panel.getByRole("textbox",{name:"我的信息偏好"}).fill("英语");
 let dialogs=0;page.on("dialog",async d=>{dialogs++;await d.dismiss()});
 await panel.getByRole("button",{name:"取消",exact:true}).click();
 await expect(panel).toHaveCount(0);expect(dialogs).toBe(0);expect(writes).toBe(0);
 await mio.getByRole("button",{name:"定制兴趣",exact:true}).click();
 await expect(panel.getByRole("textbox",{name:"我的信息偏好"})).toHaveValue("开源");
});


test("external agent diary read is opt-in and can be removed without revoking writes",async({page})=>{
 const items:any[]=[{id:"legacy",label:"Old",prefix:"safe…",created:1,lastUsed:0,diaryRead:true}];
 const created:unknown[]=[];
 await page.route("**/api/mcp/tokens",async route=>{
  if(route.request().method()==="GET")return route.fulfill({json:{scopeVersion:1,items}});
  const data=route.request().postDataJSON();
  if(data.action==="create"){created.push(data);const item={id:"new",label:data.label,prefix:"safe…",created:2,lastUsed:0,diaryRead:data.diaryRead};items.push(item);return route.fulfill({json:{...item,token:"mymoo_mcp_test"}})}
  if(data.action==="restrict_diary_read"){items.find(x=>x.id===data.id).diaryRead=false;return route.fulfill({json:{ok:true}})}
  return route.fulfill({status:400,json:{error:"unexpected"}});
 });
 await page.getByRole("button",{name:"管理中心",exact:true}).click();
 await page.getByRole("button",{name:/外部 Agent（MCP）/}).click();
 const opt=page.getByRole("checkbox",{name:/允许读取全部日记正文/});
 await expect(opt).not.toBeChecked();
 await page.getByRole("button",{name:"创建令牌"}).click();
 await expect(page.locator(".mcp-secret")).toContainText("仅写入");
 expect(created).toEqual([{action:"create",label:"Muse",diaryRead:false}]);
 const old=page.locator(".mcp-row").filter({hasText:"Old"});
 await expect(old).toContainText("可读全部日记正文及写入");
 page.once("dialog",d=>d.accept());
 await old.getByRole("button",{name:"取消读取"}).click();
 await expect(old).toContainText("仅写入");
 await expect(old.getByRole("button",{name:"撤销 Old"})).toBeVisible();
 await expect(old.getByRole("button",{name:"取消读取"})).toHaveCount(0);
});

test("task center restores an interrupted task even when the original conversation was not synced",async({page})=>{
 const task={id:"a".repeat(32),threadId:"lost-thread",messageId:"previous",title:"继续整理任务",status:"ready",runs:1,updated:Math.floor(Date.now()/1000),result:"第一步已确认",steps:[{name:"设置提醒",status:"completed",receipt:{label:"已设置提醒 · 第一步"}}],canResume:true};
 await page.route("**/api/watch",r=>r.fulfill({json:{tasks:[],events:[],unread:0,available:true}}));
 await page.route("**/api/agent/tasks",r=>r.fulfill({json:{items:[task]}}));
 let resumed=false;
 await page.route("**/api/chat",r=>{const body=r.request().postDataJSON();expect(body.thread_id).toBe(task.threadId);expect(body.resume.taskId).toBe(task.id);resumed=true;return r.fulfill({contentType:"application/x-ndjson",body:[{type:"delta",text:"任务恢复完成"},{type:"done",reason:"completed"}].map(x=>JSON.stringify(x)).join("\n")+"\n"})});
 await page.getByRole("button",{name:"管理中心",exact:true}).click();
 await page.getByRole("button",{name:/任务与持续关注/}).click();
 await page.getByRole("button",{name:"执行任务",exact:true}).click();
 await expect(page.getByText("已设置提醒 · 第一步",{exact:false})).toBeVisible();
 await page.getByRole("button",{name:"继续原任务",exact:true}).click();
 await expect(page.getByText("任务恢复完成",{exact:false})).toBeVisible();
 expect(resumed).toBeTruthy();
});


test("voice failure is durable and tool capability is explicit",async({page})=>{
 await page.addInitScript(()=>{
  class RejectedRecognition {onerror:any;onend:any;lang="";interimResults=false;start(){setTimeout(()=>this.onerror?.({error:"not-allowed"}),60)}abort(){this.onend?.()}}
  Object.defineProperty(window,"SpeechRecognition",{value:RejectedRecognition,configurable:true});
  window.confirm=()=>true;
 });
 await page.reload();await page.getByRole("button",{name:"语音输入",exact:true}).click();
 await expect(page.getByRole("status").filter({hasText:"麦克风权限未获准"})).toBeVisible();
 await page.getByRole("button",{name:"添加内容或工具"}).click();
 await expect(page.getByRole("status").filter({hasText:"麦克风权限未获准"})).toBeVisible();
 await page.getByRole("button",{name:"关闭语音提示"}).click();await expect(page.getByText("麦克风权限未获准",{exact:false})).toHaveCount(0);
});


test("MIO following shows durable toggle and reopens with current state",async({page})=>{
 const item={id:"follow",key:"b".repeat(64),title:"明确关注状态",summary:"摘要",source:"示例来源",sourceUrl:"https://example.org/article",publishedAt:"",category:"科技",cover:""};
 let followed=false;const sources=()=>followed?[{source:"example.org",label:"example.org"}]:[];
 await page.route("**/api/mio/**",r=>{const path=new URL(r.request().url()).pathname;
  if(path.endsWith("/following"))return r.fulfill({json:{sources:sources(),items:[]}});
  if(path.endsWith("/library")&&r.request().method()==="POST"){const p=r.request().postDataJSON();if(p.action==="follow")followed=true;else if(p.action==="unfollow")followed=false;return r.fulfill({json:{sources:sources(),later:false}})}
  if(path.includes("/read/"))return r.fulfill({json:{mode:"extracted",body:"来源正文"}});
  return r.fulfill({json:{items:[item],total:1,boards:[],brief:"",revision:0}});
 });
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:/明确关注状态/}).click();
 await page.locator(".mio-reader-more > summary").click();
 await page.getByRole("button",{name:"关注来源",exact:true}).click();await expect(page.getByRole("button",{name:"已关注来源 · 取消"})).toHaveAttribute("aria-pressed","true");
 await page.getByRole("button",{name:"返回信息流"}).click();await page.getByRole("button",{name:/明确关注状态/}).click();await page.locator(".mio-reader-more > summary").click();await expect(page.getByRole("button",{name:"已关注来源 · 取消"})).toBeVisible();
 await page.getByRole("button",{name:"已关注来源 · 取消"}).click();await expect(page.getByRole("button",{name:"关注来源",exact:true})).toHaveAttribute("aria-pressed","false");
});


test("Now signal expiry is visible and a slow link cannot hijack later navigation",async({page})=>{
 const stale={key:"a".repeat(64),title:"缓存已过期资讯",source:"示例",sourceUrl:"https://example.org/stale"};
 const slow={key:"b".repeat(64),title:"较慢资讯",source:"示例",sourceUrl:"https://example.org/slow"};
 await page.route("**/api/brief",r=>r.fulfill({json:{plans:[],latestDiary:null,signals:[stale,slow],focus:[]}}));
 await page.route("**/api/records",r=>r.fulfill({json:{items:[]}}));
 await page.route("**/api/mio/article/"+stale.key,r=>r.fulfill({status:404,json:{error:"资讯已过期，请返回信息流刷新"}}));
 let release:()=>void=()=>{};const gate=new Promise<void>(r=>release=r);
 await page.route("**/api/mio/article/"+slow.key,async r=>{await gate;return r.fulfill({json:{...slow,id:"slow",summary:"摘要",publishedAt:"",category:"",cover:""}})});
 await page.reload();const now=page.getByLabel("此刻");
 await now.getByRole("button",{name:/缓存已过期资讯/}).click();
 const failure=now.getByRole("alert");await expect(failure).toContainText("资讯已过期");
 await expect(failure.getByRole("link",{name:"打开原文"})).toHaveAttribute("href",stale.sourceUrl);
 await expect(failure.getByRole("button",{name:"查看信息流"})).toBeVisible();
 await expect(page.getByRole("region",{name:"MIO",exact:true})).toHaveCount(0);
 await now.getByRole("button",{name:/较慢资讯/}).click();
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 release();await expect(page.getByRole("region",{name:"Memo",exact:true})).toBeVisible();
 await expect(page.getByRole("heading",{name:slow.title,exact:true})).toHaveCount(0);
});


test("ordinary approval is inline only while destructive action has exactly one modal",async({page})=>{
 let index=0,cancelled=0;
 await page.route("**/api/chat",r=>{const label=++index===1?"新建笔记":"删除记录";const body=[{type:"confirmation_required",item:{token:"token-"+index,label,preview:JSON.stringify({目标:"测试内容"})}},{type:"delta",text:"等待确认"},{type:"done",reason:"awaiting_approval"}].map(x=>JSON.stringify(x)).join("\n")+"\n";return r.fulfill({contentType:"application/x-ndjson",body})});
 await page.route("**/api/confirmations/resolve",r=>{expect(r.request().postDataJSON().decision).toBe("cancel");cancelled++;return r.fulfill({json:{cancelled:true}})});
 const input=page.getByRole("textbox",{name:"消息",exact:true}),dialog=page.getByRole("dialog",{name:"确认操作"});
 await input.fill("第一项测试");await page.getByRole("button",{name:"发送",exact:true}).click();await expect(dialog).toHaveCount(1);await expect(dialog).toHaveClass(/confirmation-inline/);
 await dialog.getByRole("button",{name:"稍后处理",exact:true}).click();await expect(dialog).toHaveCount(0);expect(cancelled).toBe(0);
 await page.getByRole("button",{name:/1 项操作待确认/}).click();await expect(dialog).toHaveCount(1);await dialog.getByRole("button",{name:"取消",exact:true}).click();await expect(dialog).toHaveCount(0);expect(cancelled).toBe(1);
 await input.fill("第二项测试");await page.getByRole("button",{name:"发送",exact:true}).click();await expect(dialog).toHaveCount(1);await expect(dialog).toHaveAttribute("aria-modal","true");
 await dialog.getByRole("button",{name:"取消",exact:true}).click();await expect(dialog).toHaveCount(0);expect(cancelled).toBe(2);
});
