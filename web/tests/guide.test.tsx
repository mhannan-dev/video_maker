import {render,screen,within} from "@testing-library/react";
import {afterEach,beforeEach,expect,test,vi} from "vitest";

const swrMock=vi.hoisted(()=>vi.fn());
const route=vi.hoisted(()=>({pathname:"/guide"}));
vi.mock("swr",()=>({default:swrMock}));
vi.mock("next/navigation",()=>({usePathname:()=>route.pathname,useRouter:()=>({push:vi.fn()})}));

import {Shell} from "@/components/shell";
import VideoGuide from "@/app/guide/page";

const account={user:{email:"creator@example.test",display_name:null},workspace:{id:"w1",name:"Studio"}};
beforeEach(()=>{
  swrMock.mockImplementation((key:string)=>key==="/auth/me"?{data:account,mutate:vi.fn()}:{});
  vi.spyOn(globalThis,"fetch");
});
afterEach(()=>{vi.restoreAllMocks();route.pathname="/guide";});

test("the sidebar links to the guide and marks it current on /guide",()=>{
  render(<Shell><p>content</p></Shell>);
  const nav=screen.getByRole("navigation",{name:"Main navigation"});
  const link=within(nav).getByRole("link",{name:"Video guide"});
  expect(link).toHaveAttribute("href","/guide");
  expect(link).toHaveAttribute("aria-current","page");
  expect(link).toHaveClass("active");
  expect(within(nav).getByRole("link",{name:"Generate Video"})).not.toHaveAttribute("aria-current");
});

test("the guide link keeps its accessible name and is not current elsewhere",()=>{
  route.pathname="/generate/video";
  render(<Shell><p>content</p></Shell>);
  // At the icon-only breakpoint the text is visually hidden; aria-label keeps the name.
  const link=screen.getByRole("link",{name:"Video guide"});
  expect(link).toHaveAttribute("aria-label","Video guide");
  expect(link).not.toHaveAttribute("aria-current");
});

test("the guide explains topic-driven generation with exact control labels and Bangla copy",()=>{
  const {container}=render(<VideoGuide/>);
  const text=container.textContent||"";
  for(const label of ["Generate Video","What's your video about?","Choose your canvas","Video resolution","Frame rate",
    "Stock video search","Unmatched scene visuals","Video effects","Voiceover","Narration voice","Subtitles",
    "Background music","Use YouTube Audio Library music","Track title","Artist","This track requires attribution",
    "Attribution text from YouTube","Import and select track","Create video","Download MP4","Download SRT","History",
    "Your own media","Write your own script","Split into scenes","Use my voice recording","Add your clip","Keep clip sound"]){
    expect(text,label).toContain(label);
  }
  expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(10);
  expect(text).toContain("Topic থেকেই studio নিজে story / voiceover script, narration আর stock B-roll footage বানায়");
  expect(screen.getByRole("heading",{name:"নিজের media"})).toBeInTheDocument();
  expect(text).toContain("নিজের script, এক voice recording আর প্রতি scene-এর নিজের clip");
  expect(container.querySelector("[lang='bn']")).not.toBeNull();
  expect(container.querySelector(".ui-label[lang='en']")).not.toBeNull();
});

test("reading the guide submits nothing and has no form controls",()=>{
  const {container}=render(<VideoGuide/>);
  expect(container.querySelector("form,input,select,textarea,button")).toBeNull();
  expect(globalThis.fetch).not.toHaveBeenCalled();
  expect(screen.getByRole("link",{name:"Start a Generate Video"})).toHaveAttribute("href","/generate/video");
});
