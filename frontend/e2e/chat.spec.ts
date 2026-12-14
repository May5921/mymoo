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
 await expect(page.getByText("和 May 聊聊",{exact:true})).toBeVisible();
 const menu=page.getByRole("button",{name:"历史对话",exact:true});if(await menu.isVisible())await menu.click();
 await page.getByRole("button",{name:"历史记录",exact:true}).click();
 await expect(page.getByText("原有回复",{exact:true})).toBeVisible();
 await expect(page.getByText("这条消息的部分内容无法显示，原记录仍保留。",{exact:true})).toBeVisible();
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await page.getByRole("button",{name:"新对话",exact:true}).last().click();
 await expect(page.getByText("和 May 聊聊",{exact:true})).toBeVisible();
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
 const menu=page.getByRole("button",{name:"历史对话",exact:true});if(await menu.isVisible())await menu.click();
 await page.getByRole("button",{name:"作品",exact:true}).click();await expect(page.getByRole("region",{name:"作品"})).toBeVisible();
 await page.getByRole("region",{name:"作品"}).getByRole("button",{name:"返回",exact:true}).click();
 if(await menu.isVisible())await menu.click();
 await page.route("**/api/assets",route=>route.fulfill({json:{files:[file],images:[],exports:[]}}));
 await page.getByRole("button",{name:"文件",exact:true}).click();await expect(page.getByRole("region",{name:"文件"})).toBeVisible();
 await page.getByRole("textbox",{name:"搜索资料"}).fill("资料.txt");
 await page.getByRole("button",{name:"添加到当前对话 资料.txt",exact:true}).click();
 await expect(input).toHaveValue("保留草稿");await expect(page.locator(".document-tray")).toContainText("资料.txt");
});


test("records supports note creation, completion and calendar selection",async({page})=>{
 let items:any[]=[];await page.route("**/api/records**",route=>{const path=new URL(route.request().url()).pathname;if(path.endsWith("/save")){const p=route.request().postDataJSON(),item={...p,id:p.id||String(items.length+1),revision:(p.revision??-1)+1,updated:Date.now()};items=[item,...items.filter(x=>x.id!==item.id)];return route.fulfill({json:item})}return route.fulfill({json:{items}})});
 await page.getByRole("navigation",{name:"主导航"}).getByRole("button",{name:"Memo",exact:true}).click();
 await expect(page.getByText("还没有笔记",{exact:true})).toBeVisible();await page.getByRole("button",{name:"新建笔记"}).click();await page.getByRole("textbox",{name:"笔记正文"}).fill("测试笔记");await page.getByRole("textbox",{name:"标题"}).fill("笔记标题");await page.getByRole("button",{name:"保存",exact:true}).click();await expect(page.getByText("笔记标题",{exact:true})).toBeVisible();
 await page.getByRole("button",{name:"计划",exact:true}).click();await page.getByRole("button",{name:"新建计划"}).click();await page.getByRole("button",{name:"新建待办"}).click();await page.getByRole("textbox",{name:"标题"}).fill("测试任务");await page.getByRole("button",{name:"保存",exact:true}).click();await page.getByRole("button",{name:"完成待办 测试任务"}).click();await expect(page.getByText("已完成",{exact:false}).last()).toBeVisible();
 await page.getByRole("button",{name:"新建计划"}).click();await page.getByRole("button",{name:"新建日程"}).click();await page.getByRole("textbox",{name:"标题"}).fill("测试日程");await page.getByRole("button",{name:"保存",exact:true}).click();await expect(page.getByText("测试日程",{exact:true})).toBeVisible();
});


test("three original brand destinations and MIO to May and Memo",async({page})=>{
 const item={id:"one",title:"测试资讯",summary:"测试摘要",sourceUrl:"https://example.org/article",source:"测试来源",publishedAt:"2026-12-14",category:"科技",cover:""};await page.route("**/api/mio/**",route=>route.fulfill({json:{total:1,items:[item],boards:[{id:"test",title:"测试热榜",items:[item],updated:1,status:"live"}]}}));
 const nav=page.getByRole("navigation",{name:"主导航"}).last();
 await expect(nav.getByRole("button")).toHaveCount(3);for(const [i,name] of ["Memo","May","MIO"].entries())await expect(nav.getByRole("button").nth(i)).toHaveAccessibleName(name);await expect(nav.getByRole("button",{name:"May",exact:true})).toHaveAttribute("aria-current","page");
 await page.route("**/api/records/save",route=>route.fulfill({json:{...route.request().postDataJSON(),id:"saved",revision:0,updated:1}}));
 await page.getByRole("textbox",{name:"消息",exact:true}).fill("原有草稿");
 await nav.getByRole("button",{name:"MIO",exact:true}).click();await page.getByRole("button",{name:/测试资讯/}).click();await page.getByRole("button",{name:"站内阅读",exact:true}).click();await page.getByRole("button",{name:"问 May"}).click();await expect(page.locator(".user-bubble")).toContainText("测试资讯");
 await expect(page.getByRole("button",{name:"返回 MIO",exact:true})).toBeVisible();await page.getByRole("button",{name:"返回 MIO",exact:true}).click();
 await expect(page.getByRole("heading",{name:"测试资讯"})).toBeVisible();await page.getByRole("button",{name:"保存到 Memo"}).click();await expect(page.getByRole("button",{name:/已保存 · 查看笔记/})).toBeVisible();await page.getByRole("button",{name:/已保存 · 查看笔记/}).click();await expect(page.getByRole("button",{name:"编辑标题"})).toHaveText("测试资讯");await page.getByRole("button",{name:"编辑标题"}).click();await expect(page.getByRole("textbox",{name:"标题"})).toHaveValue("测试资讯");
});


