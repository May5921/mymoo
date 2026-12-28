import {test,expect} from "@playwright/test";
test("production bundle loads and restores actual SQLite history over insecure HTTP",async({page})=>{
 const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
 const response=await page.goto("/");
 expect(response?.status()).toBe(200);
 expect(await page.evaluate(()=>window.isSecureContext)).toBe(false);
 expect(await page.evaluate(()=>typeof crypto.randomUUID)).toBe("undefined");
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await expect(input).toBeVisible();
 const q="生产环境验收 "+Date.now();
 await input.fill(q);
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.getByText("生产包测试通过",{exact:true}).last()).toBeVisible();
 await expect.poll(async()=>{
   const r=await page.request.get("http://127.0.0.1:4181/api/threads");
   const j=await r.json();
   return j.threads.some((t:any)=>t.messages.some((m:any)=>m.content===q)&&t.messages.some((m:any)=>m.content==="生产包测试通过"&&!m.stopped));
 }).toBeTruthy();
 await page.reload();
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 const historyMenu=page.getByRole("button",{name:"历史对话",exact:true});if(await historyMenu.isVisible())await historyMenu.click();
 await page.getByRole("button",{name:q.slice(0,30),exact:true}).click();
 await expect(page.locator(".user-bubble").filter({hasText:q})).toBeVisible();
 await expect(page.getByText("生产包测试通过",{exact:true}).last()).toBeVisible();
 expect(errors).toEqual([]);
});

test("production subpath uses its own assets and API; capture real browser views",async({page},testInfo)=>{
 const bad:string[]=[];page.on("request",r=>{const u=new URL(r.url());if(u.hostname==="may.test"&&u.port==="4182"&&!u.pathname.startsWith("/may-ai/"))bad.push(u.pathname)});
 await page.goto("http://may.test:4182/may-ai/");
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await expect(input).toBeVisible();
 await page.getByRole("button",{name:"新对话",exact:true}).last().click();
 await expect(page.getByRole("heading",{name:/^(夜深了|早上好|下午好|晚上好)$/})).toBeVisible();
 await page.screenshot({path:testInfo.outputPath("home.png"),animations:"disabled"});
 await input.fill("请用自然的中文回答。\n保留输入格式。");
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.getByText("生产包测试通过",{exact:true}).last()).toBeVisible();
 await page.screenshot({path:testInfo.outputPath("chat.png"),animations:"disabled"});
 await page.getByRole("button",{name:"添加内容或工具"}).click();
 await expect(page.getByRole("group",{name:"添加内容与工具"})).toBeVisible();
 await expect(page.getByRole("group",{name:"添加内容与工具"})).toHaveCSS("opacity","1");
 await page.screenshot({path:testInfo.outputPath("tools.png"),animations:"disabled"});
 expect(bad).toEqual([]);
});

test("rich answer and multiline composer render at production widths",async({page},testInfo)=>{
 await page.goto("http://may.test:4182/may-ai/");
 await page.getByRole("button",{name:"新对话",exact:true}).last().click();
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await input.fill("排版验收\n请展示标题、段落、表格、公式和代码。\n保留缩进：\n    示例");
 await expect(page.locator(".compose-line.expanded")).toBeVisible();
 await page.screenshot({path:testInfo.outputPath("multiline-input.png"),animations:"disabled"});
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.getByText("排版验收结束。",{exact:true})).toBeVisible();
 await expect(page.locator(".katex")).toHaveCount(2);
 await expect(page.locator(".markdown table")).toBeVisible();
 await expect(page.getByRole("button",{name:"复制代码"})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();
 const scroll=page.locator(".conversation");
 await scroll.evaluate(n=>{n.scrollTop=0});
 await page.screenshot({path:testInfo.outputPath("rich-answer-top.png"),animations:"disabled"});
 await scroll.evaluate(n=>{n.scrollTop=n.scrollHeight});
 await page.screenshot({path:testInfo.outputPath("rich-answer-bottom.png"),animations:"disabled"});
});


