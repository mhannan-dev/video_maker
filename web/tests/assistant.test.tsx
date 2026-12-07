import {act,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {renderToString} from "react-dom/server";
import {afterEach,beforeEach,expect,test,vi} from "vitest";
import {AssistantError} from "@/lib/api";
import {clearAssistantBridge,takeAssistantTransfer} from "@/lib/assistant-store";

const mocks=vi.hoisted(()=>({api:vi.fn(),stream:vi.fn(),push:vi.fn()}));
vi.mock("next/navigation",()=>({usePathname:()=>"/jobs",useRouter:()=>({push:mocks.push})}));
vi.mock("@/lib/api",async original=>({...await original<typeof import("@/lib/api")>(),api:mocks.api,streamAssistant:mocks.stream}));
import {AssistantPanel} from "@/components/assistant-panel";

beforeEach(()=>{
  localStorage.clear();sessionStorage.clear();clearAssistantBridge();
  mocks.api.mockResolvedValue({available:true,model:"deepseek-chat"});
  mocks.stream.mockImplementation(async(_body,_signal,delta)=>{delta("An ocean story.");});
});
afterEach(()=>{vi.resetAllMocks();vi.restoreAllMocks();});
async function open(){render(<AssistantPanel scope="user:workspace"/>);fireEvent.click(screen.getByRole("button",{name:"Assistant"}));await waitFor(()=>expect(screen.getByLabelText("Message the assistant")).toBeEnabled());}
async function send(){await act(async()=>{fireEvent.change(screen.getByLabelText("Message the assistant"),{target:{value:"Help with an ocean script"}});fireEvent.click(screen.getByRole("button",{name:"Send"}));});}

test("saved open state waits until hydration before rendering the portal",async()=>{
  localStorage.setItem("vm-assistant-open","true");
  const markup=renderToString(<AssistantPanel scope="user:workspace"/>);
  expect(markup).toContain('aria-expanded="false"');
  expect(markup).not.toContain('class="assistant-panel"');
  render(<AssistantPanel scope="user:workspace"/>);
  expect(screen.getByRole("complementary",{name:"Assistant"})).toBeInTheDocument();
  await waitFor(()=>expect(screen.getByLabelText("Message the assistant")).toBeEnabled());
});

test("header toggle, Escape and Ctrl+/ remember visibility",async()=>{
  await open();expect(screen.getByRole("complementary",{name:"Assistant"})).toBeVisible();
  fireEvent.keyDown(window,{key:"Escape"});expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
  fireEvent.keyDown(window,{key:"/",ctrlKey:true});expect(screen.getByRole("complementary")).toBeVisible();
  expect(localStorage.getItem("vm-assistant-open")).toBe("true");
  fireEvent.click(screen.getByRole("button",{name:"Close assistant"}));expect(localStorage.getItem("vm-assistant-open")).toBe("false");
});

test("streams partial replies and Stop aborts without an error",async()=>{
  mocks.stream.mockImplementation((_body,signal,delta)=>new Promise((_resolve,reject)=>{delta("First words");signal.addEventListener("abort",()=>reject(new DOMException("Aborted","AbortError")));}));
  await open();await send();await screen.findByText("First words");
  expect(screen.getByRole("status")).toHaveTextContent("responding");
  const signal=mocks.stream.mock.calls[0][1] as AbortSignal;
  fireEvent.click(screen.getByRole("button",{name:"Stop"}));
  expect(signal.aborted).toBe(true);expect(screen.getByRole("status")).toHaveTextContent("stopped");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("not configured disables input and identifies the setting",async()=>{
  mocks.api.mockResolvedValue({available:false,model:"deepseek-chat"});
  render(<AssistantPanel scope="user:workspace"/>);fireEvent.click(screen.getByRole("button",{name:"Assistant"}));
  await screen.findByText("Add DEEPSEEK_API_KEY in .env to use the assistant");
  expect(screen.getByLabelText("Message the assistant")).toBeDisabled();
});

test.each([401,403,429,502,0])("shows retry for error %s",async(status)=>{
  mocks.stream.mockRejectedValue(status?new AssistantError(`Error ${status}`,status,status===429?10:0):new TypeError("Network error"));
  await open();await send();expect(await screen.findByRole("alert")).toHaveTextContent(status?`Error ${status}`:"Network error");
  expect(screen.getByRole("button",{name:"Retry"})).toBeEnabled();
  if(status===429)expect(screen.getByRole("alert")).toHaveTextContent("Retry after");
  else {await act(async()=>{fireEvent.click(screen.getByRole("button",{name:"Retry"}));});await waitFor(()=>expect(mocks.stream).toHaveBeenCalledTimes(2));}
});

test("safe text, fenced scripts and handoff actions without URL content",async()=>{
  mocks.stream.mockImplementation(async(_body,_signal,delta)=>delta('An idea <img src=x onerror=alert(1)>\n```script\nThe ocean tells a story.\n```'));
  await open();await send();await screen.findByRole("button",{name:"Use as my script"});
  expect(document.querySelector("img")).toBeNull();expect(screen.getByText(/<img src=x onerror/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Use as my script"}));
  expect(takeAssistantTransfer()).toEqual({kind:"script",text:"The ocean tells a story."});
  expect(mocks.push).toHaveBeenCalledWith("/generate/video");
  fireEvent.click(screen.getByRole("button",{name:"Use as topic"}));expect(takeAssistantTransfer()?.kind).toBe("topic");
});

test("scoped history survives reload and New chat clears it",async()=>{
  await open();await send();await screen.findByText("An ocean story.");
  expect(JSON.parse(sessionStorage.getItem("vm-assistant-history:user:workspace")||"[]")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button",{name:"New chat"}));
  expect(sessionStorage.getItem("vm-assistant-history:user:workspace")).toBe("[]");
  expect(screen.queryByText("An ocean story.")).not.toBeInTheDocument();
});

test("mobile sheet traps focus and desktop state is non-modal",async()=>{
  vi.stubGlobal("matchMedia",()=>({matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn()}));
  await open();const dialog=screen.getByRole("dialog",{name:"Assistant"});expect(dialog).toHaveAttribute("aria-modal","true");
  const first=screen.getByRole("button",{name:"Close assistant"});first.focus();
  fireEvent.keyDown(window,{key:"Tab",shiftKey:true});expect(dialog.contains(document.activeElement)).toBe(true);expect(document.activeElement).not.toBe(first);
  fireEvent.keyDown(window,{key:"Escape"});expect(screen.queryByRole("dialog")).not.toBeInTheDocument();vi.unstubAllGlobals();
});

test("blocked storage still permits an in-memory conversation",async()=>{
  vi.spyOn(Storage.prototype,"getItem").mockImplementation(()=>{throw new Error("blocked");});
  vi.spyOn(Storage.prototype,"setItem").mockImplementation(()=>{throw new Error("blocked");});
  await open();await send();expect(await screen.findByText("An ocean story.")).toBeInTheDocument();
});
