import {afterEach,expect,test,vi} from "vitest";
import {api,ApiUnreachable,FieldErrors,ActionError,activeRefresh} from "@/lib/api";
import type {Job} from "@/lib/types";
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
