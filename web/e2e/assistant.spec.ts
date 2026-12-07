import {expect,test} from "@playwright/test";

test.beforeEach(async({page})=>{
  await page.goto("/");await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  expect((await (await page.request.get("/api/options")).json()).fake_mode).toBe(true);
});

test("assistant reply flows into the script form at desktop and 375 px",async({page})=>{
  await page.setViewportSize({width:1440,height:900});
  await page.getByRole("button",{name:"Light",exact:true}).click();
  await page.route("**/api/assistant/config",route=>route.fulfill({json:{available:true,model:"offline-assistant"}}));
  let requestBody:Record<string,unknown>|undefined;
  await page.route("**/api/assistant/chat",async route=>{
    requestBody=route.request().postDataJSON();
    await route.fulfill({contentType:"text/event-stream",body:'event: delta\ndata: {"text":"Try this.\\n```script\\nThe ocean holds a quiet story.\\n```"}\n\nevent: done\ndata: {}\n\n'});
  });
  await page.getByLabel(/What's your video about/).fill("Ocean waves");
  await page.getByRole("button",{name:"Assistant",exact:true}).click();
  await page.getByLabel("Message the assistant").fill("Write a short script");
  await page.getByRole("button",{name:"Send",exact:true}).click();
  await page.getByRole("button",{name:"Use as my script"}).click();
  await expect(page.getByLabel("Your script")).toHaveValue("The ocean holds a quiet story.");
  expect(requestBody?.context).toMatchObject({page:"/generate/video",topic:"Ocean waves"});
  await page.screenshot({path:"test-results/assistant-desktop.png",fullPage:true});
  await page.evaluate(()=>{document.documentElement.dataset.theme="dark";});
  await page.screenshot({path:"test-results/assistant-desktop-dark.png",fullPage:true});
  await page.setViewportSize({width:375,height:812});
  const dialog=page.getByRole("dialog",{name:"Assistant"});await expect(dialog).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:"test-results/assistant-mobile.png",fullPage:true});
  await page.keyboard.press("Escape");await expect(dialog).not.toBeVisible();
});

test("Next API rewrite forwards incremental SSE before provider completion",async({page})=>{
  const timing=await page.evaluate(async()=>{
    const csrf=document.cookie.split("; ").find(item=>item.startsWith("vm_csrf="))!.slice(8);
    const started=performance.now();
    const response=await fetch("/api/assistant/chat",{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":decodeURIComponent(csrf)},
      body:JSON.stringify({messages:[{role:"user",content:"Offline proxy test"}],language:"en",context:{page:"/generate/video",topic:null,duration:15,format:"vertical"}})});
    const reader=response.body!.getReader();let first=0,output="";const decoder=new TextDecoder();
    while(true){const chunk=await reader.read();if(chunk.done)break;output+=decoder.decode(chunk.value);if(!first&&output.includes("event: delta"))first=performance.now()-started;}
    return {status:response.status,first,total:performance.now()-started,output};
  });
  expect(timing.status).toBe(200);expect(timing.output).toContain("event: done");
  expect(timing.total-timing.first).toBeGreaterThan(750);
});
