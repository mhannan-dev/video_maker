import {afterEach,expect,test,vi} from "vitest";
import {AssistantError,streamAssistant} from "@/lib/api";
const body={messages:[{role:"user" as const,content:"Hello"}],language:"bn" as const,context:{page:"/generate/video",topic:null,duration:15,format:"vertical"}};
afterEach(()=>vi.unstubAllGlobals());

test("decodes split UTF-8 SSE chunks, sends CSRF and abort signal",async()=>{
  document.cookie="vm_csrf=test-csrf";const bytes=new TextEncoder().encode('event: delta\ndata: {"text":"বাংলা"}\n\nevent: done\ndata: {}\n\n');
  const response=new Response(new ReadableStream({start(controller){for(let i=0;i<bytes.length;i+=3)controller.enqueue(bytes.slice(i,i+3));controller.close();}}));
  const fetch=vi.fn().mockResolvedValue(response);vi.stubGlobal("fetch",fetch);const delta=vi.fn(),abort=new AbortController();
  await streamAssistant(body,abort.signal,delta);
  expect(delta).toHaveBeenCalledWith("বাংলা");expect(fetch.mock.calls[0][0]).toBe("/api/assistant/chat");
  expect(fetch.mock.calls[0][1].headers.get("X-CSRF-Token")).toBe("test-csrf");expect(fetch.mock.calls[0][1].signal).toBe(abort.signal);
});
test.each([401,403,429,502,503])("preserves assistant HTTP status %s with safe messages",async(status)=>{
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response('PRIVATE upstream text',{status,headers:{"Retry-After":"42"}})));
  try{await streamAssistant(body,new AbortController().signal,vi.fn());throw new Error("expected failure");}catch(error){expect(error).toBeInstanceOf(AssistantError);expect((error as AssistantError).status).toBe(status);expect((error as Error).message).not.toContain("PRIVATE");}
});
test("missing done or upstream SSE errors are retryable failures",async()=>{
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response('event: error\ndata: {"message":"PRIVATE"}\n\n')));
  await expect(streamAssistant(body,new AbortController().signal,vi.fn())).rejects.toThrow("temporarily unavailable");
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response('event: delta\ndata: {"text":"Partial"}\n\n')));
  await expect(streamAssistant(body,new AbortController().signal,vi.fn())).rejects.toThrow("interrupted");
});
