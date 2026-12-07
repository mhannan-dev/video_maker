import {act,fireEvent,render,screen,waitFor,within} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {NewVideoForm,JobView,HistoryTable,SetupList} from "@/components/studio";
import {FieldErrors} from "@/lib/api";
import type {Job,StatusItem,StudioOptions,UploadRecord} from "@/lib/types";
import {DRAFT_STORAGE_KEY,DRAFT_VERSION,writeDraft} from "@/lib/new-video-draft";
import * as client from "@/lib/api";

const options:StudioOptions={languages:[{code:"bn",name:"Bangla"},{code:"en",name:"English"}],default_language:"bn",elevenlabs_models:[{model_id:"eleven_multilingual_v2",can_do_text_to_speech:true,languages:["bn","en"],supports_language_code:false}],elevenlabs_model_defaults:{bn:"eleven_multilingual_v2",en:"eleven_multilingual_v2"},bgm_files:["music.mp3"],duration_presets:[10,15,20],resolution_presets:[{value:"720p",label:"HD · 720p"},{value:"1080p",label:"Full HD · 1080p"},{value:"1440p",label:"2K · 1440p"}],format_presets:[{value:"landscape",label:"Landscape",ratio:"16:9",hint:"YouTube & more"},{value:"vertical",label:"Vertical",ratio:"9:16",hint:"Shorts & Reels"},{value:"square",label:"Square",ratio:"1:1",hint:"Social square"},{value:"portrait",label:"Portrait",ratio:"4:5",hint:"Feed portrait"},{value:"cinema",label:"Cinema",ratio:"21:9",hint:"Cinematic widescreen"}],frame_rate_presets:[{value:24,label:"24 fps · Cinematic"},{value:25,label:"25 fps · Broadcast (PAL)"},{value:30,label:"30 fps · Standard"},{value:60,label:"60 fps · Smooth motion"}],defaults:{duration:15,format:"landscape",resolution:"1080p",frame_rate:30,voice:"bn-BD-NabanitaNeural",language:"bn",bgm:"random"},fake_mode:false,
  tts_providers:[{id:"edge",label:"Microsoft Edge TTS",configured:true,default_voice:"bn-BD-NabanitaNeural",default_voices:{bn:"bn-BD-NabanitaNeural",en:"en-US-AriaNeural"},voices:[{provider:"edge",voice_id:"bn-BD-NabanitaNeural",label:"Nabanita",locale:"bn-BD",languages:["bn"],gender:"Female",models:[]},{provider:"edge",voice_id:"en-US-AriaNeural",label:"Aria",locale:"en-US",languages:["en"],gender:"Female",models:[]}]},{id:"elevenlabs",label:"ElevenLabs",configured:true,default_voice:"george-id",default_voices:{bn:"george-id",en:"george-id"},voices:[{provider:"elevenlabs",voice_id:"george-id",label:"George",locale:"",languages:["multilingual"],gender:"Male",models:[]}]}]};
const base:Job={id:"20261201-153000_test",topic:"Test video",title:null,options:{duration:15,format:"vertical",voice:"en-US-AriaNeural",language:"en",bgm:"none"},status:"running",steps:{script:"done",broll:"done",voiceover:"running",subtitles:"pending",render:"pending"},attempts:[],error:null,failed_step:null,output_file:null,created_at:"2026-12-01T10:00:00Z",updated_at:"2026-12-01T10:00:00Z",source:"ui",resumable:true,queue_position:null,log:[]};
afterEach(()=>vi.restoreAllMocks());

test("subtle effects are initially selected and saved, and can be switched off",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText("Video effects")).toHaveValue("subtle");
  expect(screen.getByText(/Gentle zoom and pan/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean waves"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(1));
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).effects_mode).toBe("subtle");
  fireEvent.change(screen.getByLabelText("Video effects"),{target:{value:"off"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(2));
  expect(JSON.parse(request.mock.calls[1][1]!.body as string).effects_mode).toBe("off");
});

test.each(["image","video"] as const)("AI %s generation is opt-in and submitted with the job",async(mode)=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={{...options,visual_generation:{modes:["off","image","video"],default:"off",configured:true,image_model:"black-forest-labs/flux-schnell",video_model:"google/veo-3.1-fast",max_scenes:3}}} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText("Unmatched scene visuals")).toHaveValue("off");
  fireEvent.change(screen.getByLabelText("Unmatched scene visuals"),{target:{value:mode}});
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Rare coral reef"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).visual_generation_mode).toBe(mode);
});

test("AI generated source shows its model without stock source links",()=>{
  render(<JobView job={base} sources={[{scene_index:1,provider:"replicate",video_id:"prediction",page_url:"",author:"",keyword:"reef",kind:"photo",model:"black-forest-labs/flux-schnell",generation_mode:"image",license_url:"https://example.test/license"}]} onAction={vi.fn()}/>);
  expect(screen.getByText("AI image · black-forest-labs/flux-schnell")).toBeInTheDocument();
  expect(screen.queryByRole("link",{name:/Licence/})).not.toBeInTheDocument();
});

test("job identifies subtle effects and shows cutaway source and licence",()=>{
  render(<JobView job={{...base,options:{...base.options,effects_mode:"subtle"}}} sources={[{
    scene_index:1,provider:"pexels",video_id:"1",page_url:"",author:"Main author",keyword:"ocean",
    cutaway:{provider:"pixabay",video_id:"2",page_url:"https://pixabay.com/videos/2/",author:"Cutaway author",keyword:"waves",license_url:"https://pixabay.com/service/license-summary/"},
  }]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Subtle effects/)).toBeInTheDocument();
  expect(screen.getByText("Cutaway · pixabay")).toBeInTheDocument();
  expect(screen.getByRole("link",{name:"View cutaway ↗"})).toHaveAttribute("href","https://pixabay.com/videos/2/");
  expect(screen.getByRole("link",{name:"Cutaway licence"})).toHaveAttribute("rel","noopener");
});

test("legacy job identifies effects off",()=>{
  render(<JobView job={base} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Effects off/)).toBeInTheDocument();
});

test("Edit & Regenerate is available for terminal jobs only",()=>{
  const {rerender}=render(<JobView job={base} sources={[]} onAction={vi.fn()}/>);
  expect(screen.queryByRole("link",{name:"Edit & Regenerate"})).not.toBeInTheDocument();
  const finished={...base,status:"succeeded" as const,output_file:"video.mp4"};
  rerender(<JobView job={finished} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByRole("link",{name:"Edit & Regenerate"})).toHaveAttribute("href",`/generate/video?from=${encodeURIComponent(base.id)}`);
});