test("personal space lists server assets without requiring a source conversation",async({page})=>{
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 const id="a".repeat(64);
 await page.route("**/api/assets",route=>route.fulfill({json:{files:[{id,name:"独立资料.txt",size:10,chars:5,truncated:false}],images:[{id:"b".repeat(64)}],exports:[{id:"c".repeat(64),name:"报告.pdf",size:20,updated:1}]}}));
 await page.route("**/api/files/"+id,route=>route.fulfill({json:{text:"文本内容",truncated:false}}));
 const menu=page.getByRole("button",{name:"历史对话",exact:true});if(await menu.isVisible())await menu.click();
 const space=page.getByRole("region",{name:"个人空间"});await expect(space.getByRole("button")).toHaveText(["文件","图片","作品"]);
 await space.getByRole("button",{name:"文件",exact:true}).click();await page.getByRole("button",{name:/独立资料.txt/}).first().click();
 await expect(page.getByText("文本内容",{exact:true})).toBeVisible();await page.getByRole("button",{name:"返回列表"}).click();
 await expect(page.getByRole("link",{name:"下载 报告.pdf"})).toBeVisible();await page.getByRole("button",{name:"返回对话"}).click();
 if(await menu.isVisible())await menu.click();await space.getByRole("button",{name:"图片",exact:true}).click();
 await expect(page.getByText("已保存图片",{exact:true})).toBeVisible();await expect(page.getByText("独立资料.txt",{exact:true})).toHaveCount(0);
});


test("MIO interest description persists and article feedback hides a source",async({page})=>{
 let brief="",hidden=false;const item={id:"one",key:"a".repeat(64),title:"开源资讯",summary:"真实摘要",sourceUrl:"https://example.org/article",source:"测试来源",publishedAt:"2026-12-14",category:"AI",cover:""};
 await page.route("**/api/mio/**",route=>{const path=new URL(route.request().url()).pathname;if(path.endsWith("/preferences")){if(route.request().method()==="POST")brief=route.request().postDataJSON().brief;return route.fulfill({json:{brief,revision:1,votes:{}}})}if(path.endsWith("/feedback")){hidden=route.request().postDataJSON().vote==="hide";return route.fulfill({json:{brief,revision:1,votes:{}}})}return route.fulfill({json:{total:hidden?0:1,items:hidden?[]:[item],selection:brief?"ai":"source"}})});
 await page.getByRole("navigation",{name:"主导航"}).getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:"发现",exact:true}).click();await page.getByRole("button",{name:"信息偏好"}).click();const input=page.getByRole("textbox",{name:"我的长期信息偏好"});await input.fill("喜欢开源项目");
 await page.getByRole("button",{name:"保存",exact:true}).click();await expect(page.getByText("为你精选",{exact:true})).toBeVisible();
 expect(brief).toBe("喜欢开源项目");await page.getByRole("button",{name:/开源资讯/}).click();
 await page.getByRole("button",{name:"不感兴趣",exact:true}).click();await expect(page.getByText("已减少类似内容",{exact:false})).toBeVisible();await expect(page.getByRole("button",{name:/开源资讯/})).toHaveCount(0);
 await page.getByRole("button",{name:"撤销",exact:true}).click();await expect(page.getByRole("button",{name:/开源资讯/})).toBeVisible();
});


