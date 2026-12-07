import {fireEvent,render,screen,waitFor,within} from "@testing-library/react";
import {beforeEach,expect,test,vi} from "vitest";
import type {ProductionProject,YouTubeConnection,YouTubeStats,YouTubeVideosResult} from "@/lib/types";
import * as client from "@/lib/api";
import {Dashboard,ProjectCard} from "@/components/youtube-dashboard";
import {JsonImporterModal} from "@/components/json-importer-modal";
import {UploadForm} from "@/components/youtube-upload-form";

const swr=vi.hoisted(()=>({values:new Map<string,unknown>(),mutate:vi.fn(async()=>undefined)}));
vi.mock("swr",()=>({default:(key:string|null)=>key?swr.values.get(key)||{}:{}}));

const project:ProductionProject={id:"project-1",sheet:{
  title_options:["Supply chains explained","How goods reach you"],hook:"How does a product cross the world?",
  script_outline:["Ports move containers","Warehouses sort deliveries"],
  visual_editing_notes:["Show a cargo ship","Cut to a distribution center"],
  thumbnail_idea:"A ship beside a truck",description:"A logistics explainer",hashtags:["trade","logistics"],cta:"Subscribe for more",
},selected_title:"Supply chains explained",checked_items:[],created_at:"2026-06-01T00:00:00Z",updated_at:"2026-06-01T00:00:00Z"};
const stats:YouTubeStats={start_date:"2026-05-05",end_date:"2026-06-01",views:1200,estimatedMinutesWatched:540,watchTimeHours:9,subscribersGained:18,subscribersLost:4,subscriberChange:14};
const connection:YouTubeConnection={connected:true,channel_id:"channel-1",channel_title:"Creator channel",connected_at:"2026-06-01T00:00:00Z"};
const videos:YouTubeVideosResult={videos:[{id:"vid-1",title:"A recent video",thumbnail:null,published_at:"2026-05-30T00:00:00Z",url:"https://www.youtube.com/watch?v=vid-1",view_count:91}]};

beforeEach(()=>{vi.restoreAllMocks();swr.values.clear();swr.mutate.mockClear();});

test("dashboard renders channel metrics, recent videos and project data without showing credentials",()=>{
  swr.values.set("/youtube/connection",{data:connection});
  swr.values.set("/youtube/stats",{data:stats});
  swr.values.set("/youtube/videos/recent",{data:videos});
  swr.values.set("/projects",{data:{projects:[project]}});
  render(<Dashboard/>);
  expect(screen.getByText("Connected · Creator channel")).toBeInTheDocument();
  expect(screen.getByText("1,200")).toBeInTheDocument();
  expect(screen.getByText("9 hrs")).toBeInTheDocument();
  expect(screen.getByText("+14")).toBeInTheDocument();
  expect(screen.getByText("A recent video")).toBeInTheDocument();
  expect(screen.getByRole("heading",{name:"Supply chains explained"})).toBeInTheDocument();
  expect(screen.queryByText(/refresh_token|client_secret|access_token/i)).not.toBeInTheDocument();
});

test("dashboard invites an unconnected creator to connect a channel",()=>{
  swr.values.set("/youtube/connection",{data:{connected:false}});
  swr.values.set("/projects",{data:{projects:[]}});
  const start=vi.spyOn(client,"beginYouTubeConnection").mockImplementation(()=>undefined);
  render(<Dashboard/>);
  fireEvent.click(screen.getByRole("button",{name:/Connect YouTube channel/}));
  expect(start).toHaveBeenCalledOnce();
  expect(screen.getByText("Connect your channel to upload")).toBeInTheDocument();
});

test("JSON importer validates syntax and saves a production sheet",async()=>{
  const saved=vi.spyOn(client,"createProductionProject").mockResolvedValue(project);
  const created=vi.fn();
  render(<JsonImporterModal onClose={vi.fn()} onCreated={created}/>);
  const input=screen.getByLabelText("Production sheet JSON");
  fireEvent.change(input,{target:{value:"{"}});
  fireEvent.click(screen.getByRole("button",{name:"Import production sheet"}));
  expect(await screen.findByText("Paste valid JSON before importing.")).toBeInTheDocument();
  fireEvent.change(input,{target:{value:JSON.stringify(project.sheet)}});
  fireEvent.click(screen.getByRole("button",{name:"Import production sheet"}));
  await waitFor(()=>expect(saved).toHaveBeenCalledWith(project.sheet));
  expect(created).toHaveBeenCalledWith(project);
});

