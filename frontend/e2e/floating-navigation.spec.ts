import {test,expect} from "@playwright/test";

test("May capsule opens native modules without losing a draft",async({page})=>{
 const data:Record<string,unknown>={
  auth:{singleUser:true,user:{id:"demo",username:"May"}},
  threads:{threads:[],revision:1},
  config:{available:true,vision:true,search:true},
 };
 await page.route("**/api/**",route=>{
  const key=new URL(route.request().url()).pathname.slice(5);
  return route.fulfill({json:data[key]??{items:[],boards:[],sources:[],articles:[],tasks:[],reports:[],plans:[],signals:[]}});
 });
 await page.goto("/");
 const nav=page.getByRole("navigation",{name:"主导航"});
 const draft=page.locator(".composebox textarea");
 await expect(nav).toBeVisible();
 await draft.fill("保留这条草稿");
 for(const name of ["Memo","MIO"]){
  await nav.getByRole("button",{name,exact:true}).click();
  const screen=page.getByRole("region",{name,exact:true});
  await expect(screen).toBeVisible();
  await screen.getByRole("button",{name:"返回 May"}).click();
  await expect(draft).toHaveValue("保留这条草稿");
 }
 await nav.getByRole("button",{name:"更多"}).click();
 await expect(page.getByRole("dialog",{name:"更多操作"})).toBeVisible();
 await page.keyboard.press("Escape");
 await expect(page.getByRole("dialog",{name:"更多操作"})).toHaveCount(0);
 await page.getByRole("button",{name:"回复方式",exact:true}).click();
 await expect(page.locator(".settings-screen")).toBeVisible();
});