test("composer stays stable at wrap boundary and after viewport resize",async({page},testInfo)=>{
 await page.goto("http://may.test:4182/may-ai/");
 await page.getByRole("button",{name:"新对话",exact:true}).last().click();
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
 await input.fill("短消息");await expect(page.locator(".compose-line")).not.toHaveClass(/expanded/);
 const wrapped="中文输入边界测试".repeat(8);
 await input.fill(wrapped);
 await expect(input).toHaveValue(wrapped);
 const line=page.locator(".compose-line");
 const before=await line.getAttribute("class");
 await page.evaluate(()=>new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
 expect(await line.getAttribute("class")).toBe(before);
 await input.fill("第一行\n    第二行\n"+"长文本".repeat(150));
 await expect(line).toHaveClass(/expanded/);
 const original=page.viewportSize()!;await page.setViewportSize({width:original.width,height:Math.min(original.height,400)});
 await expect(page.getByRole("button",{name:"发送",exact:true})).toBeInViewport();
 await page.screenshot({path:testInfo.outputPath("short-viewport-draft.png"),animations:"disabled"});
 await page.setViewportSize(original);await input.fill("短消息");await expect(line).not.toHaveClass(/expanded/);
 expect(errors).toEqual([]);
});


test("personal space navigation production screenshots",async({page},testInfo)=>{
 await page.goto("http://may.test:4182/may-ai/");
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await page.getByRole("button",{name:"管理中心",exact:true}).click();await page.getByRole("button",{name:/数据管理/}).click();
 const space=page.getByRole("region",{name:"设置"});await expect(space).toBeVisible();
 await page.screenshot({path:testInfo.outputPath("personal-sidebar.png"),animations:"disabled"});
 await space.getByRole("button",{name:"文件",exact:true}).click();await expect(page.getByRole("region",{name:"文件"})).toBeVisible();
 await expect(page.getByRole("status",{name:""}).filter({hasText:"正在读取个人资产"})).toHaveCount(0);
 await page.screenshot({path:testInfo.outputPath("personal-files.png"),animations:"disabled"});
});


test("integrated navigation has no divider, labels or disclaimer",async({page},testInfo)=>{
 await page.goto("http://may.test:4182/may-ai/");
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await page.setViewportSize({width:390,height:844});
 const nav=page.getByRole("navigation",{name:"主导航"}).last();
 await expect(nav.getByRole("button")).toHaveCount(3);
 for(const [i,name] of ["Memo","May","MIO"].entries())await expect(nav.getByRole("button").nth(i)).toHaveAccessibleName(name);
 const active=nav.getByRole("button",{name:"May",exact:true});
 await expect(active).toHaveAttribute("aria-current","page");
 await expect(nav).toHaveCSS("background-color","rgba(0, 0, 0, 0)");
 await expect(nav).toHaveCSS("border-top-width","0px");
 await expect(page.locator(".app>main>header")).toHaveCSS("border-bottom-width","0px");
 await expect(active.locator(".primary-nav-indicator")).toHaveCSS("background-color","rgb(233, 233, 233)");
 await expect(active.locator(".primary-nav-indicator")).toHaveCSS("height","48px");
 await expect(nav.getByRole("button").first()).toHaveText("");
 await expect(page.getByText("AI 可能出错，请核实重要信息。",{exact:true})).toHaveCount(0);
 expect(await active.evaluate(n=>getComputedStyle(n,":after").content)).toBe("none");
 await page.screenshot({path:testInfo.outputPath("integrated-nav-may.png"),animations:"disabled"});
 await nav.getByRole("button",{name:"Memo",exact:true}).click();
 const memo=page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true});
 await expect(memo).toHaveAttribute("aria-current","page");
 await expect(memo.locator(".primary-nav-indicator")).toHaveCSS("background-color","rgb(233, 233, 233)");
 await page.screenshot({path:testInfo.outputPath("integrated-nav-memo.png"),animations:"disabled"});
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true}).click();
 await expect(page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"MIO",exact:true})).toHaveAttribute("aria-current","page");
 await page.screenshot({path:testInfo.outputPath("integrated-nav-mio.png"),animations:"disabled"});
});


