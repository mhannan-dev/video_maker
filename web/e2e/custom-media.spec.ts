import {expect,test} from "@playwright/test";
import {execFileSync} from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const script="The morning market wakes slowly. Vendors arrange bright fruit under striped awnings. A first cup of tea steams in the cool air.";

function wavFile(seconds=1,rate=8000){
  const data=Buffer.alloc(seconds*rate*2);
  const header=Buffer.alloc(44);
  header.write("RIFF",0);
  header.writeUInt32LE(36+data.length,4);
  header.write("WAVE",8);
  header.write("fmt ",12);
  header.writeUInt32LE(16,16);
  header.writeUInt16LE(1,20);
  header.writeUInt16LE(1,22);
  header.writeUInt32LE(rate,24);
  header.writeUInt32LE(rate*2,28);
  header.writeUInt16LE(2,32);
  header.writeUInt16LE(16,34);
  header.write("data",36);
  header.writeUInt32LE(data.length,40);
  return Buffer.concat([header,data]);
}

function ffmpegPath(){
  const name=process.platform==="win32"?"ffmpeg.exe":"ffmpeg";
  const bundled=path.resolve(__dirname,"../../.tools/ffmpeg/ffmpeg-9.1-essentials_build/bin",name);
  return fs.existsSync(bundled)?bundled:"ffmpeg";
}

async function login(page:import("@playwright/test").Page){
  await page.goto("/");
  await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
}

async function openOwnMedia(page:import("@playwright/test").Page){
  const details=page.locator("details.own-media");
  if(!(await details.getAttribute("open")))await details.locator("summary").click();
  await details.getByRole("switch",{name:/Write your own script/}).check();
  await details.getByLabel("Your script").fill(script);
  await details.getByRole("button",{name:"Split into scenes"}).click();
  await expect(details.getByLabel("Video title")).toBeVisible();
  return details;
}

test.beforeEach(async({page})=>{
  await login(page);
  await page.getByLabel("Video language").selectOption("en");
});

test("own script, voice recording and a scene clip finish with creator credits",async({page})=>{
  const details=await openOwnMedia(page);
  await details.getByLabel("Add your clip for scene 1").setInputFiles(path.resolve(__dirname,"../../fast_api/tests/fixtures/fake_video.mp4"));
  await expect(details.getByText("fake_video.mp4")).toBeVisible();
  await details.getByRole("checkbox",{name:/Keep clip sound for scene 1/}).check();
  await details.getByLabel("Use my voice recording").setInputFiles({name:"voice.wav",mimeType:"audio/wav",buffer:wavFile()});
  await expect(details.getByText("voice.wav")).toBeVisible();
  await expect(page.getByText("Set by your recording.")).toBeVisible();

  const created=page.waitForRequest(result=>result.url().endsWith("/api/jobs")&&result.method()==="POST");
  await page.getByRole("button",{name:"Create video"}).click();
  const job=JSON.parse((await created).postData()!);
  expect(job.script.scenes.map((scene:{narration:string})=>scene.narration).join(" ")).toBe(script);
  expect(job.voice_upload_id).toEqual(expect.any(String));
  expect(job.scene_clips).toEqual([{scene:1,upload_id:expect.any(String),keep_audio:true}]);
  expect(job.voiceover_enabled).toBe(true);
  expect(job).not.toHaveProperty("topic");
  expect(job).not.toHaveProperty("voice");
  expect(job).not.toHaveProperty("tts_provider");

  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await expect(page.getByText(/Your recording/)).toBeVisible();
  const sources=page.locator(".sources-table");
  await expect(sources.getByText("Your clip")).toBeVisible();
  await expect(sources.getByText("Provided by you")).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
});

test("the expanded own-media form has no horizontal overflow on a phone",async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto("/generate/video");
  const details=await openOwnMedia(page);
  await details.getByLabel("Add your clip for scene 1").scrollIntoViewIfNeeded();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:"test-results/own-media-mobile.png",fullPage:true});
});

test("a 60 MB clip arrives intact through the production /api proxy",async({page},testInfo)=>{
  test.setTimeout(240000);
  const target=testInfo.outputPath("big-clip.mp4");
  fs.mkdirSync(path.dirname(target),{recursive:true});
  if(!fs.existsSync(target)||fs.statSync(target).size<60*1024*1024){
    execFileSync(ffmpegPath(),["-y","-f","lavfi","-i","testsrc2=size=1280x720:rate=30","-t","20","-c:v","libx264","-preset","ultrafast","-b:v","30M","-maxrate","30M","-bufsize","60M","-x264-params","nal-hrd=cbr","-pix_fmt","yuv420p","-an",target],{stdio:"ignore"});
  }
  const bytes=fs.readFileSync(target);
  expect(bytes.length).toBeGreaterThanOrEqual(60*1024*1024);
  const csrf=(await page.context().cookies()).find(cookie=>cookie.name==="vm_csrf")!.value;
  const headers={Origin:new URL(page.url()).origin,"X-CSRF-Token":csrf};
  const response=await page.request.post("/api/uploads?kind=clip&filename=big-clip.mp4",{headers,data:bytes});
  expect(response.status()).toBe(201);
  const record=await response.json();
  expect(record.size_bytes).toBe(bytes.length);
  expect(record.kind).toBe("clip");
  const removed=await page.request.delete(`/api/uploads/${record.id}`,{headers});
  expect(removed.status()).toBe(204);
});
