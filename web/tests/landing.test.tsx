import {fireEvent,render,screen,waitFor} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import * as client from "@/lib/api";

const swrMock=vi.hoisted(()=>vi.fn());
vi.mock("swr",()=>({default:swrMock}));

import {SignedOutLanding,type SeedAccount} from "@/components/landing";

const accounts:SeedAccount[]=[
  {key:"demo",display_name:"Local demo user",email:"dev@yopmail.com",workspace_name:"My workspace",description:"Default studio."},
  {key:"bangla",display_name:"Bangla creator",email:"bangla.creator@yopmail.com",workspace_name:"বাংলা স্টুডিও",description:"Bangla testing."},
];

afterEach(()=>{vi.resetAllMocks();vi.restoreAllMocks();});

test("landing introduces the studio and lists seed accounts when quick login is enabled",()=>{
  swrMock.mockReturnValue({data:{accounts}});
  render(<SignedOutLanding quickLoginEnabled onSignedIn={vi.fn()}/>);
  expect(screen.getByRole("heading",{name:"Welcome back."})).toBeInTheDocument();
  expect(screen.getByText("Original scripts")).toBeInTheDocument();
  expect(swrMock).toHaveBeenCalledWith("/auth/dev/accounts",expect.any(Function),expect.anything());
  expect(screen.getByRole("button",{name:"Continue with local quick login"})).toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Sign in as Bangla creator"})).toHaveTextContent("বাংলা স্টুডিও");
});

test("choosing a seed account signs in as that account",async()=>{
  swrMock.mockReturnValue({data:{accounts}});
  const request=vi.spyOn(client,"api").mockResolvedValue({});
  const signedIn=vi.fn();
  render(<SignedOutLanding quickLoginEnabled onSignedIn={signedIn}/>);
  fireEvent.click(screen.getByRole("button",{name:"Sign in as Bangla creator"}));
  await waitFor(()=>expect(signedIn).toHaveBeenCalled());
  expect(request).toHaveBeenCalledWith("/auth/dev/quick-login",{method:"POST",body:JSON.stringify({account:"bangla"})});
});

test("default quick login sends no account and shows disabled-server errors",async()=>{
  swrMock.mockReturnValue({data:{accounts}});
  const request=vi.spyOn(client,"api").mockRejectedValue(new client.ActionError("Not found",404));
  const signedIn=vi.fn();
  render(<SignedOutLanding quickLoginEnabled onSignedIn={signedIn}/>);
  fireEvent.click(screen.getByRole("button",{name:"Continue with local quick login"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Quick login is disabled");
  expect(request).toHaveBeenCalledWith("/auth/dev/quick-login",{method:"POST"});
  expect(signedIn).not.toHaveBeenCalled();
});

test("without quick login the landing fetches no seed accounts and explains how to enable it",()=>{
  swrMock.mockReturnValue({});
  render(<SignedOutLanding quickLoginEnabled={false} onSignedIn={vi.fn()}/>);
  expect(swrMock).toHaveBeenCalledWith(null,expect.any(Function),expect.anything());
  expect(screen.queryByRole("button",{name:/quick login|sign in as/i})).not.toBeInTheDocument();
  expect(screen.getByText("AUTH_DEV_QUICKLOGIN_ENABLED=true")).toBeInTheDocument();
});
