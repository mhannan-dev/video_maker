import {afterEach,describe,expect,it} from "vitest";
import {cleanup,fireEvent,render,screen} from "@testing-library/react";
import {ThemeSwitch} from "@/components/theme-switch";

afterEach(()=>{cleanup();document.documentElement.removeAttribute("data-theme");try{localStorage.clear();}catch{}});

describe("ThemeSwitch",()=>{
  it("starts on Auto and follows the system",()=>{
    render(<ThemeSwitch/>);
    expect(screen.getByRole("button",{name:"Auto"})).toHaveAttribute("aria-pressed","true");
    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
  });

  it("sets and remembers dark, then returns to Auto",()=>{
    render(<ThemeSwitch/>);
    fireEvent.click(screen.getByRole("button",{name:"Dark"}));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(localStorage.getItem("vm-theme")).toBe("dark");
    expect(screen.getByRole("button",{name:"Dark"})).toHaveAttribute("aria-pressed","true");
    fireEvent.click(screen.getByRole("button",{name:"Auto"}));
    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
    expect(localStorage.getItem("vm-theme")).toBeNull();
  });
});
