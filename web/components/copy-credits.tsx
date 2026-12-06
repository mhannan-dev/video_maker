"use client";
import { useEffect, useState } from "react";
import { credits } from "@/lib/api";
import { Icon } from "./shell";

/** "Copy credits" for a finished job; hidden while loading and when the job has no credits file. */
export function CopyCredits({ jobId }: { jobId: string }) {
  const [text, setText] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    credits(jobId).then(value => { if (live) setText(value); }).catch(() => { if (live) setText(null); });
    return () => { live = false; };
  }, [jobId]);
  if (!text) return null;
  async function copy() {
    setError("");
    try { await navigator.clipboard.writeText(text!); setCopied(true); window.setTimeout(() => setCopied(false), 2000); }
    catch { setError("Copy failed. Select the credits on the job page instead."); }
  }
  return <>
    <button type="button" className="secondary" onClick={copy}><Icon name="check" size={15} />{copied ? "Copied" : "Copy credits"}</button>
    {copied && <span className="sr-only" role="status">Credits copied</span>}
    {error && <span className="error-text" role="alert">{error}</span>}
  </>;
}