test("regeneration preloads editable settings and reviewed script into the form",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  const savedScript={title:"Original story",scenes:[{narration:"A revised opening scene",visual_keyword:"Container ship"}]};
  const initialJob={source_job_id:base.id,topic:"Original topic",options:{duration:10,format:"vertical" as const,resolution:"720p" as const,frame_rate:25 as const,language:"en" as const,voice:"en-US-AriaNeural",voiceover_enabled:true,subtitles_enabled:true,subtitle_style:"highlight" as const,subtitle_position:"top" as const,subtitle_size:"large" as const,subtitle_color:"yellow" as const,subtitle_highlight_color:"green" as const,subtitle_words:4,burn_subtitles:true,bgm:"none",tts_provider:"edge" as const,stock_search_mode:"standard" as const,effects_mode:"off" as const,frame_fit:"blur" as const},script:savedScript,script_mode:"review" as const,custom_media:{voice_recording:false,scene_clips:[],scene_clip_count:0}};
  render(<NewVideoForm options={options} status={[]} initialJob={initialJob} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText(/What's your video about/)).toHaveValue("Original topic");
  expect(screen.getByLabelText("Video language")).toHaveValue("en");
  expect(screen.getByRole("radio",{name:/10\s*sec/})).toBeChecked();
  expect(screen.getByRole("radio",{name:/^Vertical/})).toBeChecked();
  expect(screen.getByText("A revised opening scene")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Advanced settings",{exact:true}));
  expect(screen.getByLabelText("Frame rate")).toHaveValue("25");
  expect(screen.getByLabelText("Footage fit")).toHaveValue("blur");
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Edited topic"}});
  fireEvent.click(screen.getByRole("button",{name:"Generate revised video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(1));
  const createCall=request.mock.calls.find(([path])=>path==="/jobs")!;
  const payload=JSON.parse(createCall[1]!.body as string);
  expect(payload.topic).toBe("Edited topic");
  expect(payload.duration).toBe(10);
  expect(payload.frame_fit).toBe("blur");
  expect(payload.script).toEqual(savedScript);
});

test("creator script regeneration preloads Own Media and explains media re-upload",()=>{
  const initialJob={source_job_id:base.id,topic:"Creator script",options:{duration:10,format:"vertical" as const,language:"bn" as const,bgm:"none"},script:{title:"Creator's title",scenes:[{narration:"My exact narration remains unchanged.",visual_keyword:"Dhaka skyline"}]},script_mode:"creator" as const,custom_media:{voice_recording:true,scene_clips:[1],scene_clip_count:1}};
  render(<NewVideoForm options={options} status={[]} initialJob={initialJob} onCreated={vi.fn()}/>);
  expect(screen.getByText(/Re-upload the original voice recording or scene clips/)).toBeInTheDocument();
  expect(screen.getByLabelText("Your script")).toHaveValue("My exact narration remains unchanged.");
  expect(screen.getByLabelText("Scene 1 visual keyword")).toHaveValue("Dhaka skyline");
});
test("intelligent search is saved in the payload when ready",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={{...options,stock_search:{available:true,embedding_ready:true,weights:{semantic:.45,quality:.2,keyword:.15,aspect:.1,continuity:.1}}}} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText("Stock video search"),{target:{value:"intelligent"}});
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean waves"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).stock_search_mode).toBe("intelligent");
});

test("missing intelligent search setup blocks submission while standard remains usable",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText("Stock video search")).toHaveValue("standard");
  fireEvent.change(screen.getByLabelText("Stock video search"),{target:{value:"intelligent"}});
  expect(screen.getByRole("button",{name:"Create video"})).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("Intelligent search needs setup");
  fireEvent.change(screen.getByLabelText("Stock video search"),{target:{value:"standard"}});
  expect(screen.getByRole("button",{name:"Create video"})).toBeEnabled();
});

test.each(["standard","intelligent"] as const)("search mode honours the install default %s",async(mode)=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={{...options,defaults:{...options.defaults,stock_search_mode:mode},stock_search:{available:true,embedding_ready:true,weights:{semantic:.45,quality:.2,keyword:.15,aspect:.1,continuity:.1}}}} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText("Stock video search")).toHaveValue(mode);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean waves"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).stock_search_mode).toBe(mode);
});

test("legacy jobs show standard search without a ranking explanation",()=>{
  render(<JobView job={base} sources={[{scene_index:1,provider:"pexels",video_id:"1",page_url:"",author:"Author",keyword:"ocean"}]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Standard stock search/)).toBeInTheDocument();
  expect(screen.queryByText(/Why this clip/)).not.toBeInTheDocument();
});

test("ranked footage exposes the score and honest metadata basis",()=>{
  const components={semantic:.8,quality:.8,keyword:.8,aspect:.8,continuity:.8};
  render(<JobView job={{...base,options:{...base.options,stock_search_mode:"intelligent"}}} sources={[{scene_index:1,provider:"pexels",video_id:"1",page_url:"",author:"Author",keyword:"ocean",ranking:{total:.8,components,weights:{semantic:.45,quality:.2,keyword:.15,aspect:.1,continuity:.1},reason:"Best weighted match",basis:"Metadata only; no frame analysis"}}]} onAction={vi.fn()}/>);
  expect(screen.getByText("Why this clip · 80.0%")).toBeInTheDocument();
  expect(screen.getByText(/Semantic relevance · 45% weight/)).toBeInTheDocument();
  expect(screen.getByText(/Metadata quality · 20% weight/)).toBeInTheDocument();
  expect(screen.getByText(/Keyword relevance · 15% weight/)).toBeInTheDocument();
  expect(screen.getByText(/Aspect ratio fit · 10% weight/)).toBeInTheDocument();
  expect(screen.getByText(/Metadata continuity · 10% weight/)).toBeInTheDocument();
  expect(screen.getByText("Metadata only; no frame analysis")).toBeInTheDocument();
});
test("empty topic is blocked and duration defaults to fifteen",async()=>{
  const request=vi.spyOn(client,"api"),created=vi.fn();
  render(<NewVideoForm options={options} status={[]} onCreated={created}/>);
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(screen.getByRole("alert")).toHaveTextContent("Tell us");
  expect(request).not.toHaveBeenCalled();
});
test("duration prompt is clear and choices stop at twenty seconds",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByText("How long should the video be?")).toBeInTheDocument();
  expect(screen.getByRole("radio",{name:/20\s*sec/})).toBeInTheDocument();
  expect(screen.queryByRole("radio",{name:/30\s*sec|60\s*sec/})).not.toBeInTheDocument();
});
test.each(["x","ক","😀"])("topic accepts the 10-second limit after trimming: %s",async(character)=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("radio",{name:/10\s*sec/}));
  const topic=character.repeat(400);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:`  ${topic}  `}});
  expect(screen.getByText("400/400")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).topic).toBe(topic);
});

test.each(["x","ক","😀"])("topic blocks over the 10-second limit: %s",async(character)=>{
  const request=vi.spyOn(client,"api");
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("radio",{name:/10\s*sec/}));
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:character.repeat(401)}});
  expect(screen.getByText("401/400")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(screen.getByRole("alert")).toHaveTextContent("Keep your topic within 400 characters.");
  expect(request).not.toHaveBeenCalled();
});

