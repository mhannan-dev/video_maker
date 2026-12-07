import {expect,test} from "@playwright/test";

test.beforeEach(async({page})=>{
  // Never let a reused local server turn an offline smoke test into billed work.
  await page.goto("/");
  await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  expect((await (await page.request.get("/api/options")).json()).fake_mode).toBe(true);
});

test("legacy video paths redirect to Generate Video",async({page})=>{
  await page.goto("/new/video");
  await expect(page).toHaveURL(/\/generate\/video$/);
  await page.goto("/");
  await expect(page).toHaveURL(/\/generate\/video$/);
});

test("pasted script hints refresh, clear after correction, and never block creation",async({page})=>{
  await page.goto("/generate/video");
  const ownMedia=page.locator("details.own-media");
  await ownMedia.locator("summary").click();
  await ownMedia.getByRole("switch",{name:/Write your own script/}).check();
  await ownMedia.getByLabel("Your script").fill("বাংলাদেশের বাজার দ্রুত বদলাচ্ছে।");
  await ownMedia.getByRole("button",{name:"Split into scenes"}).click();
  const keyword=ownMedia.getByRole("textbox",{name:"Scene 1 visual keyword"});
  await expect(keyword).toBeVisible();

  const checkBad=page.waitForResponse(response=>response.url().endsWith("/api/scripts/check"));
  await keyword.fill("শেয়ার বাজার");
  await checkBad;
  await expect(ownMedia.getByText(/Use an English search phrase/)).toBeVisible();

  const checkGood=page.waitForResponse(response=>response.url().endsWith("/api/scripts/check"));
  await keyword.fill("container port");
  await checkGood;
  await expect(ownMedia.getByText(/Use an English search phrase/)).toHaveCount(0);

  const checkVisible=page.waitForResponse(response=>response.url().endsWith("/api/scripts/check"));
  await keyword.fill("শেয়ার বাজার");
  await checkVisible;
  await expect(ownMedia.getByText(/Use an English search phrase/)).toBeVisible();
  const created=page.waitForResponse(response=>response.url().endsWith("/api/jobs")&&response.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  expect((await created).status()).toBe(201);
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
});

test("create a video, finish all steps, play and download through the range proxy",async({page})=>{
  await page.goto("/");
  await expect(page.getByLabel("Video language")).toHaveValue("bn");
  await expect(page).toHaveURL(/\/generate\/video$/);
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  await page.screenshot({path:"test-results/studio-desktop.png",fullPage:true});
  await page.getByRole("switch",{name:/Choose voice provider/}).check();
  await page.getByLabel("Voice provider",{exact:true}).selectOption("edge");
  await page.getByLabel(/What's your video about/).fill("The quiet side of the moon");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByRole("radio",{name:/^Vertical/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByText("Advanced settings",{exact:true}).click();
  await page.getByLabel("Frame rate").selectOption("25");
  // Exercise effects explicitly; the install's saved default may be off.
  await page.getByLabel("Video effects").selectOption("subtle");
  await expect(page.getByLabel("Video effects")).toHaveValue("subtle");
  const created=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const saved=await (await created).json();
  expect(saved.options.resolution).toBe("1080p");
  expect(saved.options.frame_rate).toBe(25);
  expect(saved.options.effects_mode).toBe("subtle");
  expect(saved.options.stock_search_mode).toBe("standard");
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
  await expect(page.getByText(/· 25 fps ·/)).toBeVisible();
  await expect(page.getByText(/· Bangla ·/)).toBeVisible();
  await expect(page.getByText(/Subtle effects/)).toBeVisible();
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  // The fake pipeline writes a sample quality report with one warning.
  const quality=page.getByRole("region",{name:"Quality checks"});
  await expect(quality).toBeVisible();
  await expect(quality.getByText("1 warning",{exact:true})).toBeVisible();
  await expect(quality.getByText("Short footage")).toBeVisible();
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

test("Edit & Regenerate creates a separate job and keeps the source available",async({page})=>{
  await page.goto("/generate/video");
  await page.getByLabel(/What's your video about/).fill("Original topic for regeneration");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  const firstCreated=page.waitForResponse(response=>response.url().endsWith("/api/jobs")&&response.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const source=await (await firstCreated).json();
  await expect(page).toHaveURL(new RegExp(`/jobs/${source.id}$`));
  await expect(page.getByRole("link",{name:"Edit & Regenerate"})).toBeVisible();
  await page.getByRole("link",{name:"Edit & Regenerate"}).click();
  await expect(page).toHaveURL(new RegExp(`/generate/video\\?from=${source.id}$`));
  await expect(page.getByLabel(/What's your video about/)).toHaveValue("Original topic for regeneration");
  await expect(page.getByRole("button",{name:"Generate revised video"})).toBeVisible();
  await page.getByLabel(/What's your video about/).fill("Edited regeneration topic");
  const secondCreated=page.waitForResponse(response=>response.url().endsWith("/api/jobs")&&response.request().method()==="POST");
  await page.getByRole("button",{name:"Generate revised video"}).click();
  const revised=await (await secondCreated).json();
  expect(revised.id).not.toBe(source.id);
  expect(revised.topic).toBe("Edited regeneration topic");
  await expect(page).toHaveURL(new RegExp(`/jobs/${revised.id}$`));
  await expect(page.getByRole("link",{name:"Edit & Regenerate"})).toBeVisible();
  await page.goto(`/jobs/${source.id}`);
  await expect(page.getByRole("heading",{name:"Your story is ready"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Original topic for regeneration"})).toBeVisible();
});

test("a Bangla job keeps its language through the script and subtitle demo",async({page})=>{
  await page.goto("/");
  await page.getByLabel("Video language").selectOption("bn");
  await page.getByRole("switch",{name:/Choose voice provider/}).check();
  await page.getByLabel("Voice provider",{exact:true}).selectOption("edge");
  await expect(page.getByLabel("Narration voice")).toHaveValue("bn-BD-NabanitaNeural");
  await page.getByLabel(/What's your video about/).fill("বাংলাদেশের সমুদ্রবন্দরের বাণিজ্য");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByRole("switch",{name:/Subtitles/}).check();

  const created=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const saved=await (await created).json();
  expect(saved.options.language).toBe("bn");
  expect(saved.options.voice).toBe("bn-BD-NabanitaNeural");
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
  await expect(page.getByText(/· Bangla ·/)).toBeVisible();
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();

  const jobId=new URL(page.url()).pathname.split("/").pop();
  const subtitles=await page.request.get(`/api/jobs/${jobId}/subtitles`);
  expect(subtitles.ok()).toBe(true);
  expect(await subtitles.text()).toContain("অফলাইন প্রিভিউ");
});

test("the newest finished video plays and downloads from the creation sidebar",async({page})=>{
  await page.goto("/");
  await page.getByLabel(/What's your video about/).fill("A sidebar preview story");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByRole("radio",{name:/^Vertical/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByRole("button",{name:"Create video"}).click();
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
  const jobPath=new URL(page.url()).pathname;
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await page.goto("/generate/video");
  const player=page.getByLabel("Latest video");
  await expect(player).toBeVisible();
  await expect(player).toHaveAttribute("src",`/api${jobPath}/video`);
  await expect(page.getByRole("heading",{name:"A sidebar preview story"})).toBeVisible();
  await expect(page.locator(".sidebar-player-pill")).toContainText("9:16");
  await expect(page.locator(".sidebar-player-meta")).toContainText("1080p");
  await expect(page.locator(".sidebar-player-meta")).toContainText("10s");
  expect(await player.evaluate((node:HTMLVideoElement)=>node.paused)).toBe(true);
  await expect.poll(()=>player.evaluate((node:HTMLVideoElement)=>node.readyState)).toBeGreaterThanOrEqual(2);
  expect(await player.evaluate(async(node:HTMLVideoElement)=>{node.muted=true;await node.play();return !node.paused;})).toBe(true);
  await expect(page.getByRole("link",{name:/Open project/})).toHaveAttribute("href",jobPath);
  const download=page.waitForEvent("download");
  await page.locator(".sidebar-player").getByRole("link",{name:/Download MP4/}).click();
  expect((await download).suggestedFilename()).toMatch(/\.mp4$/);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:"test-results/sidebar-player.png",fullPage:true});
});

test("new canvas selection reaches the payload, player and ratio label",async({page})=>{
  await page.goto("/");
  await page.getByRole("radio",{name:/^Portrait/}).check();
  await expect(page.locator(".idea-poster")).toHaveClass(/portrait/);
  await page.getByLabel(/What's your video about/).fill("A portrait story");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  const response=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  expect((await (await response).json()).options.format).toBe("portrait");
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await expect(page.getByLabel("Finished video")).toHaveClass(/portrait/);
  await expect(page.locator(".page-intro p")).toContainText("4:5");
  await page.screenshot({path:"test-results/studio-portrait.png",fullPage:true});
});

test("provider switching is saved and the mobile form fits its viewport",async({page})=>{
  await page.setViewportSize({width:375,height:812});
  await page.goto("/");
  await page.getByRole("switch",{name:/Choose voice provider/}).check();
  await page.getByLabel("Voice provider",{exact:true}).selectOption("elevenlabs");
  await expect(page.getByLabel("Narration voice")).toHaveValue(/.+/);
  await page.getByLabel(/What's your video about/).fill("A tiny story about the ocean");
  expect(await page.evaluate(()=>getComputedStyle(document.querySelector(".form-footer")!).position)).toBe("sticky");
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
  // Subtitles is a switch; it is locked off while there is no voiceover.
  await expect(page.getByRole("switch",{name:/Subtitles/})).toBeDisabled();
  await expect(page.getByRole("switch",{name:/Subtitles/})).not.toBeChecked();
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
  await expect(page.locator(".step-list").getByText("skipped",{exact:true})).toHaveCount(2);
});

test("music stays independent when voiceover is toggled",async({page})=>{
  const csrf=(await page.context().cookies()).find(cookie=>cookie.name==="vm_csrf")!.value;
  const imported=await page.request.post("/api/music/youtube/import",{
    headers:{Origin:new URL(page.url()).origin,"X-CSRF-Token":csrf},
    data:{filename:"offline-fixture.mp3",audio_base64:Buffer.from("ID3offline fixture").toString("base64"),title:"Offline soundtrack"},
  });
  expect(imported.status()).toBe(201);
  const track=await imported.json();
  await page.goto("/");
  const music=page.getByLabel(/Background music/);
  await music.selectOption(track.filename);
  await page.getByRole("switch",{name:/Subtitles/}).check();
  const voiceover=page.getByRole("switch",{name:/Voiceover/});
  await voiceover.uncheck();
  await expect(music).toBeEnabled();
  await expect(music).toHaveValue(track.filename);
  await expect(page.getByRole("switch",{name:/Subtitles/})).toBeDisabled();
  await voiceover.check();
  await expect(page.getByRole("switch",{name:/Subtitles/})).toBeEnabled();
  await expect(page.getByRole("switch",{name:/Subtitles/})).not.toBeChecked();
  await voiceover.uncheck();
  await page.getByLabel(/What's your video about/).fill("Ocean waves with music");
  const response=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const job=await (await response).json();
  expect(job.options.voiceover_enabled).toBe(false);
  expect(job.options.subtitles_enabled).toBe(false);
  expect(job.options.bgm).toBe(track.filename);
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await expect(page.locator(".step-list").getByText("skipped",{exact:true})).toHaveCount(2);
});

test("intelligent search choice and score explanation survive creation",async({page})=>{
  await page.getByText("Advanced settings",{exact:true}).click();
  await page.getByLabel("Stock video search").selectOption("intelligent");
  await page.getByLabel(/What's your video about/).fill("Ocean waves from an intelligent stock search");
  const response=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  expect((await (await response).json()).options.stock_search_mode).toBe("intelligent");
  await expect(page.getByText(/Intelligent stock search/,{exact:false})).toBeVisible();
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await expect(page.getByText(/Why this clip/)).toBeVisible();
  await page.getByText(/Why this clip/).click();
  await expect(page.getByText("Offline demo ranking; no live search")).toBeVisible();
  await expect(page.getByText(/Semantic relevance · 45% weight/)).toBeVisible();
  await expect(page.getByText(/Metadata continuity · 10% weight/)).toBeVisible();
});

test("a preset and a reviewed script are used for the video",async({page})=>{
  await page.getByRole("button",{name:"YouTube Short / Reel"}).click();
  await expect(page.getByRole("radio",{name:/^Vertical/})).toBeChecked();
  await page.getByLabel(/What's your video about/).fill("Why the sea is salty");
  await page.getByRole("button",{name:"Review script first"}).click();
  const review=page.getByRole("region",{name:"Review your script"});
  await expect(review).toBeVisible();
  await review.getByRole("textbox",{name:"Scene 1 narration"}).fill("Rivers carry salt to the sea, one grain at a time.");
  const created=page.waitForResponse(result=>result.url().endsWith("/api/jobs")&&result.request().method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const request=(await created).request().postDataJSON();
  expect(request.topic).toBeUndefined();
  expect(request.script.scenes[0].narration).toBe("Rivers carry salt to the sea, one grain at a time.");
  expect(request.format).toBe("vertical");
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
});

test("a finished job's credits can be copied",async({page,context})=>{
  await context.grantPermissions(["clipboard-read","clipboard-write"]);
  await page.getByLabel(/What's your video about/).fill("Credits for a demo video");
  await page.getByRole("button",{name:"Create video"}).click();
  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:/Copy credits/}).click();
  await expect(page.getByRole("button",{name:/Copied/})).toBeVisible();
  const copied=await page.evaluate(()=>navigator.clipboard.readText());
  expect(copied).toContain("Media credits");
  expect(copied.trim().endsWith("Review the video before publishing.")).toBe(true);
});
