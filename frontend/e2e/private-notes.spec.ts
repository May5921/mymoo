import {test,expect,type Page} from "@playwright/test";
const pass="sample-passphrase-987",fake="tvly-demo-Only12345678901234";
async function start(page:Page){
 const calls:string[]=[];
 const items:any[]=[];
 const responses:Record<string,unknown>={auth:{singleUser:false,user:{id:"test-A",username:"demo"}},threads:{revision:0,threads:[]},config:{available:true,vision:false,search:false},records:{items}};
 await page.route("**/api/**",route=>{
  const req=route.request(),path=new URL(req.url()).pathname.split("/api/")[1];
  calls.push(req.url()+" "+req.postData());
  if(path==="records/save"){const item={...req.postDataJSON(),id:"demo-id"};items.push(item);return route.fulfill({json:item})}
  return route.fulfill({json:responses[path]??{items:[]}})
 });
 await page.goto("/");
 const input=page.getByRole("textbox",{name:"消息",exact:true});
 await expect(input).toBeVisible();
 const ask=async(text:string)=>{
  await input.fill(text);
  await page.getByRole("button",{name:"发送",exact:true}).click();
  await expect(page.getByRole("dialog")).toBeVisible()
 };
 return {input,ask,calls,items}
}
test("private capture, reload, search, update, delete and isolation",async({page})=>{
 const {input,ask,calls}=await start(page);
 const dump=()=>page.evaluate(()=>JSON.stringify(localStorage));
 await input.fill("帮我记一下 Tavily API "+fake);
 await expect.poll(dump).not.toContain(fake);
 await page.getByRole("button",{name:"发送",exact:true}).click();
 await page.getByLabel("设置独立口令").fill(pass);
 await page.getByLabel("确认口令").fill(pass);
 await page.getByText("继续",{exact:true}).click();
 await expect(page.getByLabel("便签名称")).toHaveValue("Tavily");
 await page.screenshot({path:test.info().outputPath("private-preview.png")});
 await page.getByText("加密保存",{exact:true}).click();
 await expect(page.getByRole("dialog")).toHaveCount(0);
 expect(await dump()).toContain("may:private-notes:v1:test-A");
 expect(await dump()).not.toContain(fake);
 await page.reload();
 await ask("我之前的搜索 API 是什么？");
 const unlock=async(password:string)=>{
  const input=page.getByLabel("输入独立口令");if(await input.isVisible()){await input.fill(password);await page.getByText("解锁",{exact:true}).click()}else{expect(password).toBe(pass);await expect(page.getByRole("button",{name:"锁定",exact:true})).toBeVisible()}
 };
 await unlock("wrong-passphrase");
 await expect(page.getByRole("alert")).toContainText("无法完成");
 await unlock(pass);
 await expect(page.getByText("Tavily ·",{exact:false})).toBeVisible();
 await page.screenshot({path:test.info().outputPath("private-result.png")});
 await page.getByText("Tavily ·",{exact:false}).click();
 await page.getByText("查看或编辑内容").click();
 await expect(page.getByLabel("便签内容")).toHaveValue(fake);
 await page.getByLabel("便签内容").fill(fake+"new");
 page.on("dialog",d=>d.accept());
 await page.getByText("加密保存",{exact:true}).click();
 await expect(page.getByRole("dialog")).toHaveCount(0);
 await ask("找一下 Tavily 密钥");
 await unlock(pass);
 await expect(page.getByText("Tavily ·",{exact:false})).toBeVisible();
 await page.screenshot({path:test.info().outputPath("private-result.png")});
 await page.getByText("Tavily ·",{exact:false}).click();
 await page.getByText("查看或编辑内容").click();
 await expect(page.getByLabel("便签内容")).toHaveValue(fake+"new");
 await page.getByRole("dialog").getByText("删除",{exact:true}).click();
 await expect(page.getByRole("dialog")).toHaveCount(0);
 await ask("查一下私密便签");await unlock(pass);
 await expect(page.getByText("没有匹配的私密便签")).toBeVisible();
 expect(calls.join()).not.toContain(fake);expect(calls.join()).not.toContain(pass);
 expect(calls.join()).not.toContain("/api/records/save");
 expect(await dump()).not.toContain(pass);
 await page.route("**/api/auth",r=>r.fulfill({json:{singleUser:false,user:{id:"test-B",username:"other"}}}));
 await page.reload();await ask("查一下私密便签");
 await expect(page.getByLabel("设置独立口令")).toBeVisible();
});
test("ordinary note needs confirmation and is searchable",async({page})=>{
 const {items,ask}=await start(page);
 await ask("帮我记一下：蓝色文件夹在书桌上");
 expect(items).toHaveLength(0);
 await page.getByRole("dialog").getByText("保存到 Memo").click();
 await expect(page.getByRole("dialog")).toHaveCount(0);
 expect(items[0]).toMatchObject({kind:"note",body:"蓝色文件夹在书桌上"});
 await ask("查找便签：蓝色");
 await expect(page.getByRole("dialog").getByText("蓝色文件夹在书桌上")).toBeVisible();
});
test("account lookup and cancelling replacement preserve the original",async({page})=>{
 const {ask,calls}=await start(page);
 const account="GitHub 账号：demo@example.invalid 密码：ExampleOnly!812";
 await ask(account);
 await page.getByLabel("设置独立口令").fill(pass);
 await page.getByLabel("确认口令").fill(pass);
 await page.getByText("继续",{exact:true}).click();
 await page.getByText("加密保存",{exact:true}).click();
 await expect(page.getByRole("dialog")).toHaveCount(0);
 const unlock=async()=>{
  const input=page.getByLabel("输入独立口令");if(await input.isVisible()){await input.fill(pass);await page.getByText("解锁",{exact:true}).click()}else await expect(page.getByRole("button",{name:"锁定",exact:true})).toBeVisible()
 };
 await ask("替换 GitHub 密码：ExampleNew!456");await unlock();
 let confirmed=false;
 page.once("dialog",async d=>{confirmed=true;await d.dismiss()});
 await page.getByText("加密保存",{exact:true}).click();
 await expect.poll(()=>confirmed).toBe(true);
 await page.getByRole("dialog").getByText("关闭",{exact:true}).click();
 await ask("我之前的 GitHub 密码是什么？");await unlock();
 await page.getByText("GitHub ·").click();
 await page.getByText("查看或编辑内容").click();
 await expect(page.getByLabel("便签内容")).toHaveValue(account);
 expect(calls.join()).not.toContain("ExampleOnly");
 expect(calls.join()).not.toContain("ExampleNew");
});
test("private note entry is reachable from Memo",async({page})=>{
 await start(page);
 await page.getByRole("button",{name:"Memo",exact:true}).first().click();
 await page.getByRole("button",{name:"便签",exact:true}).first().click();
 await page.getByRole("button",{name:"管理中心",exact:true}).click();
 await page.getByRole("button",{name:/本机保险箱/}).click();
 await expect(page.getByLabel("设置独立口令")).toBeVisible();
});
test("service name survives extraction of an ambiguous sk token",async({page})=>{
 const {ask,calls}=await start(page);
 const sample="sk-sampleForTestsOnly19876543210";
 await ask("帮我记一下 DeepSeek API "+sample);
 await page.getByLabel("设置独立口令").fill(pass);
 await page.getByLabel("确认口令").fill(pass);
 await page.getByText("继续",{exact:true}).click();
 await expect(page.getByLabel("便签名称")).toHaveValue("DeepSeek");
 await page.getByText("查看或编辑内容").click();
 await expect(page.getByLabel("便签内容")).toHaveValue(sample);
 expect(calls.join()).not.toContain(sample);
});