test("changing duration from ten to twenty seconds updates the topic limit",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("radio",{name:/10\s*sec/}));
  const topic="x".repeat(800);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:topic}});
  expect(screen.getByText("800/400")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(screen.getByRole("alert")).toHaveTextContent("Keep your topic within 400 characters.");
  fireEvent.click(screen.getByRole("radio",{name:/20\s*sec/}));
  expect(screen.getByText("800/800")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).topic).toBe(topic);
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
test("shows local TTS fallback readiness without making it a prerequisite",()=>{
  const withFallbacks={...options,tts_fallbacks:[
    {id:"piper" as const,label:"Piper",ready:true,hint:"Downloads Bengali voice on first fallback use (about 77 MB)"},
  ]};
  render(<NewVideoForm options={withFallbacks} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByTestId("tts-fallback-hint")).toHaveTextContent("Piper");
  expect(screen.getByTestId("tts-fallback-hint")).toHaveTextContent("77 MB");
  expect(screen.getByRole("button",{name:"Create video"})).toBeEnabled();
});
test("allows a missing primary TTS key when a local fallback is ready",()=>{
  const withFallbacks={...options,tts_providers:options.tts_providers!.map(item=>item.id==="elevenlabs"?{...item,configured:false}:item),tts_fallbacks:[
    {id:"piper" as const,label:"Piper",ready:true,hint:"Bengali voice will download on first fallback use"},
  ]};
  const status:StatusItem[]=[{name:"ElevenLabs",ok:false,hint:"Set ELEVENLABS_API_KEY",required:false,required_for:["voiceover"]}];
  render(<NewVideoForm options={withFallbacks} status={status} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Choose voice provider/}));
  fireEvent.change(screen.getByLabelText("Voice provider"),{target:{value:"elevenlabs"}});
  expect(screen.queryByText("Set ELEVENLABS_API_KEY")).not.toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Create video"})).toBeEnabled();
});
test("conditional setup warnings follow the selected narration and subtitle modes",()=>{
  const status:StatusItem[]=[
    {name:"ElevenLabs",ok:false,hint:"Set ELEVENLABS_API_KEY in .env",required:false,required_for:["voiceover"]},
    {name:"FFmpeg subtitles",ok:false,hint:"Install FFmpeg with the subtitles filter",required:false,required_for:["subtitles"]},
  ];
  render(<NewVideoForm options={options} status={status} onCreated={vi.fn()}/>);
  expect(screen.queryByText("Set ELEVENLABS_API_KEY in .env")).not.toBeInTheDocument();
  expect(screen.queryByText("Install FFmpeg with the subtitles filter")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/Choose voice provider/}));
  fireEvent.change(screen.getByLabelText("Voice provider"),{target:{value:"elevenlabs"}});
  expect(screen.getByText("Set ELEVENLABS_API_KEY in .env")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
  expect(screen.getByText("Install FFmpeg with the subtitles filter")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/Voiceover/}));
  expect(screen.queryByText("Set ELEVENLABS_API_KEY in .env")).not.toBeInTheDocument();
  expect(screen.queryByText("Install FFmpeg with the subtitles filter")).not.toBeInTheDocument();
});
test("switching provider switches voices and sends the selected provider",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base),created=vi.fn();
  render(<NewVideoForm options={options} status={[]} onCreated={created}/>);
  expect(screen.queryByLabelText("Voice provider")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/Choose voice provider/}));
  fireEvent.change(screen.getByLabelText("Voice provider"),{target:{value:"elevenlabs"}});
  expect(screen.getByLabelText("Narration voice")).toHaveValue("george-id");
  expect(screen.queryByRole("option",{name:/aria/})).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A new story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(created).toHaveBeenCalledWith(base));
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.tts_provider).toBe("elevenlabs");expect(payload.voice).toBe("george-id");
});
test("Bangla is the default language and is submitted with its default voice",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText("Video language")).toHaveValue("bn");
  expect(screen.getByLabelText("Narration voice")).toHaveValue("bn-BD-NabanitaNeural");
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"ঢাকার যানজট"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.language).toBe("bn");expect(payload.voice).toBe("bn-BD-NabanitaNeural");
});
test("switching to English filters voices and selects the English default",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText("Video language"),{target:{value:"en"}});
  expect(screen.getByLabelText("Narration voice")).toHaveValue("en-US-AriaNeural");
  expect(screen.getByRole("option",{name:/Aria/})).toBeInTheDocument();
  expect(screen.queryByRole("option",{name:/Nabanita/})).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean waves"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.language).toBe("en");expect(payload.voice).toBe("en-US-AriaNeural");
});
test("known unsupported ElevenLabs model blocks a Bangla job",()=>{
  const unsupported={...options,elevenlabs_models:[{...options.elevenlabs_models[0],languages:["en"]}]};
  render(<NewVideoForm options={unsupported} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Choose voice provider/}));
  fireEvent.change(screen.getByLabelText("Voice provider"),{target:{value:"elevenlabs"}});
  expect(screen.getByRole("alert")).toHaveTextContent("does not support Bangla");
  expect(screen.getByRole("button",{name:"Create video"})).toBeDisabled();
});
test("history and job detail show the selected language",()=>{
  const bangla={...base,options:{...base.options,language:"bn" as const}};
  const {rerender}=render(<HistoryTable jobs={[bangla]}/>);
  expect(screen.getByRole("columnheader",{name:"LANGUAGE"})).toBeInTheDocument();
  expect(screen.getByText("Bangla")).toBeInTheDocument();
  rerender(<JobView job={bangla} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/· Bangla ·/)).toBeInTheDocument();
});
test("selected video resolution is sent with the new job",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByRole("option",{name:"Full HD · 1080p"})).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Video resolution"),{target:{value:"1080p"}});
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A sharper story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).resolution).toBe("1080p");
});
test("chosen frame rate is sent as a number",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByLabelText("Frame rate")).toHaveValue("30");
  fireEvent.change(screen.getByLabelText("Frame rate"),{target:{value:"60"}});
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A smooth story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).frame_rate).toBe(60);
});
test("untouched frame rate sends the studio default",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={{...options,defaults:{...options.defaults,frame_rate:25}}} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A broadcast story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).frame_rate).toBe(25);
});
test("job detail shows the frame rate, defaulting to 30",()=>{
  const {unmount}=render(<JobView job={{...base,options:{...base.options,frame_rate:25}}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/· 25 fps ·/)).toBeInTheDocument();
  unmount();
  render(<JobView job={base} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/· 30 fps ·/)).toBeInTheDocument();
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
test("canvas picker shows all five formats and submits square",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  for(const label of ["Landscape","Vertical","Square","Portrait","Cinema"])
    expect(screen.getByRole("radio",{name:new RegExp(label)})).toBeInTheDocument();
  expect(screen.getByText("4:5 · Feed portrait")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("radio",{name:/Square/}));
  expect(document.querySelector(".idea-poster")).toHaveClass("square");
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A square story"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).format).toBe("square");
});