test("Memo chat proposal is only persisted after confirmation dialog",async({page},testInfo)=>{
 await page.goto("http://may.test:4182/may-ai/");
 const input=page.getByRole("textbox",{name:"消息",exact:true});await expect(input).toBeVisible();
 await input.fill("帮我记下 Memo联动验收");await page.getByRole("button",{name:"发送",exact:true}).click();
 const proposal=page.getByRole("dialog",{name:"确认操作"});await expect(proposal).toBeVisible();
 const url="http://127.0.0.1:4181/api/records";const before=await (await page.request.get(url)).json();
 await proposal.getByText("查看详情",{exact:true}).click();await expect(proposal.getByText("通过对话创建的测试记录",{exact:true})).toBeVisible();
 await page.screenshot({path:testInfo.outputPath("memo-proposal.png"),animations:"disabled"});
 expect((await (await page.request.get(url)).json()).items.length).toBe(before.items.length);
 await proposal.getByRole("button",{name:"稍后处理",exact:true}).click();await expect(proposal).toHaveCount(0);
 expect((await (await page.request.get(url)).json()).items.length).toBe(before.items.length);
 expect((await (await page.request.get("http://127.0.0.1:4181/api/confirmations/pending")).json()).items).toHaveLength(1);
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 await page.getByRole("region",{name:"Memo",exact:true}).getByRole("navigation",{name:"主导航"}).getByRole("button",{name:"May",exact:true}).click();
 await page.getByRole("button",{name:/1 项操作待确认/}).click();await expect(proposal).toBeVisible();
 await proposal.getByRole("button",{name:"确认",exact:true}).click();
 await expect(page.locator(".memo-saved-inline").last()).toContainText("已保存到 Memo");
 expect((await (await page.request.get(url)).json()).items.length).toBe(before.items.length+1);
});


