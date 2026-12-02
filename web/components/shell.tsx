"use client";
import Link from "next/link";
import {usePathname} from "next/navigation";
import useSWR from "swr";
import {api,ApiUnreachable} from "@/lib/api";

export function Icon({name,size=20}:{name:string;size?:number}){
  const paths:Record<string,React.ReactNode>={
    plus:<path d="M12 5v14M5 12h14"/>,
    history:<><path d="M3 10a9 9 0 1 1 1 7M3 4v6h6M12 7v5l3 2"/></>,
    setup:<><path d="m9 3 6 0 1 3 3 1 2 5-2 5-3 1-1 3H9l-1-3-3-1-2-5 2-5 3-1Z"/><circle cx="12" cy="12" r="3"/></>,
    arrow:<path d="M4 12h16m-6-6 6 6-6 6"/>,
    play:<path d="m9 5 11 7-11 7Z"/>,
    check:<path d="m5 12 4 4L19 6"/>,
    close:<path d="m6 6 12 12M18 6 6 18"/>,
    download:<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>,
    spark:<><path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z"/></>,
    info:<><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/></>,
    chevron:<path d="m9 5 7 7-7 7"/>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]||paths.spark}</svg>;
}
export function BackendBanner({error}:{error?:unknown}){
  return error instanceof ApiUnreachable?<div className="connection-banner" role="alert"><Icon name="info"/><span>Backend not running — start it with <code>.\run.ps1</code></span></div>:null;
}
export function Shell({children}:{children:React.ReactNode}){
  const pathname=usePathname();
  const {error}=useSWR("/health",api,{refreshInterval:5000});
  const links=[{href:"/",label:"New video",icon:"plus"},{href:"/jobs",label:"History",icon:"history"},{href:"/setup",label:"Setup",icon:"setup"}];
  return <div className="studio-shell">
    <aside className="sidebar">
      <Link href="/" className="wordmark" aria-label="AI Video Maker home"><span className="brand-symbol"><i/><i/><i/></span>ai-video-maker<span className="wordmark-dot">.</span></Link>
      <div className="workspace-chip"><span className="workspace-avatar">M</span><div><strong>My workspace</strong><small>Personal studio</small></div><span className="local-label">LOCAL</span></div>
      <p className="nav-label">CREATE SOMETHING</p>
      <nav aria-label="Main navigation">{links.map(link=><Link key={link.href} href={link.href} className={`nav-item ${(link.href==="/"?pathname==="/":pathname.startsWith(link.href))?"active":""}`}><Icon name={link.icon}/>{link.label}{link.href==="/"&&<span className="nav-plus">+</span>}</Link>)}</nav>
      <div className="sidebar-bottom"><div className="local-note"><span className={`status-dot ${error?"offline":""}`}/><div><strong>{error?"Studio disconnected":"Your local studio"}</strong><small>Videos stay on your computer</small></div></div><span className="sidebar-foot">A little idea. A new perspective.</span></div>
    </aside>
    <div className="studio-main"><header className="topbar"><span>Workspace <span className="crumb-slash">/</span> <strong>{pathname.startsWith("/setup")?"Setup":pathname.startsWith("/jobs/")?"Video project":pathname==="/jobs"?"History":"New video"}</strong></span><span className="private-chip"><span className="status-dot"/>Private workspace</span></header><main className="main-content"><BackendBanner error={error}/>{children}</main></div>
  </div>;
}