test("job detail and player use portrait ratio and class",()=>{
  render(<JobView job={{...base,status:"succeeded",options:{...base.options,format:"portrait"}}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByLabelText("Finished video")).toHaveClass("portrait");
  expect(screen.getByText(/4:5/)).toBeInTheDocument();
});

test("history shows each job's canvas ratio",()=>{
  render(<HistoryTable jobs={[
    {...base,id:"square",topic:"Square project",options:{...base.options,format:"square"}},
    {...base,id:"cinema",topic:"Cinema project",options:{...base.options,format:"cinema"}},
  ]}/>);
  expect(screen.getByText("1:1")).toBeInTheDocument();
  expect(screen.getByText("21:9")).toBeInTheDocument();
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
  fireEvent.click(screen.getByRole("button",{name:/^Failed/}));
  expect(screen.getByRole("button",{name:/^Failed/})).toHaveAttribute("aria-pressed","true");
  expect(screen.getByRole("link",{name:/^Failed project/})).toBeInTheDocument();
  expect(screen.queryByText("Completed project")).not.toBeInTheDocument();
  expect(screen.getByText("CLI run")).toBeInTheDocument();
});
test("history quick filters group statuses and show counts",()=>{
  render(<HistoryTable jobs={[{...base,id:"q",topic:"Queued one",status:"queued"},{...base,id:"r",topic:"Running one",status:"running"},{...base,id:"c",topic:"Cancelled one",status:"cancelled"},{...base,id:"i",topic:"Interrupted one",status:"interrupted"},{...base,id:"s",topic:"Done one",status:"succeeded"}]}/>);
  expect(screen.getByRole("button",{name:"In progress2"})).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Stopped2"}));
  expect(screen.getByText("Cancelled one")).toBeInTheDocument();
  expect(screen.getByText("Interrupted one")).toBeInTheDocument();
  expect(screen.queryByText("Done one")).not.toBeInTheDocument();
});
test("history search matches title, topic and language, and can be cleared",()=>{
  render(<HistoryTable jobs={[{...base,id:"a",title:"Ocean secrets",topic:"Deep sea life"},{...base,id:"b",title:null,topic:"Why do we dream"}]}/>);
  const box=screen.getByRole("searchbox",{name:"Search projects"});
  fireEvent.change(box,{target:{value:"DREAM"}});
  expect(screen.getByText("Why do we dream")).toBeInTheDocument();
  expect(screen.queryByText("Ocean secrets")).not.toBeInTheDocument();
  fireEvent.change(box,{target:{value:"deep sea"}});
  expect(screen.getByText("Ocean secrets")).toBeInTheDocument();
  fireEvent.change(box,{target:{value:"nothing like this"}});
  expect(screen.getByText("No projects match")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Clear search and filters"}));
  expect(screen.getByText("Ocean secrets")).toBeInTheDocument();
  expect(screen.getByText("Why do we dream")).toBeInTheDocument();
});
test("history pages ten projects at a time and resets the page on search",()=>{
  const many=Array.from({length:23},(_,index)=>({...base,id:`job-${index+1}`,title:`Project ${index+1}`,topic:`Topic ${index+1}`}));
  render(<HistoryTable jobs={many}/>);
  expect(screen.getByText("Showing 1–10 of 23")).toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Previous"})).toBeDisabled();
  fireEvent.click(screen.getByRole("button",{name:"Next"}));
  fireEvent.click(screen.getByRole("button",{name:"Next"}));
  expect(screen.getByText("Page 3 of 3")).toBeInTheDocument();
  expect(screen.getByText("Showing 21–23 of 23")).toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Next"})).toBeDisabled();
  expect(screen.getByText("Project 23")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("searchbox",{name:"Search projects"}),{target:{value:"topic"}});
  expect(screen.getByText("Showing 1–10 of 23")).toBeInTheDocument();
  expect(screen.getByText("Page 1 of 3")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("searchbox",{name:"Search projects"}),{target:{value:"Project 23"}});
  expect(screen.getByText("Project 23")).toBeInTheDocument();
  expect(screen.queryByText("Project 22")).not.toBeInTheDocument();
  expect(screen.queryByRole("navigation",{name:"Project pages"})).not.toBeInTheDocument();
});
test("jobs list offers Edit & Regenerate on inactive rows only",()=>{
  render(<HistoryTable onRemove={vi.fn()} jobs={[{...base,id:"done 1",topic:"Done project",status:"succeeded"},{...base,id:"run",topic:"Running project",status:"running"},{...base,id:"q",topic:"Queued project",status:"queued"},{...base,id:"f",topic:"Failed project",status:"failed"}]}/>);
  expect(screen.getByRole("link",{name:"Edit & Regenerate Done project"})).toHaveAttribute("href","/generate/video?from=done%201");
  expect(screen.getByRole("link",{name:"Edit & Regenerate Failed project"})).toHaveAttribute("href","/generate/video?from=f");
  expect(screen.queryByRole("link",{name:"Edit & Regenerate Running project"})).not.toBeInTheDocument();
  expect(screen.queryByRole("link",{name:"Edit & Regenerate Queued project"})).not.toBeInTheDocument();
});
test("compact history has no search, filters or pages",()=>{
  render(<HistoryTable compact jobs={Array.from({length:12},(_,index)=>({...base,id:`c-${index}`,topic:`Topic ${index}`}))}/>);
  expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
  expect(screen.queryByRole("group",{name:"Quick filters"})).not.toBeInTheDocument();
  expect(screen.queryByRole("navigation",{name:"Project pages"})).not.toBeInTheDocument();
  expect(screen.getAllByRole("row")).toHaveLength(6);
});
test("history dates are stable across locales",()=>{
  render(<HistoryTable jobs={[{...base,created_at:"2026-12-01T10:00:00Z"}]}/>);
  expect(screen.getByText("Dec 1, 2026")).toBeInTheDocument();
});
test("setup shows readiness and fix hints",()=>{
  render(<SetupList items={[{name:"DeepSeek",ok:false,hint:"Set DEEPSEEK_API_KEY in .env",required:true},{name:"FFmpeg",ok:true,hint:"On PATH",required:true}]}/>);
  expect(screen.getByText("Missing")).toBeInTheDocument();expect(screen.getByText("Ready")).toBeInTheDocument();
  expect(screen.getByText("Set DEEPSEEK_API_KEY in .env")).toBeInTheDocument();
});

test.each([false,true])("Generate Videos default to no subtitles and allow opt-in: %s",async(enabled)=>{
 const request=vi.spyOn(client,"api").mockResolvedValue(base);
 render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
 expect(screen.getByRole("switch",{name:/Subtitles/})).not.toBeChecked();
 if(enabled) fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
 fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean"}});
 fireEvent.click(screen.getByRole("button",{name:"Create video"}));
 await waitFor(()=>expect(request).toHaveBeenCalled());
 const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
 expect(payload.subtitles_enabled).toBe(enabled);
 if(!enabled) expect(payload).not.toHaveProperty("subtitle_style");
});

test("caption controls are hidden when off and send only changed fields",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.queryByLabelText("Caption style")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
  expect(screen.getByLabelText("Caption style")).toHaveValue("outline");
  fireEvent.change(screen.getByLabelText("Caption style"),{target:{value:"box"}});
  fireEvent.change(screen.getByLabelText("Caption position"),{target:{value:"top"}});
  fireEvent.change(screen.getByLabelText("Caption size"),{target:{value:"large"}});
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.subtitle_style).toBe("box");
  expect(payload.subtitle_position).toBe("top");
  expect(payload.subtitle_size).toBe("large");
  expect(payload).not.toHaveProperty("subtitle_color");
  expect(payload).not.toHaveProperty("subtitle_words");
  expect(payload).not.toHaveProperty("burn_subtitles");
});