test("Memo review summarizes each conversation once and opens original conversation",async({page})=>{
 await page.route("**/api/records",r=>r.fulfill({json:{items:[]}}));
 const input=page.getByRole("textbox",{name:"消息",exact:true});await expect(input).toBeVisible();await input.fill("回顾验收问题");await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.locator(".markdown").first()).toContainText("回答");
 await input.fill("同一会话的第二个问题");await page.getByRole("button",{name:"发送",exact:true}).click();await expect(page.locator(".markdown").last()).toContainText("回答");
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();await page.getByRole("button",{name:"回顾",exact:true}).click();
 const timeline=page.getByRole("region",{name:"对话时间线"});await expect(timeline.locator(".review-entry")).toHaveCount(1);await expect(timeline.getByRole("button",{name:/回顾验收问题/})).toContainText("回答");
 await page.getByRole("region",{name:"Memo",exact:true}).getByRole("button",{name:"搜索",exact:true}).click();const search=page.getByRole("textbox",{name:"搜索回顾"});await search.fill("不存在关键词");await expect(timeline).toContainText("没有匹配的回顾");await search.fill("回顾验收问题");
 await timeline.getByRole("button",{name:/回顾验收问题/}).click();await expect(page.locator(".user-bubble").first()).toContainText("回顾验收问题");
});

test("theme selection persists and applies across May Memo and MIO",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 await page.route("**/api/records",r=>r.fulfill({json:{items:[]}}));
 await page.route("**/api/mio/**",r=>r.fulfill({json:{items:[],boards:[],total:0,brief:"",revision:0,votes:{}}}));
 const root=page.locator("html"),entry=page.getByRole("button",{name:"主题颜色",exact:true});
 await expect(root).toHaveAttribute("data-may-theme","mono");
 const show=async()=>{await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();const opener=page.getByRole("button",{name:"历史对话",exact:true});if(await opener.isVisible()&&!(await entry.isVisible()&&await entry.evaluate(e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth})))await opener.click();await entry.click()};
 await show();
 const dialog=page.getByRole("dialog",{name:"主题颜色",exact:true});
 await dialog.getByRole("button",{name:"淡紫主题"}).click();
 await expect(root).toHaveAttribute("data-may-theme","purple");
 await expect(dialog.getByRole("button",{name:"淡紫主题"})).toHaveAttribute("aria-pressed","true");
 await dialog.getByRole("button",{name:"关闭主题颜色"}).click();
 const close=page.locator("#may-sidebar").getByRole("button",{name:"关闭",exact:true});if(await close.isVisible())await close.click();
 await page.getByRole("textbox",{name:"消息",exact:true}).fill("主题测试");
 await expect(page.getByRole("button",{name:"发送",exact:true})).toHaveCSS("background-color","rgb(118, 83, 166)");
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 await expect(page.getByRole("button",{name:"新建笔记",exact:true})).toHaveCSS("background-color","rgb(234, 221, 255)");
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await expect(page.locator(".mio-tabs button.current")).toHaveCSS("color","rgb(118, 83, 166)");
 await page.reload();await expect(root).toHaveAttribute("data-may-theme","purple");
 await show();await dialog.getByRole("button",{name:"默认主题"}).click();
 await expect(root).toHaveAttribute("data-may-theme","mono");
});

test("MIO native back returns from article to board to May",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 const items=Array.from({length:7},(_,i)=>({id:String(i),title:"榜单条目 "+(i+1),summary:"真实测试摘要",sourceUrl:"https://example.org/"+i,source:"测试榜单",publishedAt:"",category:"热榜",cover:""}));
 await page.route("**/api/mio/**",r=>r.fulfill({json:{total:items.length,items,boards:[{id:"test",title:"测试榜单",items,updated:1,status:"live"}],brief:"",revision:0,votes:{}}}));
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await page.getByRole("button",{name:"测试榜单 更多"}).click();
 await page.getByRole("button",{name:/榜单条目 6/}).click();
 await page.getByRole("button",{name:"站内阅读",exact:true}).click();
 await expect(page.locator(".mio-reader h1")).toHaveText("榜单条目 6");
 await page.goBack();await expect(page.getByRole("button",{name:"返回榜单"})).toBeVisible();
 await page.goBack();await expect(page.getByRole("button",{name:"测试榜单 更多"})).toBeVisible();
 await page.goBack();await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
});
test("MIO does not disguise a legacy feed as a public leaderboard",async({page})=>{
 await page.route("**/api/mio/**",r=>r.fulfill({json:{total:1,items:[{id:"old",title:"旧版资讯"}]}}));
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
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
 await page.getByRole("button",{name:"持续关注",exact:true}).click();
 const screen=page.getByRole("region",{name:"持续关注"});
 await expect(screen.getByText("提交报告 · 时间提醒")).toBeVisible();
 await expect(screen.getByText("版本发布 · 可能满足条件")).toBeVisible();
 await expect(screen.getByRole("link",{name:"版本发布公告"})).toHaveAttribute("href","https://example.org/release");
 await screen.getByRole("button",{name:"全部已读"}).click();
 await expect(screen.getByRole("button",{name:"全部已读"})).toHaveCount(0);
 await screen.getByRole("button",{name:"返回",exact:true}).click();
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
});