test("project checklist and title selection save through the API",async()=>{
  const updated=vi.spyOn(client,"updateProductionProject").mockImplementation(async(_id,patch)=>({...project,...patch}));
  const onUpdate=vi.fn();
  render(<ProjectCard project={project} onUpdate={onUpdate}/>);
  fireEvent.change(screen.getByRole("combobox",{name:"Project title"}),{target:{value:"How goods reach you"}});
  await waitFor(()=>expect(updated).toHaveBeenCalledWith("project-1",{selected_title:"How goods reach you"}));
  fireEvent.click(screen.getByRole("checkbox",{name:"Show a cargo ship"}));
  await waitFor(()=>expect(updated).toHaveBeenCalledWith("project-1",{checked_items:[0]}));
  expect(onUpdate).toHaveBeenCalled();
});

test("upload form defaults to private and sends selected privacy and metadata",async()=>{
  const upload=vi.spyOn(client,"uploadYouTubeVideo").mockResolvedValue({id:"video-1",url:"https://www.youtube.com/watch?v=video-1",privacy_status:"private",upload_status:"uploaded"});
  render(<UploadForm connected/>);
  expect(screen.getByLabelText("Privacy status")).toHaveValue("private");
  fireEvent.change(screen.getByLabelText("Title"),{target:{value:"Private preview"}});
  fireEvent.change(screen.getByLabelText(/Tags/),{target:{value:"trade, logistics"}});
  const file=new File(["video"],"render.mp4",{type:"video/mp4"});
  fireEvent.change(screen.getByLabelText("Rendered video"),{target:{files:[file]}});
  fireEvent.click(screen.getByRole("button",{name:"Upload video"}));
  await waitFor(()=>expect(upload).toHaveBeenCalled());
  expect(upload.mock.calls[0][1]).toEqual({title:"Private preview",description:"",tags:["trade","logistics"],privacy_status:"private"});
  expect(await screen.findByRole("link",{name:"Review in YouTube Studio"})).toHaveAttribute("href","https://www.youtube.com/watch?v=video-1");
});

test("creator can explicitly choose public visibility",async()=>{
  const upload=vi.spyOn(client,"uploadYouTubeVideo").mockResolvedValue({id:"video-2",url:"https://www.youtube.com/watch?v=video-2",privacy_status:"public",upload_status:"uploaded"});
  render(<UploadForm connected/>);
  fireEvent.change(screen.getByLabelText("Privacy status"),{target:{value:"public"}});
  fireEvent.change(screen.getByLabelText("Title"),{target:{value:"Public release"}});
  fireEvent.change(screen.getByLabelText("Rendered video"),{target:{files:[new File(["video"],"release.mp4",{type:"video/mp4"})]}});
  fireEvent.click(screen.getByRole("button",{name:"Upload video"}));
  await waitFor(()=>expect(upload).toHaveBeenCalled());
  expect(upload.mock.calls[0][1].privacy_status).toBe("public");
});

test("project card shows the publishing plan and the voiceover script",()=>{
  const reel:ProductionProject={...project,sheet:{...project.sheet,publish_title:"How a product crosses the world",platforms:["facebook","instagram"],video_type:"reel",voiceover_provider:"elevenlabs",voiceover_script:"Every product you own\ncrossed an ocean.",meta_tags:["supply chain","logistics"]}};
  render(<ProjectCard project={reel} onUpdate={vi.fn()}/>);
  const publishing=within(screen.getByRole("region",{name:"Publishing"}));
  expect(publishing.getByText("How a product crosses the world")).toBeInTheDocument();
  expect(publishing.getByText("Facebook · Instagram")).toBeInTheDocument();
  expect(publishing.getByText("Reel · Vertical 9:16")).toBeInTheDocument();
  expect(publishing.getByText(/ElevenLabs/)).toBeInTheDocument();
  expect(publishing.getByText("supply chain, logistics")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Open script"}));
  const teleprompter=within(screen.getByRole("region",{name:"Teleprompter script"}));
  expect(teleprompter.getByText("Voiceover script")).toBeInTheDocument();
  expect(teleprompter.getByText(/Every product you own/)).toBeInTheDocument();
});

test("an older project without publishing fields shows the defaults",()=>{
  render(<ProjectCard project={project} onUpdate={vi.fn()}/>);
  const publishing=within(screen.getByRole("region",{name:"Publishing"}));
  expect(publishing.getByText("Supply chains explained")).toBeInTheDocument();
  expect(publishing.getByText("YouTube")).toBeInTheDocument();
  expect(publishing.getByText("Short · Vertical 9:16")).toBeInTheDocument();
  expect(publishing.getByText("Not chosen")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Open script"}));
  expect(screen.queryByText("Voiceover script")).not.toBeInTheDocument();
});
