import {act,fireEvent,render,screen} from "@testing-library/react";
import {useState} from "react";
import {afterEach,expect,test,vi} from "vitest";
import {ScriptReview} from "@/components/script-review";
import {OwnMedia} from "@/components/own-media";
import type {CreatorScript,LanguageCode,ScriptHint} from "@/lib/types";
import * as client from "@/lib/api";

const warning:ScriptHint={scene:1,field:"visual_keyword",code:"not_english",message:"Use an English search phrase."};
const positive:ScriptHint={scene:1,field:"visual_keyword",code:"local_match",message:"Your local footage library has a matching clip."};
const script:CreatorScript={title:"Market story",scenes:[{narration:"একটি বাজারের গল্প বলা হচ্ছে",visual_keyword:"শেয়ার বাজার"}]};
const splitResult={title:script.title,scenes:script.scenes,fallback:true,hints:[warning,positive]};

afterEach(()=>{vi.useRealTimers();vi.restoreAllMocks();});

function ReviewHarness(){
  const [draft,setDraft]=useState(script);
  return <ScriptReview draft={draft} onChange={setDraft} onDiscard={vi.fn()} duration={15} language="bn" initialHints={[warning,positive]} />;
}

test("review displays warning summary and positive local-match styling",()=>{
  vi.spyOn(client,"api").mockResolvedValue({hints:[warning,positive]} as never);
  render(<ReviewHarness/>);
  expect(screen.getByRole("status")).toHaveTextContent("1 tip to improve this script");
  expect(screen.getByText(warning.message)).toHaveClass("warning");
  expect(screen.getByText(positive.message)).toHaveClass("positive");
});

test("review checks edits only after debounce and uses the newest script",async()=>{
  vi.useFakeTimers();
  const request=vi.spyOn(client,"api").mockResolvedValue({hints:[]} as never);
  render(<ReviewHarness/>);
  fireEvent.change(screen.getByLabelText("Scene 1 visual keyword"),{target:{value:"container port"}});
  await act(async()=>{await vi.advanceTimersByTimeAsync(349);});
  expect(request).not.toHaveBeenCalled();
  await act(async()=>{await vi.advanceTimersByTimeAsync(1);});
  expect(request).toHaveBeenCalledTimes(1);
  expect(request.mock.calls[0][0]).toBe("/scripts/check");
  expect(JSON.parse(request.mock.calls[0][1]!.body as string)).toMatchObject({
    title:"Market story",duration:15,language:"bn",scenes:[{visual_keyword:"container port"}],
  });
});

test("split scene shows warnings, positive local match, and own-clip guidance",async()=>{
  const request=vi.spyOn(client,"api").mockImplementation(async(path:string)=>path==="/scripts/split"?splitResult as never:{hints:[]} as never);
  render(<OwnMedia language={"bn" as LanguageCode} duration={15} onChange={vi.fn()}/>);
  fireEvent.click(screen.getByRole("switch",{name:/Write your own script/}));
  fireEvent.change(screen.getByLabelText("Your script"),{target:{value:"একটি বাজারের গল্প বলা হচ্ছে।"}});
  fireEvent.click(screen.getByRole("button",{name:"Split into scenes"}));
  expect(await screen.findByText(warning.message)).toHaveClass("warning");
  expect(screen.getByText(positive.message)).toHaveClass("positive");
  expect(screen.getByText("You can upload your own clip for this scene below.")).toBeInTheDocument();
  expect(request.mock.calls.some(call=>call[0]==="/scripts/split")).toBe(true);
});

test("a failed check keeps the last hints instead of clearing them",async()=>{
  vi.useFakeTimers();
  const fresh:ScriptHint={scene:1,field:"narration",code:"too_short",message:"Add a little more detail."};
  const request=vi.spyOn(client,"api").mockResolvedValueOnce({hints:[fresh]} as never)
    .mockRejectedValueOnce(new client.FieldErrors({narration:"String should have at least 1 character"}));
  render(<ReviewHarness/>);
  fireEvent.change(screen.getByLabelText("Scene 1 visual keyword"),{target:{value:"container port"}});
  await act(async()=>{await vi.advanceTimersByTimeAsync(350);});
  expect(screen.getByText(fresh.message)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Scene 1 narration"),{target:{value:""}});
  await act(async()=>{await vi.advanceTimersByTimeAsync(350);});
  expect(request).toHaveBeenCalledTimes(2);
  expect(screen.getByText(fresh.message)).toBeInTheDocument();
  expect(screen.queryByText("No script tips right now.")).not.toBeInTheDocument();
});
