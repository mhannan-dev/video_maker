import {render,screen} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {NewVideoForm} from "@/components/studio";
import {latestSucceededJob} from "@/lib/latest-job";
import type {Job,StudioOptions} from "@/lib/types";

const options:StudioOptions={languages:[{code:"bn",name:"Bangla"},{code:"en",name:"English"}],default_language:"bn",elevenlabs_models:[],elevenlabs_model_defaults:{bn:"eleven_multilingual_v2",en:"eleven_multilingual_v2"},tts_providers:[{id:"edge",label:"Microsoft Edge TTS",configured:true,default_voice:"bn-BD-NabanitaNeural",default_voices:{bn:"bn-BD-NabanitaNeural",en:"en-US-AriaNeural"},voices:[{provider:"edge",voice_id:"bn-BD-NabanitaNeural",label:"Nabanita",locale:"bn-BD",languages:["bn"],gender:"Female",models:[]},{provider:"edge",voice_id:"en-US-AriaNeural",label:"Aria",locale:"en-US",languages:["en"],gender:"Female",models:[]}]},{id:"elevenlabs",label:"ElevenLabs",configured:true,default_voice:"voice-id",default_voices:{bn:"voice-id",en:"voice-id"},voices:[]}],bgm_files:[],duration_presets:[15],resolution_presets:[{value:"720p",label:"HD · 720p"}],format_presets:[{value:"landscape",label:"Landscape",ratio:"16:9",hint:""},{value:"vertical",label:"Vertical",ratio:"9:16",hint:""}],frame_rate_presets:[{value:30,label:"30 fps"}],defaults:{duration:15,format:"landscape",resolution:"720p",frame_rate:30,voice:"bn-BD-NabanitaNeural",language:"bn",bgm:"none"},fake_mode:false};
const job=(id:string,patch:Partial<Job>={}):Job=>({id,topic:`Topic ${id}`,title:null,options:{duration:15,format:"vertical",resolution:"720p",voice:"aria",language:"English",bgm:"none"},status:"succeeded",steps:{script:"done",broll:"done",voiceover:"done",subtitles:"skipped",render:"done"},attempts:[],error:null,failed_step:null,output_file:`${id}.mp4`,created_at:"2026-12-04T10:00:00Z",updated_at:"2026-12-04T10:00:00Z",source:"ui",resumable:true,queue_position:null,log:[],...patch});
afterEach(()=>vi.restoreAllMocks());

test("latest success ignores other statuses and missing outputs, newest wins, id breaks ties",()=>{
  expect(latestSucceededJob(undefined)).toBeNull();
  expect(latestSucceededJob([])).toBeNull();
  expect(latestSucceededJob([job("a",{status:"failed"}),job("b",{status:"running"}),job("c",{output_file:null}),job("d",{output_file:""})])).toBeNull();
  const old=job("old",{created_at:"2026-12-01T10:00:00Z"});
  const recent=job("recent",{created_at:"2026-12-03T10:00:00Z"});
  const newerFailure=job("z-failed",{status:"failed",created_at:"2026-12-05T10:00:00Z"});
  expect(latestSucceededJob([old,recent,newerFailure])?.id).toBe("recent");
  expect(latestSucceededJob([job("20261204-a"),job("20261204-b")])?.id).toBe("20261204-b");
  expect(latestSucceededJob([job("20261204-b"),job("20261204-a")])?.id).toBe("20261204-b");
});

test("sidebar shows the latest video with controls, metadata and links",()=>{
  const {container}=render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()} latestJob={job("20261204-101010_sea",{title:"The sea"})}/>);
  const video=screen.getByLabelText("Latest video") as HTMLVideoElement;
  expect(video.tagName).toBe("VIDEO");
  expect(video).toHaveAttribute("src","/api/jobs/20261204-101010_sea/video");
  expect(video).toHaveAttribute("controls");
  expect(video).toHaveAttribute("playsinline");
  expect(video).toHaveAttribute("preload","metadata");
  expect(video).not.toHaveAttribute("autoplay");
  expect(screen.getByRole("heading",{name:"The sea"})).toBeInTheDocument();
  expect(screen.getByText(/Ready · 9:16/)).toBeInTheDocument();
  expect(screen.getByText("720p · 15s target")).toBeInTheDocument();
  expect(screen.getByRole("link",{name:/Open project/})).toHaveAttribute("href","/jobs/20261204-101010_sea");
  expect(screen.getByRole("link",{name:/Download MP4/})).toHaveAttribute("href","/api/jobs/20261204-101010_sea/video?download=1");
  expect(container.querySelector(".sidebar-player-frame.vertical")).not.toBeNull();
  // The live canvas/caption preview stays below the player.
  expect(container.querySelector(".idea-poster.landscape")).toHaveAttribute("aria-hidden","true");
  expect(screen.getByText("One idea. Five simple steps.")).toBeInTheDocument();
});

test("without a finished video the inspiration poster stays and is hidden from assistive tech",()=>{
  const {container}=render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.queryByLabelText("Latest video")).not.toBeInTheDocument();
  expect(container.querySelector(".idea-poster")).toHaveAttribute("aria-hidden","true");
  expect(screen.getByText("One idea. Five simple steps.")).toBeInTheDocument();
});

test("an unknown canvas uses the 16:9 frame",()=>{
  const {container}=render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()} latestJob={job("x",{options:{duration:10,format:"panorama" as never,voice:"aria",language:"English",bgm:"none"}})}/>);
  expect(container.querySelector(".sidebar-player-frame.landscape")).not.toBeNull();
  expect(screen.getByText("1080p · 10s target")).toBeInTheDocument();
});
