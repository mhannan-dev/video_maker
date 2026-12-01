import {render,screen} from "@testing-library/react";
import {expect,test} from "vitest";
import {BackendBanner} from "@/components/shell";
import {ApiUnreachable} from "@/lib/api";
test("unreachable API shows the launcher command",()=>{
  render(<BackendBanner error={new ApiUnreachable()}/>);
  expect(screen.getByRole("alert")).toHaveTextContent("Backend not running");
  expect(screen.getByRole("alert")).toHaveTextContent(".\\run.ps1");
});