test("highlight colour appears only for highlight and burn delivery is sent",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
  expect(screen.queryByLabelText("Highlight colour")).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Caption style"),{target:{value:"highlight"}});
  expect(screen.getByLabelText("Highlight colour")).toHaveValue("yellow");
  fireEvent.change(screen.getByLabelText("Highlight colour"),{target:{value:"cyan"}});
  fireEvent.change(screen.getByLabelText("Text colour"),{target:{value:"yellow"}});
  fireEvent.change(screen.getByLabelText("Words per caption"),{target:{value:"3"}});
  fireEvent.click(screen.getByRole("switch",{name:/Burn into video/}));
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.subtitle_style).toBe("highlight");
  expect(payload.subtitle_highlight_color).toBe("cyan");
  expect(payload.subtitle_color).toBe("yellow");
  expect(payload.subtitle_words).toBe(3);
  expect(payload.burn_subtitles).toBe(false);
});

test("caption preview reflects style, position, size and colours",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
  const caption=document.querySelector(".poster-caption");
  expect(caption).toHaveClass("outline","bottom","medium","text-white");
  fireEvent.change(screen.getByLabelText("Caption position"),{target:{value:"middle"}});
  fireEvent.change(screen.getByLabelText("Caption size"),{target:{value:"large"}});
  fireEvent.change(screen.getByLabelText("Text colour"),{target:{value:"yellow"}});
  fireEvent.change(screen.getByLabelText("Caption style"),{target:{value:"highlight"}});
  expect(caption).toHaveClass("highlight","middle","large","text-yellow","highlight-yellow");
  expect(caption).toHaveTextContent("Speak with confidence");
});

test("job detail shows caption settings and a subtitle download",()=>{
  const job={...base,status:"succeeded" as const,output_file:"video.mp4",options:{...base.options,subtitles_enabled:true,subtitle_style:"highlight" as const,subtitle_position:"top" as const,subtitle_size:"large" as const,subtitle_color:"yellow" as const,subtitle_highlight_color:"green" as const,subtitle_words:3,burn_subtitles:false}};
  render(<JobView job={job} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Subtitles: Highlight, top, large, yellow, 3 words, file only/)).toBeInTheDocument();
  expect(screen.getByRole("link",{name:"Download SRT"})).toHaveAttribute("href",`/api/jobs/${job.id}/subtitles`);
});

test("job detail labels subtitles off without a download",()=>{
  render(<JobView job={{...base,status:"succeeded",output_file:"video.mp4"}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getByText(/Subtitles: off/)).toBeInTheDocument();
  expect(screen.queryByRole("link",{name:"Download SRT"})).not.toBeInTheDocument();
});

test("voiceover defaults on for legacy options and disabling it locks subtitles while keeping BGM independent",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  const voiceover=screen.getByRole("switch",{name:/Voiceover/});
  expect(voiceover).toBeChecked();
  fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
  fireEvent.change(screen.getByLabelText(/Background music/),{target:{value:"music.mp3"}});
  fireEvent.click(voiceover);
  expect(screen.queryByLabelText("Narration voice")).not.toBeInTheDocument();
  expect(screen.queryByRole("switch",{name:/Choose voice provider/})).not.toBeInTheDocument();
  expect(screen.getByRole("switch",{name:/Subtitles/})).toBeDisabled();
  expect(screen.getByRole("switch",{name:/Subtitles/})).not.toBeChecked();
  expect(screen.getByLabelText(/Background music/)).toBeEnabled();
  fireEvent.click(voiceover);
  expect(screen.getByRole("switch",{name:/Subtitles/})).toBeEnabled();
  expect(screen.getByRole("switch",{name:/Subtitles/})).not.toBeChecked();
  fireEvent.click(voiceover);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"A quiet ocean"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.voiceover_enabled).toBe(false);
  expect(payload.subtitles_enabled).toBe(false);
  expect(payload.bgm).toBe("music.mp3");
  expect(payload).not.toHaveProperty("voice");
  expect(payload).not.toHaveProperty("tts_provider");
});

test("voiceover defaults off when the studio config says so, and does not require TTS readiness",()=>{
  const unavailable={...options,defaults:{...options.defaults,voiceover_enabled:false},tts_providers:options.tts_providers!.map(provider=>({...provider,configured:false}))};
  render(<NewVideoForm options={unavailable} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByRole("switch",{name:/Voiceover/})).not.toBeChecked();
  expect(screen.queryByLabelText("Narration voice")).not.toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Create video"})).toBeEnabled();
});

test("BGM copy and caption preview reflect the selected mode",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.queryByText("CAPTION PREVIEW")).not.toBeInTheDocument();
  expect(screen.getByRole("option",{name:"No music · Voiceover only"})).toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/Subtitles/}));
  expect(screen.getByText("CAPTION PREVIEW")).toBeInTheDocument();
  const voiceover=screen.getByRole("switch",{name:/Voiceover/});
  fireEvent.click(voiceover);
  expect(screen.queryByText("CAPTION PREVIEW")).not.toBeInTheDocument();
  expect(screen.getByRole("option",{name:"No music · Silent video"})).toBeInTheDocument();
});

test.each([
  [{voiceover_enabled:false,bgm:"music.mp3"},"Music only"],
  [{voiceover_enabled:false,bgm:"none"},"Silent"],
  [{bgm:"none"},"Voiceover only"],
  [{voiceover_enabled:true,bgm:"music.mp3"},"Voiceover + music"],
] as const)("job detail and progress show the saved audio mode", (audioOptions, label)=>{
  render(<JobView job={{...base,options:{...base.options,...audioOptions}}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.getAllByText((_,element)=>element?.tagName==="P" && element.textContent?.includes(label)===true).length).toBeGreaterThan(0);
});

test("non-narrated job details omit the TTS provider",()=>{
  render(<JobView job={{...base,options:{...base.options,voiceover_enabled:false,bgm:"music.mp3"}}} sources={[]} onAction={vi.fn()}/>);
  expect(screen.queryByText(/Edge TTS/)).not.toBeInTheDocument();
});


test("turning the provider switch off hides the provider and restores the default voice",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  const toggle=screen.getByRole("switch",{name:/Choose voice provider/});
  expect(toggle).not.toBeChecked();
  fireEvent.click(toggle);
  fireEvent.change(screen.getByLabelText("Voice provider"),{target:{value:"elevenlabs"}});
  fireEvent.click(toggle);
  expect(screen.queryByLabelText("Voice provider")).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Default voice"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.tts_provider).toBe("edge");expect(payload.voice).toBe("bn-BD-NabanitaNeural");
});
test("an example topic fills the topic box and matching duration",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("button",{name:/আম/}));
  expect((screen.getByLabelText(/What's your video about/) as HTMLTextAreaElement).value).toMatch(/^আম নিয়ে ভিডিও।.*মৌসুমের আম খান।$/);
  expect(screen.getByRole("radio",{name:/20\s*sec/})).toBeChecked();
  fireEvent.click(screen.getByRole("button",{name:/পিঁপড়ার শক্তি/}));
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalled());
  const payload=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(payload.topic).toMatch(/^পিঁপড়া/);expect(payload.duration).toBe(15);
});

