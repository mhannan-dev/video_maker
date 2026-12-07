import {act,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {NewVideoForm,JobView} from "@/components/studio";
import type {Job,StudioOptions,UploadRecord} from "@/lib/types";
import * as client from "@/lib/api";
import {clearAssistantBridge,transferAssistantText} from "@/lib/assistant-store";

const options:StudioOptions={languages:[{code:"bn",name:"Bangla"},{code:"en",name:"English"}],default_language:"bn",elevenlabs_models:[{model_id:"eleven_multilingual_v2",can_do_text_to_speech:true,languages:["bn","en"],supports_language_code:false}],elevenlabs_model_defaults:{bn:"eleven_multilingual_v2",en:"eleven_multilingual_v2"},bgm_files:["music.mp3"],duration_presets:[10,15,20],resolution_presets:[{value:"720p",label:"HD · 720p"},{value:"1080p",label:"Full HD · 1080p"},{value:"1440p",label:"2K · 1440p"}],format_presets:[{value:"landscape",label:"Landscape",ratio:"16:9",hint:"YouTube & more"},{value:"vertical",label:"Vertical",ratio:"9:16",hint:"Shorts & Reels"}],frame_rate_presets:[{value:24,label:"24 fps · Cinematic"},{value:30,label:"30 fps · Standard"},{value:60,label:"60 fps · Smooth motion"}],defaults:{duration:15,format:"landscape",resolution:"1080p",frame_rate:30,voice:"bn-BD-NabanitaNeural",language:"bn",bgm:"random"},fake_mode:false,
  tts_providers:[{id:"edge",label:"Microsoft Edge TTS",configured:true,default_voice:"bn-BD-NabanitaNeural",default_voices:{bn:"bn-BD-NabanitaNeural",en:"en-US-AriaNeural"},voices:[{provider:"edge",voice_id:"bn-BD-NabanitaNeural",label:"Nabanita",locale:"bn-BD",languages:["bn"],gender:"Female",models:[]},{provider:"edge",voice_id:"en-US-AriaNeural",label:"Aria",locale:"en-US",languages:["en"],gender:"Female",models:[]}]},{id:"elevenlabs",label:"ElevenLabs",configured:true,default_voice:"george-id",default_voices:{bn:"george-id",en:"george-id"},voices:[{provider:"elevenlabs",voice_id:"george-id",label:"George",locale:"",languages:["multilingual"],gender:"Male",models:[]}]}]};
const base:Job={id:"20261201-153000_test",topic:"Test video",title:null,options:{duration:15,format:"vertical",voice:"en-US-AriaNeural",language:"en",bgm:"none"},status:"running",steps:{script:"done",broll:"done",voiceover:"running",subtitles:"pending",render:"pending"},attempts:[],error:null,failed_step:null,output_file:null,created_at:"2026-12-01T10:00:00Z",updated_at:"2026-12-01T10:00:00Z",source:"ui",resumable:true,queue_position:null,log:[]};
const splitResult={title:"My title",scenes:[{narration:"First line.",visual_keyword:"sea"},{narration:"Second line.",visual_keyword:"boat"}],fallback:true,hints:[]};
const clipRecord:UploadRecord={id:"c".repeat(32),kind:"clip",filename:"product.mp4",size_bytes:3,duration:2,width:1280,height:720,has_audio:true,created_at:"2026-12-05T10:00:00Z",used_by_job:null};
const voiceRecord:UploadRecord={id:"d".repeat(32),kind:"voice",filename:"voice.mp3",size_bytes:3,duration:8,width:null,height:null,has_audio:true,created_at:"2026-12-05T10:00:00Z",used_by_job:null};

afterEach(()=>{vi.restoreAllMocks();clearAssistantBridge();});

test("assistant topic and own-script handoffs fill the form and report truncation",async()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  act(()=>transferAssistantText({kind:"topic",text:"x".repeat(1000)}));
  await waitFor(()=>expect(screen.getByLabelText(/What's your video about/)).toHaveValue("x".repeat(600)));
  expect(screen.getByText(/Assistant text was cut to 600/)).toBeInTheDocument();
  act(()=>transferAssistantText({kind:"script",text:"ক".repeat(8001)}));
  await waitFor(()=>expect(screen.getByLabelText("Your script")).toHaveValue("ক".repeat(8000)));
  expect(screen.getByText(/Assistant text was cut to 8,000/)).toBeInTheDocument();
  expect(screen.getByText("Your own media").closest("details")).toHaveAttribute("open");
});

function chooseOwnScript(text="First line. Second line."){
  fireEvent.click(screen.getByRole("switch",{name:/Write your own script/}));
  fireEvent.change(screen.getByLabelText("Your script"),{target:{value:text}});
  fireEvent.click(screen.getByRole("button",{name:"Split into scenes"}));
}
function jobPayload(request:ReturnType<typeof vi.spyOn>){
  const call=request.mock.calls.find((call:unknown[])=>call[0]==="/jobs") as unknown[]|undefined;
  return JSON.parse((call![1] as {body:string}).body);
}

test("the form without own media sends the same request as before",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean waves"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=jobPayload(request);
  expect(payload.topic).toBe("Ocean waves");
  expect(payload).not.toHaveProperty("script");
  expect(payload).not.toHaveProperty("voice_upload_id");
  expect(payload).not.toHaveProperty("scene_clips");
});

test("splitting a script lists editable scenes and submits the creator's words",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  await screen.findByLabelText("Video title");
  const splitCall=request.mock.calls.find(call=>call[0]==="/scripts/split");
  expect(JSON.parse(splitCall![1]!.body as string)).toEqual({text:"First line. Second line.",language:"bn",duration:15});
  expect(screen.getByLabelText("Video title")).toHaveValue("My title");
  expect(screen.getByLabelText("Scene 1 visual keyword")).toHaveValue("sea");
  expect(screen.getByText("Scenes were grouped into sentence blocks without AI.")).toBeInTheDocument();
  await waitFor(()=>expect(screen.queryByLabelText(/What's your video about/)).not.toBeInTheDocument());
  expect(screen.getByText("Set by your script.")).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Video title"),{target:{value:"Edited title"}});
  fireEvent.change(screen.getByLabelText("Scene 2 visual keyword"),{target:{value:"river"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request.mock.calls.some(call=>call[0]==="/jobs")).toBe(true));
  const payload=jobPayload(request);
  expect(payload).not.toHaveProperty("topic");
  expect(payload.script).toEqual({title:"Edited title",scenes:[{narration:"First line.",visual_keyword:"sea"},{narration:"Second line.",visual_keyword:"river"}]});
});

test("a scene clip uploads with progress, keeps its sound and is submitted",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  let finish!: (record:UploadRecord)=>void;
  const upload=vi.spyOn(client,"uploadFile").mockImplementation((kind,file,onProgress)=>{
    onProgress?.(42);
    return new Promise<UploadRecord>(resolve=>{finish=resolve;});
  });
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  await screen.findByLabelText("Scene 1 visual keyword");
  const file=new File([new Uint8Array([1,2,3])],"product.mp4",{type:"video/mp4"});
  fireEvent.change(screen.getByLabelText("Add your clip for scene 1"),{target:{files:[file]}});
  await waitFor(()=>expect(upload).toHaveBeenCalledWith("clip",file,expect.any(Function)));
  expect(await screen.findByText("Uploading clip for scene 1… 42%")).toBeInTheDocument();
  finish(clipRecord);
  expect(await screen.findByText("product.mp4")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox",{name:/Keep clip sound for scene 1/}));
  await act(async()=>{});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request.mock.calls.some(call=>call[0]==="/jobs")).toBe(true));
  expect(jobPayload(request).scene_clips).toEqual([{scene:1,upload_id:clipRecord.id,keep_audio:true}]);
});

test("editing the script clears scenes and clip assignments",async()=>{
  vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  vi.spyOn(client,"uploadFile").mockResolvedValue(clipRecord);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  await screen.findByLabelText("Scene 1 visual keyword");
  fireEvent.change(screen.getByLabelText("Add your clip for scene 1"),{target:{files:[new File([new Uint8Array([1])],"product.mp4")]}});
  await screen.findByText("product.mp4");
  fireEvent.change(screen.getByLabelText("Your script"),{target:{value:"A brand new narration."}});
  expect(screen.queryByLabelText("Scene 1 visual keyword")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Video title")).not.toBeInTheDocument();
  expect(screen.queryByText("product.mp4")).not.toBeInTheDocument();
  expect(screen.queryByText("Set by your script.")).not.toBeInTheDocument();
});

test("a voice recording is enabled by a script and replaces text-to-speech",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  vi.spyOn(client,"uploadFile").mockResolvedValue(voiceRecord);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Write your own script/}));
  expect(screen.queryByLabelText("Use my voice recording")).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Your script"),{target:{value:"First line. Second line."}});
  fireEvent.click(screen.getByRole("button",{name:"Split into scenes"}));
  const input=await screen.findByLabelText("Use my voice recording");
  expect(input).toBeEnabled();
  fireEvent.change(input,{target:{files:[new File([new Uint8Array([1])],"voice.mp3")]}});
  expect(await screen.findByText("voice.mp3")).toBeInTheDocument();
  expect(await screen.findByText("Set by your recording.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request.mock.calls.some(call=>call[0]==="/jobs")).toBe(true));
  const payload=jobPayload(request);
  expect(payload.voice_upload_id).toBe(voiceRecord.id);
  expect(payload.voiceover_enabled).toBe(true);
  expect(payload).not.toHaveProperty("voice");
  expect(payload).not.toHaveProperty("tts_provider");
});

test("job page credits creator clips and a recorded narration",()=>{
  render(<JobView job={{...base,options:{...base.options,voice_recording:true}}} sources={[{scene_index:1,provider:"user",video_id:"u",page_url:"",author:"You",keyword:"product"}]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Your recording/)).toBeInTheDocument();
  const row=screen.getAllByRole("row")[1];
  expect(row).toHaveTextContent("Your clip");
  expect(row).toHaveTextContent("Provided by you");
});

test("an upload that finishes after the script was edited is discarded, not attached",async()=>{
  vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  const removed=vi.spyOn(client,"deleteUpload").mockResolvedValue();
  let finish!:(record:UploadRecord)=>void;
  vi.spyOn(client,"uploadFile").mockImplementation(()=>new Promise<UploadRecord>(resolve=>{finish=resolve;}));
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  await screen.findByLabelText("Scene 1 visual keyword");
  fireEvent.change(screen.getByLabelText("Add your clip for scene 1"),{target:{files:[new File([new Uint8Array([1])],"product.mp4")]}});
  await screen.findByText(/Uploading clip for scene 1/);
  expect(screen.getByLabelText("Add your clip for scene 1")).toBeDisabled();   // no second upload for the slot
  expect(screen.getByRole("button",{name:"Create video"})).toBeDisabled();       // the job waits for uploads
  fireEvent.change(screen.getByLabelText("Your script"),{target:{value:"First line. Second line."}});
  fireEvent.click(screen.getByRole("button",{name:"Split into scenes"}));
  await screen.findByLabelText("Scene 1 visual keyword");
  await act(async()=>{finish(clipRecord);});
  expect(screen.queryByText("product.mp4")).not.toBeInTheDocument();
  expect(removed).toHaveBeenCalledWith(clipRecord.id);
});

test("an empty keyword is flagged and blocks the job",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  const keyword=await screen.findByLabelText("Scene 2 visual keyword");
  fireEvent.change(keyword,{target:{value:"   "}});
  expect(keyword).toHaveAttribute("aria-invalid","true");
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect((await screen.findAllByText("Give scene 2 a visual keyword.")).length).toBeGreaterThanOrEqual(2);
  expect(request.mock.calls.some(call=>call[0]==="/jobs")).toBe(false);
});

test("own-media errors from the server are shown, and a 404 on remove still removes",async()=>{
  vi.spyOn(client,"api").mockImplementation(async (path:string)=>{
    if(path==="/scripts/split")return splitResult;
    throw new client.FieldErrors({scene_clips:"Choose one of your uploaded clips"});
  });
  vi.spyOn(client,"uploadFile").mockResolvedValue(clipRecord);
  vi.spyOn(client,"deleteUpload").mockRejectedValue(new client.ActionError("Not found",404));
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  await screen.findByLabelText("Scene 1 visual keyword");
  fireEvent.change(screen.getByLabelText("Add your clip for scene 1"),{target:{files:[new File([new Uint8Array([1])],"product.mp4")]}});
  await screen.findByText("product.mp4");
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(await screen.findByText("Choose one of your uploaded clips")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Remove clip from scene 1"}));
  await waitFor(()=>expect(screen.queryByText("product.mp4")).not.toBeInTheDocument());
});

test("with a recording, subtitles stay available when the voiceover switch is off",async()=>{
  vi.spyOn(client,"api").mockImplementation(async (path:string)=>path==="/scripts/split"?splitResult:base);
  vi.spyOn(client,"uploadFile").mockResolvedValue(voiceRecord);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  chooseOwnScript();
  fireEvent.change(await screen.findByLabelText("Use my voice recording"),{target:{files:[new File([new Uint8Array([1])],"voice.mp3")]}});
  await screen.findByText("voice.mp3");
  fireEvent.click(screen.getByRole("switch",{name:/^Voiceover/}));
  expect(screen.getByRole("switch",{name:/^Subtitles/})).toBeEnabled();
});

test("the job page says the recording set the length",()=>{
  render(<JobView job={{...base,options:{...base.options,custom_script:true,voice_recording:true}}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Length set by your recording/)).toBeInTheDocument();
  expect(screen.queryByText(/second target/)).not.toBeInTheDocument();
});
