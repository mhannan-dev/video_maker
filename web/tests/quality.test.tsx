import {render,screen} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {JobView} from "@/components/studio";
import type {Job} from "@/lib/types";

const job:Job={id:"20261204-101010_fill",topic:"Fill",title:null,options:{duration:15,format:"vertical",voice:"aria",language:"English",bgm:"none"},status:"running",steps:{script:"done",broll:"done",voiceover:"running",subtitles:"pending",render:"pending"},attempts:[],error:null,failed_step:null,output_file:null,created_at:"2026-12-04T10:00:00Z",updated_at:"2026-12-04T10:00:00Z",source:"ui",resumable:true,queue_position:null,log:[]};
afterEach(()=>vi.restoreAllMocks());

test("sources table credits a fill clip with its own links",()=>{
  render(<JobView job={job} sources={[{
    scene_index:1,provider:"pexels",video_id:"1",page_url:"https://www.pexels.com/video/1/",author:"Main",keyword:"ocean",
    fill:{provider:"pixabay",video_id:"9",page_url:"https://pixabay.com/videos/9/",author:"Fill author",keyword:"ocean",license_url:"https://pixabay.com/service/license-summary/"},
  }]} onAction={vi.fn()}/>);
  expect(screen.getByText("Fill clip · pixabay")).toBeInTheDocument();
  expect(screen.getByRole("link",{name:"View fill clip ↗"})).toHaveAttribute("href","https://pixabay.com/videos/9/");
  expect(screen.getByRole("link",{name:"Fill clip licence"})).toHaveAttribute("href","https://pixabay.com/service/license-summary/");
});

const done:Job={...job,status:"succeeded",output_file:"x.mp4",steps:{script:"done",broll:"done",voiceover:"done",subtitles:"skipped",render:"done"}};

test("quality panel lists warnings with times and scenes",()=>{
  render(<JobView job={done} sources={[]} onAction={vi.fn()} qa={{version:1,status:"warnings",created_at:"2026-12-04T10:00:00Z",checks:[
    {id:"duration",ok:true,message:"Length matches."},
    {id:"black_frames",ok:false,message:"Black picture from 1:12.0 to 1:13.2.",details:{start:72,end:73.2}},
    {id:"held_scene",ok:false,message:"Scene 4 footage was too short.",details:{scene:4,value:1.5}},
  ]}}/>);
  expect(screen.getByRole("heading",{name:"Quality checks"})).toBeInTheDocument();
  expect(screen.getByText("2 warnings")).toBeInTheDocument();
  expect(screen.getByText("Black picture")).toBeInTheDocument();
  expect(screen.getByText(/1:12–1:13/)).toBeInTheDocument();
  expect(screen.getByText("· Scene 4")).toBeInTheDocument();
  expect(screen.queryByText("Length matches.")).not.toBeInTheDocument();
  expect(screen.getByRole("link",{name:/Download MP4/})).toBeInTheDocument();
});

test("quality panel passed, unavailable, missing and hidden states",()=>{
  const {rerender}=render(<JobView job={done} sources={[]} onAction={vi.fn()} qa={{version:1,status:"passed",created_at:"x",checks:[{id:"duration",ok:true,message:"ok"}]}}/>);
  expect(screen.getByText(/All checks passed/)).toBeInTheDocument();
  rerender(<JobView job={done} sources={[]} onAction={vi.fn()} qa={{version:1,status:"unavailable",created_at:"x",checks:[],reason:"Quality analysis failed"}}/>);
  expect(screen.getByText(/Quality checks were unavailable/)).toBeInTheDocument();
  rerender(<JobView job={done} sources={[]} onAction={vi.fn()} qa={null}/>);
  expect(screen.getByText(/No quality report exists for this video/)).toBeInTheDocument();
  rerender(<JobView job={done} sources={[]} onAction={vi.fn()}/>);
  expect(screen.queryByRole("heading",{name:"Quality checks"})).not.toBeInTheDocument();
  rerender(<JobView job={job} sources={[]} onAction={vi.fn()} qa={null}/>);
  expect(screen.queryByRole("heading",{name:"Quality checks"})).not.toBeInTheDocument();
});

test("qaReport returns null on 404 and the report otherwise",async()=>{
  const {qaReport}=await import("@/lib/api");
  vi.spyOn(globalThis,"fetch").mockResolvedValueOnce(new Response(JSON.stringify({detail:"Quality report not available"}),{status:404}))
    .mockResolvedValueOnce(new Response(JSON.stringify({version:1,status:"passed",created_at:"x",checks:[]}),{status:200}));
  expect(await qaReport("/jobs/a/qa")).toBeNull();
  expect((await qaReport("/jobs/a/qa"))?.status).toBe("passed");
});