test("footage rows label videos, photos and text cards",()=>{
  render(<JobView job={base} sources={[
    {scene_index:1,kind:"video",provider:"pexels",video_id:"1",page_url:"https://www.pexels.com/video/1/",author:"Video author",keyword:"ocean",license_url:"https://www.pexels.com/license/"},
    {scene_index:2,kind:"photo",provider:"pixabay",video_id:"2",page_url:"https://pixabay.com/photos/2/",author:"Photo author",keyword:"mango",license_url:"https://pixabay.com/service/license-summary/"},
    {scene_index:3,kind:"card",provider:"generated",video_id:"",page_url:"",author:"",keyword:"rare thing"},
  ]} onAction={vi.fn()}/>);
  const rows=screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(3);
  expect(rows[0]).toHaveTextContent("pexels");
  expect(rows[0].querySelectorAll("a")).toHaveLength(2);
  expect(rows[1]).toHaveTextContent("pixabay · Photo");
  expect(rows[1].querySelector("a.licence-link")).toHaveAttribute("href","https://pixabay.com/service/license-summary/");
  expect(rows[2]).toHaveTextContent("Text card · no footage found");
  expect(rows[2].querySelectorAll("a")).toHaveLength(0);
});

test("AI generation defaults off, and an unconfigured provider is flagged without blocking creation",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  const generation={modes:["off","image","video"] as ("off"|"image"|"video")[],default:"off" as const,configured:false,image_model:"black-forest-labs/flux-schnell",video_model:"google/veo-3.1-fast",max_scenes:3};
  render(<NewVideoForm options={{...options,visual_generation:generation}} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByText(/Up to 3 scenes can be generated per video/)).toBeInTheDocument();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Rare coral reef"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(1));
  expect(JSON.parse(request.mock.calls[0][1]!.body as string).visual_generation_mode ?? "off").toBe("off");
  fireEvent.change(screen.getByLabelText("Unmatched scene visuals"),{target:{value:"image"}});
  expect(screen.getByRole("status")).toHaveTextContent(/not configured|text-card fallback/i);
  expect(screen.getByRole("button",{name:"Create video"})).toBeEnabled();
});

// --- Presets, advanced settings and script review (add-studio-presets-and-script-review) ---

test("a preset fills canvas, length and effects, leaves subtitles off, and each stays editable",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(base);
  render(<NewVideoForm options={{...options,defaults:{...options.defaults,voiceover_enabled:true}}} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("button",{name:"YouTube Short / Reel"}));
  expect(screen.getByRole("button",{name:"YouTube Short / Reel"})).toHaveAttribute("aria-pressed","true");
  expect(screen.getByRole("radio",{name:/^Vertical/})).toBeChecked();
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  expect(screen.getByLabelText("Video effects")).toHaveValue("subtle");
  expect(screen.getByRole("switch",{name:/^Subtitles/})).not.toBeChecked();
  // Switching subtitles on uses the preset's caption style.
  fireEvent.click(screen.getByRole("switch",{name:/^Subtitles/}));
  expect(screen.getByLabelText("Caption style")).toHaveValue("highlight");
  fireEvent.click(screen.getByRole("radio",{name:/10\s*sec/}));
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Ocean waves"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(1));
  const body=JSON.parse(request.mock.calls[0][1]!.body as string);
  expect(body).toMatchObject({format:"vertical",duration:10,effects_mode:"subtle",subtitles_enabled:true,subtitle_style:"highlight"});
});

test("a calm preset turns effects and captions off, picking the nearest allowed length",()=>{
  render(<NewVideoForm options={{...options,duration_presets:[10,15]}} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("button",{name:"Calm documentary"}));
  expect(screen.getByRole("radio",{name:/^Landscape/})).toBeChecked();
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  expect(screen.getByLabelText("Video effects")).toHaveValue("off");
  expect(screen.getByRole("switch",{name:/^Subtitles/})).not.toBeChecked();
});

test("advanced settings start folded and open by themselves for a setup problem",()=>{
  const {container,unmount}=render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  const advanced=container.querySelector("details.advanced-settings") as HTMLDetailsElement;
  expect(advanced.open).toBe(false);
  expect(advanced).toContainElement(screen.getByLabelText("Video resolution"));
  expect(advanced).toContainElement(screen.getByLabelText("Frame rate"));
  expect(advanced).toContainElement(screen.getByLabelText("Stock video search"));
  expect(advanced).toContainElement(screen.getByLabelText("Unmatched scene visuals"));
  unmount();
  const second=render(<NewVideoForm options={{...options,defaults:{...options.defaults,stock_search_mode:"intelligent"},stock_search:{available:false}} as StudioOptions} status={[]} onCreated={vi.fn()}/>);
  expect((second.container.querySelector("details.advanced-settings") as HTMLDetailsElement).open).toBe(true);
});

const draft={title:"Salt",scenes:[{narration:"Rivers carry salt.",visual_keyword:"river"},{narration:"The sun leaves it.",visual_keyword:"sun sea"}]};

test("review script first drafts, lets the creator edit, and submits the edited script instead of the topic",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async(path:string)=>path==="/scripts/draft"?draft as never:base as never);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Why the sea is salty"}});
  fireEvent.click(screen.getByRole("button",{name:"Review script first"}));
  await screen.findByRole("region",{name:"Review your script"});
  expect(JSON.parse(request.mock.calls[0][1]!.body as string)).toEqual({topic:"Why the sea is salty",duration:15,language:"bn"});
  expect(screen.getByText("Set by your script.")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Scene 1 narration"),{target:{value:"  Rivers carry tiny bits of salt.  "}});
  fireEvent.change(screen.getByLabelText("Scene 2 visual keyword"),{target:{value:"sunlit ocean"}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(2));
  expect(request.mock.calls[1][0]).toBe("/jobs");
  const body=JSON.parse(request.mock.calls[1][1]!.body as string);
  expect(body.topic).toBeUndefined();
  expect(body.script).toEqual({title:"Salt",scenes:[{narration:"Rivers carry tiny bits of salt.",visual_keyword:"river"},{narration:"The sun leaves it.",visual_keyword:"sunlit ocean"}]});
});

test("an empty reviewed scene blocks creation, and removing a scene or editing the topic updates the draft",async()=>{
  const request=vi.spyOn(client,"api").mockResolvedValue(draft as never);
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Salt"}});
  fireEvent.click(screen.getByRole("button",{name:"Review script first"}));
  await screen.findByRole("region",{name:"Review your script"});
  fireEvent.change(screen.getByLabelText("Scene 2 visual keyword"),{target:{value:" "}});
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(await screen.findByText("Give scene 2 a visual keyword.")).toBeInTheDocument();
  expect(request.mock.calls.filter(([path])=>path==="/jobs")).toHaveLength(0);
  fireEvent.click(screen.getByRole("button",{name:"Remove scene 2"}));
  expect(screen.queryByLabelText("Scene 2 narration")).not.toBeInTheDocument();
  expect(screen.queryByRole("button",{name:"Remove scene 1"})).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Salt in rivers"}});
  expect(screen.queryByRole("region",{name:"Review your script"})).not.toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Review script first"})).toBeInTheDocument();
});

