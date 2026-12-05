import {afterEach,expect,test,vi} from "vitest";
import {api,ApiUnreachable,FieldErrors,ActionError,activeRefresh,uploadFile,deleteUpload} from "@/lib/api";
import type {Job,UploadRecord} from "@/lib/types";
afterEach(()=>vi.unstubAllGlobals());
test("typed successful API requests use the same origin proxy",async()=>{
  const fetcher=vi.fn().mockResolvedValue(new Response(JSON.stringify({status:"ok"}),{status:200}));
  vi.stubGlobal("fetch",fetcher);
  expect(await api("/health")).toEqual({status:"ok"});
  expect(fetcher.mock.calls[0][0]).toBe("/api/health");
});
test("network and proxy failures become useful connection errors",async()=>{
  vi.stubGlobal("fetch",vi.fn().mockRejectedValue(new TypeError("network")));
  await expect(api("/jobs")).rejects.toBeInstanceOf(ApiUnreachable);
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response("",{status:502})));
  await expect(api("/jobs")).rejects.toBeInstanceOf(ApiUnreachable);
});
test("unsafe requests send the CSRF cookie and protected 401s notify the shell",async()=>{
  document.cookie="vm_csrf=csrf-token; path=/";
  const fetcher=vi.fn().mockResolvedValue(new Response(JSON.stringify({id:"job"}),{status:200}));
  vi.stubGlobal("fetch",fetcher);
  await api("/jobs",{method:"POST",body:"{}"});
  expect(new Headers(fetcher.mock.calls[0][1].headers).get("X-CSRF-Token")).toBe("csrf-token");

  const unauthorized=vi.fn();
  window.addEventListener("auth:unauthorized",unauthorized);
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response(JSON.stringify({detail:"Authentication required"}),{status:401})));
  await expect(api("/jobs")).rejects.toEqual(new ActionError("Authentication required",401));
  expect(unauthorized).toHaveBeenCalledOnce();
  window.removeEventListener("auth:unauthorized",unauthorized);
  document.cookie="vm_csrf=; Max-Age=0; path=/";
});
test("validation fields and action reasons are preserved",async()=>{
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response(JSON.stringify({detail:[{loc:["body","bgm"],msg:"Unknown music"}]}),{status:422})));
  try{await api("/jobs");}catch(error){expect(error).toBeInstanceOf(FieldErrors);expect((error as FieldErrors).fields.bgm).toBe("Unknown music");}
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response(JSON.stringify({detail:"Cannot resume a running job"}),{status:409})));
  await expect(api("/jobs/id/resume")).rejects.toEqual(new ActionError("Cannot resume a running job",409));
});
test("polling stops at terminal states",()=>{
  expect(activeRefresh({status:"running"} as Job)).toBe(2000);
  expect(activeRefresh([{status:"queued"} as Job])).toBe(2000);
  expect(activeRefresh({status:"succeeded"} as Job)).toBe(0);
  expect(activeRefresh()).toBe(2000);
});


function fakeXhr(){
  return {
    method:"",url:"",headers:{} as Record<string,string>,body:null as unknown,status:0,responseText:"",
    upload:{onprogress:null as ((event:ProgressEvent)=>void)|null},
    onload:null as (()=>void)|null,onerror:null as (()=>void)|null,onabort:null as (()=>void)|null,
    open(method:string,url:string){this.method=method;this.url=url;},
    setRequestHeader(name:string,value:string){this.headers[name]=value;},
    send(body:unknown){this.body=body;},
  };
}
const uploadRecord:UploadRecord={id:"a".repeat(32),kind:"clip",filename:"clip.mp4",size_bytes:3,duration:1,width:1280,height:720,has_audio:true,created_at:"2026-12-05T10:00:00Z",used_by_job:null};

test("uploadFile streams raws bytes with progress and the CSRF header",async()=>{
  document.cookie="vm_csrf=upload-token; path=/";
  const request=fakeXhr();
  vi.stubGlobal("XMLHttpRequest",vi.fn(function(){return request;}));
  const file=new File([new Uint8Array([1,2,3])],"my clip.mp4",{type:"video/mp4"});
  const progress:number[]=[];
  const pending=uploadFile("clip",file,value=>progress.push(value));
  expect(request.method).toBe("POST");
  expect(request.url).toBe(`/api/uploads?kind=clip&filename=${encodeURIComponent("my clip.mp4")}`);
  expect(request.headers["X-CSRF-Token"]).toBe("upload-token");
  expect(request.body).toBe(file);
  request.upload.onprogress?.({lengthComputable:true,loaded:25,total:100} as ProgressEvent);
  request.status=201;request.responseText=JSON.stringify(uploadRecord);request.onload?.();
  await expect(pending).resolves.toEqual(uploadRecord);
  expect(progress).toEqual([25]);
  document.cookie="vm_csrf=; Max-Age=0; path=/";
});

test("uploadFile maps 413 to an action error",async()=>{
  const request=fakeXhr();
  vi.stubGlobal("XMLHttpRequest",vi.fn(function(){return request;}));
  const pending=uploadFile("voice",new File([new Uint8Array([1])],"voice.mp3"));
  request.status=413;request.responseText=JSON.stringify({detail:"Choose a file smaller than 100 MB"});request.onload?.();
  await expect(pending).rejects.toEqual(new ActionError("Choose a file smaller than 100 MB",413));
});

test("uploadFile maps 422 details to field errors",async()=>{
  const request=fakeXhr();
  vi.stubGlobal("XMLHttpRequest",vi.fn(function(){return request;}));
  const pending=uploadFile("clip",new File([new Uint8Array([1])],"clip.mp4"));
  request.status=422;request.responseText=JSON.stringify({detail:[{loc:["body","file"],msg:"This clip has no video picture"}]});request.onload?.();
  try{await pending;}catch(error){expect(error).toBeInstanceOf(FieldErrors);expect((error as FieldErrors).fields.file).toBe("This clip has no video picture");}
});

test("deleteUpload calls the proxy with DELETE and CSRF",async()=>{
  document.cookie="vm_csrf=delete-token; path=/";
  const fetcher=vi.fn().mockResolvedValue(new Response(null,{status:204}));
  vi.stubGlobal("fetch",fetcher);
  await deleteUpload("abc123");
  expect(fetcher.mock.calls[0][0]).toBe("/api/uploads/abc123");
  expect(fetcher.mock.calls[0][1].method).toBe("DELETE");
  expect(new Headers(fetcher.mock.calls[0][1].headers).get("X-CSRF-Token")).toBe("delete-token");
  document.cookie="vm_csrf=; Max-Age=0; path=/";
});

