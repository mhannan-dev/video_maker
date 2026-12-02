"use client";
import {useSyncExternalStore} from "react";

export type ThemeChoice="system"|"light"|"dark";
const KEY="vm-theme";
const CHOICES:{value:ThemeChoice;label:string}[]=[{value:"system",label:"Auto"},{value:"light",label:"Light"},{value:"dark",label:"Dark"}];

/** The <html data-theme> attribute is the source of truth (storage may be blocked). */
function readChoice():ThemeChoice{
  const v=document.documentElement.getAttribute("data-theme");
  return v==="light"||v==="dark"?v:"system";
}

export function applyTheme(choice:ThemeChoice){
  const root=document.documentElement;
  if(choice==="system")root.removeAttribute("data-theme");else root.setAttribute("data-theme",choice);
  try {if(choice==="system")window.localStorage.removeItem(KEY);else window.localStorage.setItem(KEY,choice);}
  catch {/* storage unavailable: the choice lasts for this page only */}
}

/** Runs before hydration (see app/layout.tsx) so a saved theme never flashes. */
export const themeBootScript=`try{var t=localStorage.getItem("${KEY}");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;

const EVENT="vm-theme-change";
const subscribe=(onChange:()=>void)=>{window.addEventListener(EVENT,onChange);return ()=>window.removeEventListener(EVENT,onChange);};

export function ThemeSwitch({className=""}:{className?:string}){
  const choice=useSyncExternalStore<ThemeChoice>(subscribe,readChoice,()=>"system");
  const pick=(value:ThemeChoice)=>{applyTheme(value);window.dispatchEvent(new Event(EVENT));};
  return <div className={`theme-switch ${className}`.trim()} role="group" aria-label="Colour theme">
    {CHOICES.map(c=><button key={c.value} type="button" aria-pressed={choice===c.value} onClick={()=>pick(c.value)}>{c.label}</button>)}
  </div>;
}
