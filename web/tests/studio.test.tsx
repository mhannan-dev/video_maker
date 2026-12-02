import {fireEvent,render,screen,waitFor} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {NewVideoForm,JobView,HistoryTable,SetupList} from "@/components/studio";
import {FieldErrors} from "@/lib/api";
import type {Job,StudioOptions} from "@/lib/types";
import * as client from "@/lib/api";

const options:StudioOptions={voices:[{name:"aria",locale:"en-US",gender:"Female"}],bgm_files:["music.mp3"],duration_presets:[10,15,20,30,60],resolution_presets:[{value:"720p",label:"HD · 720p"},{value:"1440p",label:"2K · 1440p"}],defaults:{duration:60,format:"landscape",resolution:"720p",voice:"aria",bgm:"random"},fake_mode:false,
  tts_providers:[{id:"edge",label:"Microsoft Edge TTS",configured:true,default_voice:"aria",voices:[{name:"aria",locale:"en-US",gender:"Female"}]},{id:"elevenlabs",label:"ElevenLabs",configured:true,default_voice:"george-id",voices:[{name:"george-id",label:"George",locale:"Multilingual",gender:"Male"}]}]};
const base:Job={id:"20261201-153000_test",topic:"Test video",title:null,options:{duration:15,format:"vertical",voice:"aria",language:"English",bgm:"none"},status:"running",steps:{script:"done",broll:"done",voiceover:"running",subtitles:"pending",render:"pending"},attempts:[],error:null,failed_step:null,output_file:null,created_at:"2026-12-01T10:00:00Z",updated_at:"2026-12-01T10:00:00Z",source:"ui",resumable:true,queue_position:null,log:[]};
afterEach(()=>vi.restoreAllMocks());
test("empty topic is blocked and duration defaults to fifteen",async()=>{
  const request=vi.spyOn(client,"api"),created=vi.fn();
  render(<NewVideoForm options={options} status={[]} onCreated={created}/>);
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(screen.getByRole("alert")).toHaveTextContent("Tell us");
  expect(request).not.toHaveBeenCalled();
});
test("server field errors retain the topic",async()=>{
  vi.spyOn(client,"api").mockRejectedValue(new FieldErrors({bgm:"Unknown track"}));
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Why do stars shine?"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await screen.findByText("Unknown track");
  expect(screen.getByLabelText(/What's your video about/)).toHaveValue("Why do stars shine?");
});
test("form warns about missing prerequisites",()=>{
  render(<NewVideoForm options={options} status={[{name:"DeepSeek",ok:false,hint:"Set DEEPSEEK_API_KEY in .env",required:true}]} onCreated={vi.fn()}/>);
  expect(screen.getByRole("alert")).toHaveTextContent("DEEPSEEK_API_KEY");
});
test("switching provider switches voices and sends the selected provider",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base),created=vi.fn();
  render(<NewVideoForm options={options} status={[]} onCreated={created}/>);
  fireEvent.change(screen.getByLabelText("Voice provider"),{target:{value:"elevenlabs"}});
  expect(screen.getByLabelText("Narration voice")).toHaveValue("george-id");
  expect(screen.queryByRole("option",{name:/aria/})).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A new story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(created).toHaveBeenCalledWith(base));
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.tts_provider).toBe("elevenlabs");expect(payload.voice).toBe("george-id");
});
test("selected video resolution is sent with the new job",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText("Video resolution"),{target:{value:"1440p"}});
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A sharper story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).resolution).toBe("1440p");
});
test.each(["queued","running","failed","cancelled","interrupted","succeeded"] as const)("job actions for %s",status=>{
  render(<JobView job={{...base,status}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.queryByRole("button",{name:"Cancel"})!==null).toBe(["queued","running"].includes(status));
  expect(screen.queryByRole("button",{name:/Resume/})!==null).toBe(["failed","cancelled","interrupted"].includes(status));
  expect(screen.getByText("Voiceover")).toBeInTheDocument();
});
test("cancel asks for confirmation and resume errors are shown",async()=>{
  const action=vi.fn(),confirm=vi.spyOn(window,"confirm").mockReturnValue(false);
  const view=render(<JobView job={base} sources={[]} onAction={action}/>);
  fireEvent.click(screen.getByRole("button",{name:"Cancel"}));expect(confirm).toHaveBeenCalled();expect(action).not.toHaveBeenCalled();
  view.rerender(<JobView job={{...base,status:"failed"}} sources={[]} onAction={async()=>{throw new Error("Still stopping");}}/>);
  fireEvent.click(screen.getByRole("button",{name:/Resume/}));await screen.findByText("Still stopping");
});
test("finished vertical video has a player, download and safe source links",()=>{
  render(<JobView job={{...base,status:"succeeded"}} sources={[{scene_index:1,provider:"pexels",video_id:"1",page_url:"https://www.pexels.com/video/1",author:"Creator",keyword:"ocean"}]} onAction={vi.fn()}/>);
  expect(screen.getByLabelText("Finished video")).toHaveClass("vertical");
  expect(screen.getByRole("link",{name:"Download MP4"})).toHaveAttribute("href",expect.stringContaining("download=1"));
  expect(screen.getByRole("link",{name:/View clip/})).toHaveAttribute("rel","noopener");
  expect(screen.getByRole("link",{name:/View clip/})).toHaveAttribute("target","_blank");
});
test("history filters by status and labels CLI runs",()=>{
  render(<HistoryTable jobs={[{...base,topic:"Failed project",status:"failed",source:"cli"},{...base,id:"second",topic:"Completed project",status:"succeeded"}]}/>);
  fireEvent.change(screen.getByLabelText("Filter by status"),{target:{value:"failed"}});
  expect(screen.getByRole("link",{name:/^Failed project/})).toBeInTheDocument();
  expect(screen.queryByText("Completed project")).not.toBeInTheDocument();
  expect(screen.getByText("CLI run")).toBeInTheDocument();
});
test("setup shows readiness and fix hints",()=>{
  render(<SetupList items={[{name:"DeepSeek",ok:false,hint:"Set DEEPSEEK_API_KEY in .env",required:true},{name:"FFmpeg",ok:true,hint:"On PATH",required:true}]}/>);
  expect(screen.getByText("Missing")).toBeInTheDocument();expect(screen.getByText("Ready")).toBeInTheDocument();
  expect(screen.getByText("Set DEEPSEEK_API_KEY in .env")).toBeInTheDocument();
});

test("subtitle generation can be disabled for a new video",async()=>{
 const request=vi.spyOn(client,"api").mockResolvedValue(base);
 render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
 expect(screen.getByLabelText("Subtitles")).toHaveValue("enabled");
 fireEvent.change(screen.getByLabelText("Subtitles"),{target:{value:"disabled"}});
 fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean"}});
 fireEvent.click(screen.getByRole("button",{name:"Create video"}));
 await waitFor(()=>expect(request).toHaveBeenCalled());
 expect(JSON.parse(request.mock.calls[0][1]!.body as string).subtitles_enabled).toBe(false);
});
