import {render,screen} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {ActionError,ApiUnreachable} from "@/lib/api";

const swrMock=vi.hoisted(()=>vi.fn());
vi.mock("swr",()=>({default:swrMock}));
vi.mock("next/navigation",()=>({usePathname:()=>"/",useRouter:()=>({push:()=>{}})}));

import {BackendBanner,Shell} from "@/components/shell";

afterEach(()=>vi.resetAllMocks());

test("unreachable API shows the launcher command",()=>{
  render(<BackendBanner error={new ApiUnreachable()}/>);
  expect(screen.getByRole("alert")).toHaveTextContent("Backend not running");
  expect(screen.getByRole("alert")).toHaveTextContent(".\\run.ps1");
});

test("anonymous users do not see protected studio content",()=>{
  swrMock.mockImplementation((key:string)=>key==="/auth/me"
    ?{error:new ActionError("Authentication required",401)}
    :{});
  render(<Shell><div>Private job data</div></Shell>);
  expect(screen.queryByText("Private job data")).not.toBeInTheDocument();
  expect(screen.getByRole("heading",{name:"Welcome back."})).toBeInTheDocument();
  expect(screen.queryByRole("button",{name:/quick login/i})).not.toBeInTheDocument();
});