test("a drafting failure is shown and the topic flow still works",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async(path:string)=>{
    if(path==="/scripts/draft") throw new Error("Script drafting needs DEEPSEEK_API_KEY. Write your own script instead.");
    return base as never;
  });
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Salt"}});
  fireEvent.click(screen.getByRole("button",{name:"Review script first"}));
  expect(await screen.findByText(/needs DEEPSEEK_API_KEY/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  await waitFor(()=>expect(request).toHaveBeenCalledTimes(2));
  expect(JSON.parse(request.mock.calls[1][1]!.body as string).topic).toBe("Salt");
});

// --- Credits and licence names (add-timeline-manifest 4.4) ---

const finished:Job={...base,status:"succeeded",output_file:"video.mp4",steps:{script:"done",broll:"done",voiceover:"done",subtitles:"done",render:"done"}};

test("copy credits copies the credits text and confirms",async()=>{
  const fetchMock=vi.spyOn(globalThis,"fetch").mockResolvedValue(new Response("Media credits\n",{status:200,headers:{"Content-Type":"text/plain; charset=utf-8"}}));
  const writeText=vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator,"clipboard",{value:{writeText},configurable:true});
  render(<JobView job={finished} sources={[]} onAction={vi.fn()}/>);
  fireEvent.click(await screen.findByRole("button",{name:/Copy credits/}));
  await waitFor(()=>expect(writeText).toHaveBeenCalledWith("Media credits\n"));
  expect(await screen.findByRole("button",{name:/Copied/})).toBeInTheDocument();
  expect(fetchMock.mock.calls[0][0]).toBe(`/api/jobs/${finished.id}/credits`);
});

test("copy credits is hidden when the job has no credits",async()=>{
  const fetchMock=vi.spyOn(globalThis,"fetch").mockResolvedValue(new Response(JSON.stringify({detail:"Credits not available"}),{status:404}));
  render(<JobView job={finished} sources={[]} onAction={vi.fn()}/>);
  await waitFor(()=>expect(fetchMock).toHaveBeenCalled());
  expect(screen.queryByRole("button",{name:/Copy credits/})).not.toBeInTheDocument();
});

test("sources table names the licence and flags unknown local licences",()=>{
  vi.spyOn(globalThis,"fetch").mockResolvedValue(new Response("",{status:404}));
  render(<JobView job={base} sources={[
    {scene_index:1,provider:"pexels",video_id:"1",page_url:"",author:"A",keyword:"sea",license_url:"https://www.pexels.com/license/",license_name:"Pexels License"},
    {scene_index:2,provider:"local",video_id:"x.mp4",page_url:"",author:"",keyword:"city",license_id:"unknown",license_name:"Unknown licence",attribution:"check"},
  ]} onAction={vi.fn()}/>);
  expect(screen.getByRole("link",{name:"Licence: Pexels License"})).toHaveAttribute("href","https://www.pexels.com/license/");
  expect(screen.getByText("Licence unknown — check before publishing")).toBeInTheDocument();
});

// --- Generate Video usability (improve-generate-video-usability) ---

test("the form is split into three named steps with a progress group",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.getByRole("region",{name:"Idea"})).toBeInTheDocument();
  expect(screen.getByRole("region",{name:"Look and sound"})).toBeInTheDocument();
  expect(screen.getByRole("region",{name:"Extras"})).toBeInTheDocument();
  const progress=screen.getByRole("group",{name:"Form progress"});
  expect(within(progress).getByText("Idea")).toBeInTheDocument();
  expect(within(progress).getByText("Look and sound")).toBeInTheDocument();
  expect(within(progress).getByText("Extras")).toBeInTheDocument();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

test("the summary recaps the choices and each part jumps to its control",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  const summary=screen.getByRole("list",{name:"Your choices"});
  expect(within(summary).getByRole("button",{name:"Change duration: 15 seconds"})).toHaveTextContent("15 s");
  expect(within(summary).getByRole("button",{name:"Change canvas: 16:9"})).toHaveTextContent("16:9");
  expect(within(summary).getByRole("button",{name:"Change language: Bangla"})).toHaveTextContent("Bangla");
  expect(within(summary).getByRole("button",{name:"Change voice: Nabanita"})).toHaveTextContent("Voice: Nabanita");
  expect(within(summary).getByRole("button",{name:"Change music: Random"})).toHaveTextContent("Music: Random");
  expect(within(summary).getByRole("button",{name:"Change subtitles: off"})).toHaveTextContent("Subtitles off");

  fireEvent.click(within(summary).getByRole("button",{name:"Change language: Bangla"}));
  expect(document.activeElement).toBe(screen.getByLabelText("Video language"));
  fireEvent.click(within(summary).getByRole("button",{name:"Change voice: Nabanita"}));
  expect(document.activeElement).toBe(screen.getByLabelText("Narration voice"));

  fireEvent.click(screen.getByRole("radio",{name:/20\s*sec/}));
  fireEvent.change(screen.getByLabelText(/Background music/),{target:{value:"none"}});
  fireEvent.click(screen.getByRole("switch",{name:/^Subtitles/}));
  expect(within(summary).getByRole("button",{name:"Change duration: 20 seconds"})).toBeInTheDocument();
  expect(within(summary).getByRole("button",{name:"Change music: None"})).toBeInTheDocument();
  expect(within(summary).getByRole("button",{name:"Change subtitles: on"})).toBeInTheDocument();
});

test("subtitle details stay hidden until subtitles are on, and Advanced summarizes changes",()=>{
  const {container}=render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.queryByLabelText("Caption style")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("switch",{name:/^Subtitles/}));
  expect(screen.getByLabelText("Caption style")).toBeInTheDocument();

  const summary=container.querySelector("details.advanced-settings > summary") as HTMLElement;
  expect(summary.textContent).toBe("Advanced settings");
  fireEvent.change(screen.getByLabelText("Video resolution"),{target:{value:"720p"}});
  expect(summary).toHaveTextContent("HD · 720p");
  fireEvent.change(screen.getByLabelText("Frame rate"),{target:{value:"25"}});
  expect(summary).toHaveTextContent("25 fps");
});

test("submitting an empty idea shows the topic error and moves focus there",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("button",{name:"Create video"}));
  expect(screen.getByText("Tell us what your video is about.")).toBeInTheDocument();
  expect(document.activeElement).toBe(screen.getByLabelText(/What's your video about/));
});