test("all primary pages and personal space subpages render",async({page},testInfo)=>{
 const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
 await page.goto("http://may.test:4182/may-ai/");
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 const nav=()=>page.getByRole("navigation",{name:"主导航"}).last();
 const shot=async(name:string)=>{expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();await page.screenshot({path:testInfo.outputPath(name+".png"),animations:"disabled"})};
 await nav().getByRole("button",{name:"Memo",exact:true}).click();const memo=page.getByRole("region",{name:"Memo"});await expect(memo).toBeVisible();await memo.getByRole("button",{name:"便签",exact:true}).click();await expect(memo.getByRole("button",{name:"新建笔记"})).toBeEnabled();await shot("audit-notes");
 await memo.getByRole("button",{name:"计划",exact:true}).click();await shot("audit-plan");
 await expect(memo.getByRole("region",{name:"计划时间线"})).toBeVisible();await expect(memo.getByRole("button",{name:"日历",exact:true})).toHaveCount(0);await expect(memo.getByRole("button",{name:"回顾",exact:true})).toHaveCount(0);
 const prefs=await page.request.post("http://127.0.0.1:4181/api/mio/preferences",{headers:{"X-May-Request":"1"},data:{brief:"开源项目",learnFromMay:false,learnFromMemo:false}});expect(prefs.ok()).toBeTruthy();
 await nav().getByRole("button",{name:"MIO",exact:true}).click();await page.getByRole("button",{name:"观察",exact:true}).click();await expect(page.getByRole("main").getByRole("button",{name:/测试开源资讯/})).toHaveCount(0);await page.getByRole("region",{name:"MIO",exact:true}).getByRole("button",{name:/测试开源资讯/}).click();await shot("audit-article");
 await page.getByRole("button",{name:"返回信息流"}).click();await shot("audit-feed");
 await page.getByRole("region",{name:"MIO",exact:true}).getByRole("button",{name:"搜索",exact:true}).click();await expect(page.getByRole("textbox",{name:"搜索互联网"})).toBeFocused();await shot("audit-search-expanded");await page.getByRole("button",{name:"关闭搜索",exact:true}).click();
 await page.getByRole("button",{name:"定制兴趣",exact:true}).click();await expect(page.getByRole("textbox",{name:"我的信息偏好"})).toBeVisible();await shot("audit-interest");await page.getByRole("region",{name:"定制兴趣",exact:true}).getByRole("button",{name:"取消",exact:true}).click();await expect(page.locator(".mio-interest-panel")).toHaveCount(0);
 await nav().getByRole("button",{name:"May",exact:true}).click();
 const menu=page.getByRole("button",{name:"历史对话",exact:true});const sidebar=async()=>{if(await menu.isVisible())await menu.click()};
 await sidebar();await shot("audit-sidebar");await page.locator("#may-sidebar").getByRole("button",{name:"搜索",exact:true}).click();await shot("audit-global-search");await page.getByRole("region",{name:"搜索个人空间"}).getByRole("button",{name:"返回",exact:true}).click();
 for(const label of ["文件","图片","作品"]){await page.getByRole("button",{name:"管理中心",exact:true}).click();await page.getByRole("button",{name:/数据管理/}).click();await page.getByRole("region",{name:"设置"}).getByRole("button",{name:label,exact:true}).click();const region=page.getByRole("region",{name:label,exact:true});await expect(region).toBeVisible();await shot("audit-"+label);if(label==="作品"){await region.getByRole("button",{name:"新建文档"}).click();await shot("audit-editor");page.once("dialog",d=>d.accept());await region.getByRole("button",{name:"返回",exact:true}).click()}await region.getByRole("button",{name:label==="作品"?"返回":"返回对话",exact:true}).click()}
 await page.getByRole("button",{name:"管理中心",exact:true}).click();const settings=page.getByRole("region",{name:"设置"});await shot("audit-settings");
 for(const label of ["回复方式","长期记忆","数据管理"]){await settings.getByRole("button",{name:new RegExp(label)}).click();await shot("audit-"+label);await settings.getByRole("button",{name:"返回",exact:true}).click()}
 expect(errors).toEqual([]);
});


test("real personal search opens saved note and sends structured reference",async({page},testInfo)=>{
 const base="http://127.0.0.1:4181/api/";
 const unique="全局检索验收专用-"+testInfo.project.name+"-"+Date.now();
 const created=await page.request.post(base+"records/save",{headers:{"X-May-Request":"1"},data:{kind:"note",title:unique,body:"不复制正文的引用测试"}});
 expect(created.ok()).toBeTruthy();const record=await created.json();
 await page.goto("http://may.test:4182/may-ai/");await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 const menu=page.getByRole("button",{name:"历史对话",exact:true});if(await menu.isVisible())await menu.click();
 await page.locator("#may-sidebar").getByRole("button",{name:"搜索",exact:true}).click();
 const search=page.getByRole("region",{name:"搜索个人空间"});await search.getByRole("textbox",{name:"搜索全部资料"}).fill("不存在的交互测试字串Q8V4XZ");await search.getByRole("button",{name:"搜索",exact:true}).click();await expect(search.getByText("没有匹配结果")).toBeVisible();await search.getByRole("textbox",{name:"搜索全部资料"}).fill(unique);await search.getByRole("button",{name:"搜索",exact:true}).click();
 await search.locator(".global-search-row").filter({hasText:unique}).filter({has:page.locator("small",{hasText:"Memo"})}).first().click();await expect(page.locator(".note-read-body")).toContainText("不复制正文的引用测试");
 await page.getByRole("button",{name:"问 May",exact:true}).click();await expect(page.getByLabel("待发送资料引用")).toContainText(unique);await expect(page.locator(".user-bubble")).toHaveCount(0);await page.screenshot({path:testInfo.outputPath("editable-reference.png"),animations:"disabled"});await page.getByRole("textbox",{name:"消息",exact:true}).fill("帮我总结这条记录");const request=page.waitForRequest(r=>r.url().endsWith("/api/chat")&&r.method()==="POST");await page.getByRole("button",{name:"发送",exact:true}).click();
 const data=(await request).postDataJSON();expect(data.messages.at(-1).refs).toEqual([{kind:"record",id:record.id,title:record.title}]);expect(data.messages.at(-1).content).not.toContain("不复制正文的引用测试");
 await expect(page.getByRole("button",{name:"返回 Memo",exact:true})).toBeVisible();await page.getByRole("button",{name:"返回 Memo",exact:true}).click();await expect(page.locator(".note-read-body")).toContainText("不复制正文的引用测试");
 await page.screenshot({path:testInfo.outputPath("linked-note-return.png"),animations:"disabled"});
});


