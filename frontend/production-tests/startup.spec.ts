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
 await expect(page.locator(".user-bubble").filter({hasText:q})).toBeVisible();
 await expect(page.getByText("生产包测试通过",{exact:true}).last()).toBeVisible();
 expect(errors).toEqual([]);
});
