"use client";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {useEffect,useState} from "react";
import useSWR from "swr";
import {api,ApiUnreachable,ActionError} from "@/lib/api";
import {SignedOutLanding} from "@/components/landing";
import {AssistantPanel} from "@/components/assistant-panel";
import {ThemeSwitch} from "@/components/theme-switch";

type AuthAccount={user:{id?:string;email:string|null;display_name:string|null};workspace:{id:string;name:string}};
const devQuickLoginEnabled=process.env.NEXT_PUBLIC_DEV_QUICKLOGIN_ENABLED==="true";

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
    guide:<><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2Z"/><path d="M4 21V5M9 8h6M9 12h4"/></>,
    youtube:<><rect x="3" y="5" width="18" height="14" rx="4"/><path d="m10 9 5 3-5 3Z"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]||paths.spark}</svg>;
}
export function BackendBanner({error}:{error?:unknown}){
  return error instanceof ApiUnreachable?<div className="connection-banner" role="alert"><Icon name="info"/><span>Backend not running — start it with <code>.\run.ps1</code></span></div>:null;
}
export function Shell({children}:{children:React.ReactNode}){
  const pathname=usePathname();
  const {error}=useSWR("/health",api,{refreshInterval:5000});
  const {data:account,error:authError,mutate}=useSWR<AuthAccount>("/auth/me",api,{revalidateOnFocus:false});
  const [authMessage,setAuthMessage]=useState("");
  const [logoutBusy,setLogoutBusy]=useState(false);
  const [authLost,setAuthLost]=useState(false);
  const links=[{href:"/generate/video",label:"Generate Video",icon:"plus"},{href:"/jobs",label:"History",icon:"history"},{href:"/youtube",label:"YouTube Studio",icon:"youtube"},{href:"/setup",label:"Setup",icon:"setup"},{href:"/guide",label:"Video guide",icon:"guide"}];
  const isActive=(href:string)=>href==="/generate/video"?(pathname==="/"||pathname.startsWith("/generate")):pathname.startsWith(href);
  useEffect(()=>{
    const handleUnauthorized=()=>{setAuthLost(true);void mutate();};
    window.addEventListener("auth:unauthorized",handleUnauthorized);
    return ()=>window.removeEventListener("auth:unauthorized",handleUnauthorized);
  },[mutate]);
  const signedIn=async()=>{setAuthMessage("");await mutate();setAuthLost(false);};
  const logout=async()=>{
    setLogoutBusy(true);setAuthMessage("");
    try {await api("/auth/logout",{method:"POST"});await mutate();}
    catch(error){setAuthMessage(error instanceof Error?error.message:"Unable to sign out.");}
    finally {setLogoutBusy(false);}
  };
  if(!account||authLost){
    if(!authError)return <div className="auth-page"><div className="panel loading">Connecting to your private studio…</div></div>;
    if(!(authError instanceof ActionError&&authError.status===401))return <div className="auth-page"><div className="panel loading">Your studio could not be reached. Start it with <code>.\run.ps1</code>.</div></div>;
    return <><ThemeSwitch className="landing-theme"/><SignedOutLanding quickLoginEnabled={devQuickLoginEnabled} onSignedIn={signedIn}/></>;
  }
  return <div className="studio-shell">
    <aside className="sidebar">
      <Link href="/generate/video" className="wordmark" aria-label="AI Video Maker home"><span className="brand-symbol"><i/><i/><i/></span>ai-video-maker<span className="wordmark-dot">.</span></Link>
      <div className="workspace-chip"><span className="workspace-avatar">{(account.workspace.name[0]||"W").toUpperCase()}</span><div><strong>{account.workspace.name}</strong><small>{account.user.email||"Personal studio"}</small></div><span className="local-label">LOCAL</span></div>
      <p className="nav-label">CREATE SOMETHING</p>
      <nav aria-label="Main navigation">{links.map(link=><Link key={link.href} href={link.href} aria-label={link.label} aria-current={isActive(link.href)?"page":undefined} className={`nav-item ${isActive(link.href)?"active":""}`}><Icon name={link.icon}/>{link.label}{link.href==="/generate/video"&&<span className="nav-plus">+</span>}</Link>)}</nav>
      <div className="sidebar-bottom"><div className="local-note"><span className={`status-dot ${error?"offline":""}`}/><div><strong>{error?"Studio disconnected":"Your local studio"}</strong><small>Videos stay on your computer</small></div></div><span className="sidebar-foot">A little idea. A new perspective.</span></div>
    </aside>
    <div className="studio-main"><header className="topbar"><span>Workspace <span className="crumb-slash">/</span> <strong>{pathname.startsWith("/setup")?"Setup":pathname.startsWith("/guide")?"Video guide":pathname.startsWith("/youtube")?"YouTube Studio":pathname.startsWith("/jobs/")?"Video project":pathname==="/jobs"?"History":"Generate Video"}</strong></span><span className="topbar-actions"><ThemeSwitch/><AssistantPanel key={`${account.user.id??account.user.email}:${account.workspace.id}`} scope={`${account.user.id??account.user.email}:${account.workspace.id}`}/><span className="private-chip"><span className="status-dot"/>Private workspace <button className="sign-out" type="button" disabled={logoutBusy} onClick={logout}>{logoutBusy?"Signing out…":"Sign out"}</button></span></span></header><main className="main-content"><BackendBanner error={error}/>{authMessage&&<p className="error-text" role="alert">{authMessage}</p>}{children}</main></div>
  </div>;
}