test("pasted writing template is saved verbatim and can be opened from chat",async({page})=>{
 await page.goto("http://may.test:4182/may-ai/");const input=page.getByRole("textbox",{name:"消息",exact:true});await expect(input).toBeVisible();
 const body="六级作文模板\nNowadays, [topic] has become increasingly common in daily life. From my perspective, [topic] plays a vital role in our study and life.\nIn conclusion, we should improve our ability. CI_CAPTURE "+Date.now();
 await input.fill(body);await page.getByRole("button",{name:"发送",exact:true}).click();const proposal=page.getByRole("dialog",{name:"确认操作"});await expect(proposal).toBeVisible();await expect(proposal).toContainText("六级作文模板");await proposal.getByRole("button",{name:"确认",exact:true}).click();const saved=page.locator(".memo-saved-inline").last();await expect(saved).toContainText("已保存到 Memo · 六级作文模板");
 await saved.getByRole("button",{name:"查看",exact:true}).click();await expect(page.locator(".note-read-body")).toBeVisible();await page.getByRole("button",{name:"编辑笔记",exact:true}).click();await expect(page.getByRole("textbox",{name:"笔记正文"})).toHaveValue(body);
});

test("model can decline capture even for an apparent template and compose a note",async({page})=>{
 await page.goto("http://may.test:4182/may-ai/");
 const input=page.getByRole("textbox",{name:"消息",exact:true});await expect(input).toBeVisible();
 const api="http://127.0.0.1:4181/api/records";
 const before=(await (await page.request.get(api)).json()).items;
 const text="六级作文模板\nNowadays, [topic] has become common in our daily life. From my perspective, [topic] plays a vital role. In conclusion, we should improve our ability. CI_CAPTURE 仅分析 "+Date.now();
 await input.fill(text);await page.getByRole("button",{name:"发送",exact:true}).click();
 await expect(page.locator(".markdown").last()).toContainText("生产包测试通过");
 expect((await (await page.request.get(api)).json()).items.length).toBe(before.length);
 await expect(page.locator(".memo-saved-inline")).toHaveCount(0);
 await input.fill("CI_COMPOSE "+Date.now());await page.getByRole("button",{name:"发送",exact:true}).click();
 const proposal=page.getByRole("dialog",{name:"确认操作"});await expect(proposal).toBeVisible();await expect(proposal).toContainText("设计结论");await proposal.getByRole("button",{name:"确认",exact:true}).click();
 await expect(page.locator(".memo-saved-inline").last()).toContainText("设计结论");
 await page.locator(".memo-saved-inline").last().getByRole("button",{name:"查看",exact:true}).click();
 await expect(page.locator(".note-read-body")).toContainText("导航保持开放，选中状态按需突出。");
});


