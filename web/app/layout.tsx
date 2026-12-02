import type { Metadata } from "next";
import "./globals.css";
import "./landing.css";
import "./controls.css";
import "./theme.css";
import {Shell} from "@/components/shell";
import {themeBootScript} from "@/components/theme-switch";

export const metadata: Metadata = {title:"AI Video Maker", description:"Turn a topic into a narrated, captioned video in your local studio."};
export default function RootLayout({children}: {children: React.ReactNode}) {
  return <html lang="en" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{__html:themeBootScript}}/></head><body><Shell>{children}</Shell></body></html>;
}
