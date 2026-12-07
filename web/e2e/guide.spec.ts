import {expect,test} from "@playwright/test";

test.beforeEach(async({page})=>{
  await page.goto("/");
  await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
});

for(const viewport of [{name:"desktop",width:1440,height:900},{name:"mobile",width:375,height:812}]){
  test(`the video guide opens by keyboard on ${viewport.name}, fits the screen and creates no job`,async({page})=>{
    await page.setViewportSize({width:viewport.width,height:viewport.height});
    const jobsBefore=(await (await page.request.get("/api/jobs")).json()).length;
    const posts:string[]=[];
    page.on("request",request=>{if(request.method()!=="GET"&&request.url().includes("/api/jobs"))posts.push(request.url());});

    const link=page.getByRole("navigation",{name:"Main navigation"}).getByRole("link",{name:"Video guide"});
    await link.focus();
    await expect(link).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/guide$/);
    await expect(link).toHaveAttribute("aria-current","page");
    await expect(page.getByRole("heading",{level:1})).toContainText("topic");
    await expect(page.getByRole("heading",{name:"নিজের media"})).toBeVisible();
    await expect(page.getByRole("heading",{name:"উদাহরণ: জিংক script থেকে voiceover ও video"})).toBeVisible();
    await expect(page.getByRole("table",{name:"Generate Video: কোথায় কী দেবেন"})).toBeVisible();
    await expect(page.getByLabel("জিংক narration sample")).toContainText("জিংক আমাদের শরীরের প্রয়োজনীয় একটি খনিজ");
    await expect(page.getByText("Import and select track").first()).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);
    await page.screenshot({path:`test-results/guide-${viewport.name}.png`,fullPage:true});

    // The guide only links back to the form; reading it never submits or changes a job.
    expect(posts).toEqual([]);
    expect((await (await page.request.get("/api/jobs")).json()).length).toBe(jobsBefore);
    await page.getByRole("link",{name:"Start a Generate Video"}).click();
    await expect(page).toHaveURL(/\/generate\/video$/);
  });
}