test("May controls MIO preferences through model-selected tools and updates the real page",async({page})=>{
 await page.goto("http://may.test:4182/may-ai/");const input=page.getByRole("textbox",{name:"消息",exact:true});await expect(input).toBeVisible();
 const url="http://127.0.0.1:4181/api/mio/preferences";
 const baseline=await page.request.post(url,{headers:{"X-May-Request":"1"},data:{brief:"原始兴趣 "+Date.now(),learnFromMay:false,learnFromMemo:false}});expect(baseline.ok()).toBeTruthy();
 const before=await (await page.request.get(url)).json();
 await input.fill("CI_MIO_CONTROL");await page.getByRole("button",{name:"发送",exact:true}).click();
 const proposal=page.getByRole("dialog",{name:"确认操作"});await expect(proposal).toBeVisible();await expect(proposal).toContainText("关注开源项目和设计");
 expect((await (await page.request.get(url)).json()).revision).toBe(before.revision);
 await proposal.getByRole("button",{name:"确认",exact:true}).click();
 await expect(page.locator(".memo-saved-inline").last()).toContainText("已更新 MIO 信息偏好");
 const after=await (await page.request.get(url)).json();expect(after.brief).toBe("关注开源项目和设计");expect(after.revision).toBe(before.revision+1);
 await expect(page.locator(".markdown").last()).toContainText("已更新信息偏好。");
 await expect(page.getByRole("dialog",{name:"确认操作"})).toHaveCount(0);
 expect((await (await page.request.get("http://127.0.0.1:4181/api/confirmations/pending")).json()).items).toEqual([]);
 await page.locator(".memo-saved-inline").last().getByRole("button",{name:"查看",exact:true}).click();
 await page.getByRole("button",{name:"观察",exact:true}).click();await page.getByRole("button",{name:"定制兴趣",exact:true}).click();
 await expect(page.getByRole("textbox",{name:"我的信息偏好"})).toHaveValue("关注开源项目和设计");
});

test("Memo uses compact brand header and expandable search across tabs",async({page},testInfo)=>{
 await page.goto("http://may.test:4182/may-ai/");
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 const memo=page.getByRole("region",{name:"Memo",exact:true});
 await expect(memo.locator("header .product-brand b")).toHaveText("Memo");
 await expect(memo.locator("header").getByRole("button",{name:"搜索",exact:true})).toBeVisible();
 await expect(memo.locator("header").getByRole("button",{name:"新建笔记"})).toHaveCount(0);
 await memo.getByRole("button",{name:"便签",exact:true}).click();
 const fab=memo.getByRole("button",{name:"新建笔记"});await expect(fab).toHaveCSS("width","56px");await expect(fab).toHaveCSS("border-top-left-radius","16px");
 await expect(memo.getByRole("textbox",{name:"搜索记录"})).toHaveCount(0);
 const originalIcon=memo.locator(".memo-morph-toggle");
 const initialBox=await originalIcon.boundingBox();
 const tabsTop=(await memo.locator(".library-filters").boundingBox())?.y;
 await memo.getByRole("button",{name:"搜索",exact:true}).click();
 const search=memo.getByRole("textbox",{name:"搜索记录"});
 await expect(memo.locator("header .memo-header-brand")).toHaveCSS("opacity","0");
 await expect.poll(async()=>{const box=await originalIcon.boundingBox();return !!box&&!!initialBox&&box.x<initialBox.x-60}).toBeTruthy();
 await expect(search).toBeVisible();
 expect(Math.abs((await memo.locator(".library-filters").boundingBox())!.y-tabsTop!)).toBeLessThan(1);
 await expect(search).toBeVisible();await expect(search).toBeFocused();await expect(fab).toHaveCount(0);
 await search.fill("不存在的记录");await expect(memo.getByText("没有匹配的笔记")).toBeVisible();
 await memo.getByRole("button",{name:"关闭搜索"}).click();
 await expect(search).toHaveCount(0);
 await expect(memo.locator("header .memo-header-brand")).toHaveCSS("opacity","1");
 await expect.poll(async()=>Math.abs((await originalIcon.boundingBox())!.x-initialBox!.x)).toBeLessThan(1);
 await memo.getByRole("button",{name:"计划",exact:true}).click();
 await memo.getByRole("button",{name:"新建计划",exact:true}).click();
 await expect(memo.getByRole("textbox",{name:"标题",exact:true})).toBeVisible();
 await expect(memo.getByLabel("开始时间",{exact:true})).toHaveCount(0);await page.screenshot({path:testInfo.outputPath("quick-plan.png"),animations:"disabled"});
 await memo.getByRole("button",{name:"添加时间、重复或备注"}).click();await expect(memo.getByLabel("开始时间",{exact:true})).toBeVisible();await page.screenshot({path:testInfo.outputPath("plan-optional.png"),animations:"disabled"});
 await expect(memo.getByRole("button",{name:"新建待办"})).toHaveCount(0);
 await expect(memo.getByRole("button",{name:"新建日程"})).toHaveCount(0);
 await memo.getByRole("button",{name:"返回",exact:true}).click();
 // Immediate next tap must never be swallowed by a view-transition overlay.
 await memo.getByRole("button",{name:"便签",exact:true}).click();await expect(memo.getByRole("button",{name:"新建笔记",exact:true})).toBeVisible();
 await memo.getByRole("button",{name:"计划",exact:true}).click();await expect(memo.getByRole("region",{name:"计划时间线"})).toBeVisible();
 await expect(memo.getByRole("button",{name:"回顾",exact:true})).toHaveCount(0);
});

