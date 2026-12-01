import type { Metadata } from "next";
import "./globals.css";
import {Shell} from "@/components/shell";

export const metadata: Metadata = {title:"Frame — Video Studio", description:"Turn a topic into a narrated, captioned video in your local studio."};
export default function RootLayout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body><Shell>{children}</Shell></body></html>;
}