test("an unconfigured provider is a disabled reason, and the list disappears when configured",()=>{
  const unconfigured:StudioOptions={...options,defaults:{...options.defaults,tts_provider:"elevenlabs"},tts_providers:options.tts_providers!.map(item=>({...item,configured:item.id!=="elevenlabs"}))};
  const {rerender}=render(<NewVideoForm options={unconfigured} status={[]} onCreated={vi.fn()}/>);
  const reason=screen.getByRole("status");
  expect(reason).toHaveTextContent("Create is waiting on:");
  expect(reason).toHaveTextContent("Configure the selected voice provider in Setup.");
  expect(within(reason).getByRole("link",{name:"Configure the selected voice provider in Setup."})).toHaveAttribute("href","/setup");
  expect(screen.getByRole("button",{name:"Create video"})).toBeDisabled();

  rerender(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Create video"})).toBeEnabled();
});

const splitResult={title:"My title",scenes:[{narration:"First line.",visual_keyword:"sea"},{narration:"Second line.",visual_keyword:"boat"}],fallback:false,hints:[]};
const clipRecord:UploadRecord={id:"c".repeat(32),kind:"clip",filename:"product.mp4",size_bytes:3,duration:2,width:1280,height:720,has_audio:true,created_at:"2026-12-05T10:00:00Z",used_by_job:null};

test("an in-progress upload is a disabled reason, with Create disabled",async()=>{
  vi.spyOn(client,"api").mockImplementation(async(path:string)=>path==="/scripts/split"?splitResult as never:base as never);
  let finish!:(record:UploadRecord)=>void;
  vi.spyOn(client,"uploadFile").mockImplementation(()=>new Promise<UploadRecord>(resolve=>{finish=resolve;}));
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Write your own script/}));
  fireEvent.change(screen.getByLabelText("Your script"),{target:{value:"First line. Second line."}});
  fireEvent.click(screen.getByRole("button",{name:"Split into scenes"}));
  await screen.findByLabelText("Scene 1 visual keyword");
  fireEvent.change(screen.getByLabelText("Add your clip for scene 1"),{target:{files:[new File([new Uint8Array([1])],"product.mp4")]}});
  expect(await screen.findByText(/Uploading clip for scene 1/)).toBeInTheDocument();
  expect(screen.getByText("Wait for your uploads to finish.")).toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Create video"})).toBeDisabled();
  await act(async()=>{finish(clipRecord);});
});

test("a stored draft restores the topic and chosen options",async()=>{
  writeDraft({version:DRAFT_VERSION,topic:"Draft topic",language:"en",provider:"edge",chooseProvider:false,voiceoverEnabled:true,stockSearchMode:"standard",visualGenerationMode:"off",duration:20,format:"vertical",resolution:"720p",effectsMode:"off",frameRate:25,frameFit:"crop",voice:"en-US-AriaNeural",bgm:"none",subtitlesEnabled:true,subtitleStyle:"outline",subtitlePosition:"bottom",subtitleSize:"medium",subtitleColor:"white",subtitleHighlightColor:"yellow",subtitleWords:3,burnSubtitles:false,presetId:null});
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  await waitFor(()=>expect(screen.getByLabelText(/What's your video about/)).toHaveValue("Draft topic"));
  expect(screen.getByLabelText("Video language")).toHaveValue("en");
  expect(screen.getByRole("radio",{name:/20\s*sec/})).toBeChecked();
  expect(screen.getByRole("radio",{name:/^Vertical/})).toBeChecked();
  expect(screen.getByLabelText("Video effects")).toHaveValue("off");
  expect(screen.getByLabelText(/Background music/)).toHaveValue("none");
  expect(screen.getByRole("switch",{name:/^Subtitles/})).toBeChecked();
  expect(screen.getByLabelText("Video resolution")).toHaveValue("720p");
  expect(screen.getByLabelText("Frame rate")).toHaveValue("25");
  expect(screen.getByLabelText("Footage fit")).toHaveValue("crop");
});

test("a stale stored draft falls back to values the studio still offers",async()=>{
  writeDraft({version:DRAFT_VERSION,topic:"Old idea",language:"bn",provider:"edge",chooseProvider:false,voiceoverEnabled:true,stockSearchMode:"standard",visualGenerationMode:"off",duration:45,format:"vertical",resolution:"720p",effectsMode:"off",frameRate:25,frameFit:"crop",voice:"removed-voice",bgm:"deleted-track.mp3",subtitlesEnabled:false,subtitleStyle:"outline",subtitlePosition:"bottom",subtitleSize:"medium",subtitleColor:"white",subtitleHighlightColor:"yellow",subtitleWords:3,burnSubtitles:false,presetId:"no-such-preset"});
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  await waitFor(()=>expect(screen.getByLabelText(/What's your video about/)).toHaveValue("Old idea"));
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  expect(screen.getByLabelText(/Background music/)).toHaveValue("random");
  expect(screen.getByLabelText("Narration voice")).toHaveValue("bn-BD-NabanitaNeural");
  expect(screen.getByRole("radio",{name:/^Vertical/})).toBeChecked();
});

test("Edit & Regenerate resets to the saved inputs and keeps the new-video draft",()=>{
  writeDraft({version:DRAFT_VERSION,topic:"Unsent new idea",language:"bn",provider:"edge",chooseProvider:false,voiceoverEnabled:true,stockSearchMode:"standard",visualGenerationMode:"off",duration:15,format:"landscape",resolution:"1080p",effectsMode:"subtle",frameRate:30,frameFit:"auto",voice:"bn-BD-NabanitaNeural",bgm:"random",subtitlesEnabled:false,subtitleStyle:"outline",subtitlePosition:"bottom",subtitleSize:"medium",subtitleColor:"white",subtitleHighlightColor:"yellow",subtitleWords:3,burnSubtitles:false,presetId:null});
  const initialJob={source_job_id:base.id,topic:"Saved topic",options:{duration:10,format:"vertical" as const,language:"bn" as const,bgm:"none"},script:null,script_mode:"none" as const,custom_media:{voice_recording:false,scene_clips:[],scene_clip_count:0}};
  render(<NewVideoForm options={options} status={[]} initialJob={initialJob} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Edited topic"}});
  fireEvent.click(screen.getByRole("radio",{name:/20\s*sec/}));
  fireEvent.click(screen.getByRole("button",{name:"Reset to saved inputs"}));
  expect(screen.getByLabelText(/What's your video about/)).toHaveValue("Saved topic");
  expect(screen.getByRole("radio",{name:/10\s*sec/})).toBeChecked();
  expect(localStorage.getItem(DRAFT_STORAGE_KEY)).toContain("Unsent new idea");
});

test("Start over clears the fields and the stored draft",()=>{
  render(<NewVideoForm options={options} status={[]} onCreated={vi.fn()}/>);
  fireEvent.change(screen.getByLabelText(/What's your video about/),{target:{value:"Temporary idea"}});
  fireEvent.click(screen.getByRole("radio",{name:/20\s*sec/}));
  fireEvent.click(screen.getByRole("switch",{name:/^Subtitles/}));
  expect(localStorage.getItem(DRAFT_STORAGE_KEY)).toContain("Temporary idea");

  fireEvent.click(screen.getByRole("button",{name:"Start over"}));
  expect(screen.getByLabelText(/What's your video about/)).toHaveValue("");
  expect(screen.getByRole("radio",{name:/15\s*sec/})).toBeChecked();
  expect(screen.getByRole("switch",{name:/^Subtitles/})).not.toBeChecked();
  expect(localStorage.getItem(DRAFT_STORAGE_KEY)).toBeNull();
});