test("Memo tabs divide the width equally and share a moving indicator",async({page})=>{
 await page.emulateMedia({reducedMotion:"reduce"});
 await page.goto("http://may.test:4182/may-ai/");
 await expect(page.getByRole("textbox",{name:"消息",exact:true})).toBeVisible();
 await page.getByRole("navigation",{name:"主导航"}).last().getByRole("button",{name:"Memo",exact:true}).click();
 const memo=page.getByRole("region",{name:"Memo",exact:true}),tabs=memo.locator(".memo-tabs");
 await expect(tabs).toBeVisible();
 const sizes=await tabs.getByRole("button").evaluateAll(buttons=>buttons.map(b=>b.getBoundingClientRect().width));
 expect(sizes.length).toBe(3);expect(Math.max(...sizes)-Math.min(...sizes)).toBeLessThan(1);
 await tabs.getByRole("button",{name:"计划",exact:true}).click();
 await expect(tabs).toHaveClass(/memo-tab-plan/);
 await tabs.getByRole("button",{name:"便签",exact:true}).click();
 await expect(tabs).toHaveClass(/memo-tab-note/);
 await memo.getByRole("button",{name:"新建笔记",exact:true}).click();
 await expect(memo.getByRole("textbox",{name:"笔记正文"})).toBeVisible();
 await memo.getByRole("button",{name:"返回",exact:true}).click();
 await expect(tabs).toBeVisible();
});



test("May discovers public search natively, streams progress and opens real source card",async({page})=>{
 await page.goto("http://may.test:4182/may-ai/");
 await page.getByRole("button",{name:"添加内容或工具"}).click();
 await expect(page.getByRole("group",{name:"添加内容与工具"})).toBeVisible();
 await expect(page.getByLabel("联网模式")).toHaveCount(0);
 await page.getByRole("button",{name:"添加内容或工具"}).click();
 await page.getByRole("textbox",{name:"消息",exact:true}).fill("CI_NATIVE_WEB 请核实 Python 发布日期");
 const req=page.waitForRequest(r=>r.url().endsWith("/api/chat")&&r.method()==="POST");
 await page.getByRole("button",{name:"发送",exact:true}).click();
 expect((await req).postDataJSON().search).toBeUndefined();
 await expect(page.getByRole("status").filter({hasText:"正在搜索公开资料"})).toBeVisible();
 await expect(page.getByText("已找到测试公开资料",{exact:false})).toBeVisible();
 await page.getByRole("button",{name:"查看来源 1"}).click();
 const card=page.getByRole("dialog",{name:"来源详情"});
 await expect(card).toContainText("确定性公开证据");
 await expect(card.getByRole("link",{name:"打开原网页"})).toHaveAttribute("href","https://example.org/python");
});


