import {expect,test} from "@playwright/test";

test.beforeEach(async({page})=>{
  // Never let a reused local server turn an offline smoke test into billed work.
  await page.goto("/");
  await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  expect((await (await page.request.get("/api/options")).json()).fake_mode).toBe(true);
});

test("create a video, finish all steps, play and download through the range proxy",async({page})=>{
  await page.goto("/");
  await expect(page).toHaveURL(/\/new\/video$/);
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  await page.screenshot({path:"test-results/studio-desktop.png",fullPage:true});
  await page.getByRole("switch",{name:/Choose voice provider/}).check();
  await page.getByLabel("Voice provider",{exact:true}).selectOption("edge");
  await page.getByLabel(/What's your video about/).fill("The quiet side of the moon");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByRole("radio",{name:/^Vertical/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByLabel("Frame rate").selectOption("25");
  await page.getByRole("button",{name:"Create video"}).click();
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
  await expect(page.getByText(/· 25 fps ·/)).toBeVisible();
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  // Subtitles are off by default, so that step is skipped rather than done.
  await expect(page.locator(".step-list").getByText("done",{exact:true})).toHaveCount(4);
  await expect(page.locator(".step-list").getByText("skipped",{exact:true})).toHaveCount(1);
  const video=page.getByLabel("Finished video");
  await expect(video).toBeVisible();
  await expect.poll(()=>video.evaluate((node:HTMLVideoElement)=>node.readyState)).toBeGreaterThanOrEqual(2);
  const playing=await video.evaluate(async(node:HTMLVideoElement)=>{node.muted=true;await node.play();return !node.paused;});
  expect(playing).toBe(true);
  const url=await video.getAttribute("src");
  const range=await page.request.get(url!,{headers:{Range:"bytes=0-127"}});
  expect(range.status()).toBe(206);
  expect(range.headers()["content-range"]).toMatch(/^bytes 0-127\//);
  expect((await range.body()).length).toBe(128);
  const download=page.waitForEvent("download");
  await page.getByRole("link",{name:"Download MP4"}).click();
  expect((await download).suggestedFilename()).toMatch(/\.mp4$/);
  await expect(page.getByRole("link",{name:/View clip/})).toHaveAttribute("rel","noopener");
  await page.screenshot({path:"test-results/studio-video.png",fullPage:true});
});

test("provider switching is saved and the mobile form fits its viewport",async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto("/");
  await page.getByRole("switch",{name:/Choose voice provider/}).check();
  await page.getByLabel("Voice provider",{exact:true}).selectOption("elevenlabs");
  await expect(page.getByLabel("Narration voice")).toHaveValue(/.+/);
  await page.getByLabel(/What's your video about/).fill("A tiny story about the ocean");
  const response=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  expect((await (await response).json()).options.tts_provider).toBe("elevenlabs");
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:"test-results/studio-mobile.png",fullPage:true});
});

test("voiceover can be disabled for a silent video",async({page})=>{
  await page.goto("/");
  await page.getByRole("switch",{name:/Voiceover/}).uncheck();
  await expect(page.getByLabel("Subtitles")).toBeDisabled();
  await expect(page.getByLabel("Subtitles")).toHaveValue("disabled");
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByLabel(/What's your video about/).fill("A quiet ocean");
  const response=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const job=await (await response).json();
  expect(job.options.voiceover_enabled).toBe(false);
  expect(job.options.subtitles_enabled).toBe(false);
  expect(job.options.bgm).toBe("none");
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await expect(page.locator(".progress-panel .panel-heading p")).toContainText("Silent");
});