test("Now completes only task state and opens both exact cached articles",async({page},testInfo)=>{
 test.setTimeout(60000);
 const base="http://127.0.0.1:4181/api/",headers={"X-May-Request":"1"};
 const dateAt=(offset:number)=>{const d=new Date();d.setDate(d.getDate()+offset);return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")};
 const today=dateAt(0),future=dateAt(3),tag=testInfo.project.name;
 const created:any[]=[];const create=async(data:any)=>{const r=await page.request.post(base+"records/save",{headers,data});expect(r.ok()).toBeTruthy();const item=await r.json();created.push(item);return item};
 const title=("长标题"+tag+"项").repeat(40).slice(0,160);
 const long=await create({kind:"task",title,body:"不能丢失的正文 "+tag,date:today,time:"01:00",end_time:"01:30",origin:"对话"});
 const event=await create({kind:"event",title:"日程 "+tag,date:today,time:"02:00"});
 const due=await create({kind:"task",title:"当日重复 "+tag,date:today,time:"03:00",repeat:"daily",body:"重复正文"});
 const later=await create({kind:"task",title:"未来重复 "+tag,date:future,repeat:"daily"});
 const listing=async()=>(await (await page.request.get(base+"records")).json()).items;
 try{
  await page.goto("http://may.test:4182/may-ai/");
  const now=page.getByLabel("此刻");await expect(now).toBeVisible();
  await expect(now.getByRole("button",{name:"完成 "+event.title,exact:true})).toHaveCount(0);
  await expect(now.getByRole("button",{name:event.title,exact:false})).toBeVisible();
  const request=page.waitForRequest(r=>r.url().endsWith("/records/complete")&&r.method()==="POST");
  await now.getByRole("button",{name:"完成 "+title,exact:true}).click();
  expect(Object.keys((await request).postDataJSON()).sort()).toEqual(["date","done","id","revision"]);
  await expect.poll(async()=> (await listing()).find((x:any)=>x.id===long.id)?.done).toBeTruthy();
  const preserved=(await listing()).find((x:any)=>x.id===long.id);
  for(const k of ["id","title","body","date","time","end_time","origin"])expect(preserved[k]).toEqual(long[k]);
  await expect(now.getByRole("button",{name:"完成 "+later.title,exact:true})).toBeDisabled();
  await now.getByRole("button",{name:"完成 "+due.title,exact:true}).click();
  await expect.poll(async()=> (await listing()).find((x:any)=>x.id===due.id)?.date).toBe(dateAt(1));
  await expect(now.getByRole("button",{name:"完成 "+due.title,exact:true})).toBeDisabled();
  expect((await listing()).find((x:any)=>x.id===event.id).done).toBe(false);
  for(const i of [1,2]){
   await now.getByRole("button",{name:new RegExp("此刻真实资讯 "+i)}).click();
   const mio=page.getByRole("region",{name:"MIO",exact:true});
   await expect(mio.getByRole("heading",{name:"此刻真实资讯 "+i,exact:true})).toBeVisible();
   await expect(mio.getByText("独立站内正文 "+i,{exact:true})).toBeVisible();
   await mio.getByRole("button",{name:"返回 May",exact:true}).click();
   await expect(now).toBeVisible();
  }
 }finally{
  const remaining=await listing();
  for(const old of created){const x=remaining.find((v:any)=>v.id===old.id);if(x)await page.request.post(base+"records/delete",{headers,data:{id:x.id,revision:x.revision}})}
 }
});
