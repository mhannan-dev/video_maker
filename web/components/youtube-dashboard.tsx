"use client";
import {useState,useSyncExternalStore} from "react";
import Image from "next/image";
import useSWR from "swr";
import {ActionError,beginYouTubeConnection,disconnectYouTube,productionProjects,updateProductionProject,youtubeConnection,youtubeStats,recentYouTubeVideos} from "@/lib/api";
import type {ProductionProject,PublishPlatform,PublishVideoType,SheetVoiceoverProvider,YouTubeConnection,YouTubeStats,YouTubeVideosResult} from "@/lib/types";

const PLATFORM_LABELS:Record<PublishPlatform,string>={youtube:"YouTube",facebook:"Facebook",instagram:"Instagram"};
const VIDEO_TYPE_LABELS:Record<PublishVideoType,string>={reel:"Reel · Vertical 9:16",short:"Short · Vertical 9:16",long:"Long video · Landscape 16:9"};
const VOICEOVER_LABELS:Record<SheetVoiceoverProvider,string>={elevenlabs:"ElevenLabs",edge:"Microsoft Edge TTS",own_recording:"Your own recording"};
import {JsonImporterModal} from "@/components/json-importer-modal";
import {UploadForm} from "@/components/youtube-upload-form";
import {Icon} from "@/components/shell";

export function ProjectCard({project,onUpdate}:{project:ProductionProject;onUpdate:(next:ProductionProject)=>void}){
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [expanded,setExpanded]=useState(false);
  async function save(update:{selected_title?:string;checked_items?:number[]}){
    setBusy(true);setError("");
    const optimistic={...project,...update};
    onUpdate(optimistic);
    try{onUpdate(await updateProductionProject(project.id,update));}
    catch(reason){onUpdate(project);setError(reason instanceof ActionError?reason.message:"Project changes could not be saved.");}
    finally{setBusy(false);}
  }
  const checked=new Set(project.checked_items);
  // Older sheets have no publishing fields; show the same defaults the API now applies.
  const sheet=project.sheet;
  const workingTitle=project.selected_title||sheet.title_options[0];
  const platforms=(sheet.platforms?.length?sheet.platforms:["youtube"] as PublishPlatform[]).map(item=>PLATFORM_LABELS[item]??item).join(" · ");
  const videoType=VIDEO_TYPE_LABELS[sheet.video_type??"short"]??sheet.video_type;
  const voiceover=sheet.voiceover_provider?VOICEOVER_LABELS[sheet.voiceover_provider]??sheet.voiceover_provider:"Not chosen";
  const voiceoverScript=sheet.voiceover_script?.trim()??"";
  const metaTags=sheet.meta_tags?.length?sheet.meta_tags.join(", "):"—";
  return <article className="panel youtube-project-card">
    <div className="youtube-section-heading"><div><p className="eyebrow">PRODUCTION PROJECT</p><h3>{project.selected_title||project.sheet.title_options[0]}</h3></div><button className="secondary" type="button" aria-expanded={expanded} onClick={()=>setExpanded(value=>!value)}>{expanded?"Hide script":"Open script"}</button></div>
    <p className="youtube-hook">{project.sheet.hook}</p>
    <label className="field">Working title<select aria-label="Project title" value={project.selected_title||project.sheet.title_options[0]} disabled={busy} onChange={event=>void save({selected_title:event.target.value})}>{project.sheet.title_options.map(option=><option key={option} value={option}>{option}</option>)}</select></label>
    {expanded&&<section className="youtube-teleprompter" aria-label="Teleprompter script">{voiceoverScript&&<><h4>Voiceover script</h4><p className="youtube-voiceover-script">{voiceoverScript}</p></>}<h4>Script outline</h4><ol>{project.sheet.script_outline.map((line,index)=><li key={`${index}-${line}`}>{line}</li>)}</ol></section>}
    <section className="youtube-checklist" aria-label="Visual editing checklist"><h4>Visual editing checklist</h4>{project.sheet.visual_editing_notes.length?project.sheet.visual_editing_notes.map((note,index)=><label className="youtube-check-item" key={`${index}-${note}`}><input type="checkbox" aria-label={note} checked={checked.has(index)} disabled={busy} onChange={event=>{const next=new Set(checked);if(event.target.checked)next.add(index);else next.delete(index);void save({checked_items:[...next].sort((a,b)=>a-b)});}}/><span>{note}</span></label>):<p className="field-hint">No visual editing notes were added.</p>}</section>
    <section className="youtube-project-details youtube-publishing" aria-label="Publishing"><h4>Publishing</h4><p><strong>Publishing title</strong><span>{sheet.publish_title||workingTitle}</span></p><p><strong>Platforms</strong><span>{platforms}</span></p><p><strong>Video type</strong><span>{videoType}</span></p><p><strong>Voiceover</strong><span>{voiceover}{voiceoverScript?" · script ready (Open script)":""}</span></p><p><strong>Meta tags</strong><span>{metaTags}</span></p></section>
    <div className="youtube-project-details"><p><strong>Thumbnail idea</strong><span>{project.sheet.thumbnail_idea}</span></p><p><strong>Description</strong><span>{project.sheet.description||"—"}</span></p><p><strong>Hashtags</strong><span>{project.sheet.hashtags.map(tag=>`#${tag}`).join(" ")||"—"}</span></p><p><strong>Call to action</strong><span>{project.sheet.cta||"—"}</span></p></div>
    {error&&<p role="alert" className="error-text">{error}</p>}
  </article>;
}

export function Dashboard(){
  const [showImporter,setShowImporter]=useState(false);
  const [actionNotice,setActionNotice]=useState("");
  const search=useSyncExternalStore(
    callback=>{window.addEventListener("popstate",callback);return()=>window.removeEventListener("popstate",callback);},
    ()=>window.location.search,
    ()=>"",
  );
  const callbackStatus=new URLSearchParams(search).get("youtube");
  const callbackNotice=callbackStatus==="connected"?"YouTube channel connected.":callbackStatus==="denied"?"YouTube access was not granted.":callbackStatus==="error"?"YouTube connection could not be completed. Try again.":"";
  const notice=actionNotice||callbackNotice;
  const {data:connection,error:connectionError,mutate:refreshConnection}=useSWR<YouTubeConnection>("/youtube/connection",youtubeConnection,{revalidateOnFocus:false});
  const connected=connection?.connected===true;
  const {data:stats,error:statsError}=useSWR<YouTubeStats>(connected?"/youtube/stats":null,youtubeStats,{revalidateOnFocus:false});
  const {data:recent,error:recentError}=useSWR<YouTubeVideosResult>(connected?"/youtube/videos/recent":null,recentYouTubeVideos,{revalidateOnFocus:false});
  const {data:projectData,error:projectError,mutate:refreshProjects}=useSWR("/projects",productionProjects,{revalidateOnFocus:false});

  async function created(project:ProductionProject){
    await refreshProjects(current=>({projects:[project,...(current?.projects||[]).filter(item=>item.id!==project.id)]}),{revalidate:false});
    setShowImporter(false);
  }
  async function updated(project:ProductionProject){
    await refreshProjects(current=>({projects:(current?.projects||[]).map(item=>item.id===project.id?project:item)}),{revalidate:false});
  }
  async function disconnect(){
    setActionNotice("");
    try{await disconnectYouTube();await refreshConnection();setActionNotice("YouTube channel disconnected.");}
    catch(reason){setActionNotice(reason instanceof ActionError?reason.message:"The channel could not be disconnected.");}
  }

  return <main className="youtube-dashboard">
    <header className="youtube-hero"><div><p className="eyebrow">YOUTUBE PRODUCTION</p><h1>Channel studio</h1><p>Plan each production, review channel performance, and upload rendered videos for review.</p></div>{connected?<div className="youtube-channel-actions"><span className="youtube-connected-pill">Connected · {connection.channel_title}</span><button className="secondary" type="button" onClick={()=>void disconnect()}>Disconnect</button></div>:<button type="button" className="primary" onClick={beginYouTubeConnection}><Icon name="play" size={16}/>Connect YouTube channel</button>}</header>
    {notice&&<p className="youtube-notice" role="status">{notice}</p>}
    {connectionError&&<p className="error-text" role="alert">{connectionError instanceof ActionError&&connectionError.status===503?"Add YouTube OAuth settings in fast_api/.env to connect a channel.":"YouTube connection status could not be loaded."}</p>}
    {connected&&<>
      <section className="youtube-section" aria-labelledby="youtube-analytics-title"><div className="youtube-section-heading"><div><p className="eyebrow">LAST 28 COMPLETE DAYS</p><h2 id="youtube-analytics-title">Channel performance</h2></div><span className="field-hint">{stats?`${stats.start_date} — ${stats.end_date}`:""}</span></div>
        {stats?<div className="youtube-metrics"><Metric label="Views" value={stats.views.toLocaleString()}/><Metric label="Watch time" value={`${stats.watchTimeHours.toLocaleString()} hrs`}/><Metric label="Subscriber change" value={`${stats.subscriberChange>0?"+":""}${stats.subscriberChange.toLocaleString()}`} note={`${stats.subscribersGained} gained · ${stats.subscribersLost} lost`}/></div>:<div className="panel loading" role={statsError?"alert":"status"}>{statsError?"Analytics are temporarily unavailable.":"Loading channel analytics…"}</div>}
      </section>
      <section className="youtube-section" aria-labelledby="youtube-recent-title"><div className="youtube-section-heading"><div><p className="eyebrow">RECENT UPLOADS</p><h2 id="youtube-recent-title">Your latest videos</h2></div></div>
        {recentError?<p className="panel" role="alert">Recent videos could not be loaded. Try refreshing the page.</p>:recent?.videos.length?<div className="youtube-video-grid">{recent.videos.slice(0,5).map(video=><a className="youtube-video-card" href={video.url} target="_blank" rel="noreferrer" key={video.id}>{video.thumbnail?<Image src={video.thumbnail} alt="" width={320} height={180} unoptimized/>:<span className="youtube-thumbnail-placeholder">Video</span>}<strong>{video.title}</strong><small>{video.view_count.toLocaleString()} views{video.published_at?` · ${new Date(video.published_at).toLocaleDateString()}`:""}</small></a>)}</div>:recent?<p className="panel">No videos have been uploaded to this channel yet.</p>:<div className="panel loading" role="status">Loading recent videos…</div>}
      </section>
    </>}
    <section className="youtube-section" aria-labelledby="youtube-projects-title"><div className="youtube-section-heading"><div><p className="eyebrow">PLAN AND PRODUCE</p><h2 id="youtube-projects-title">Production sheets</h2></div><button className="primary" type="button" onClick={()=>setShowImporter(true)}>Import JSON sheet</button></div>
      {projectError?<p className="panel" role="alert">Production projects could not be loaded.</p>:projectData?.projects.length?<div className="youtube-project-list">{projectData.projects.map(project=><ProjectCard project={project} onUpdate={project=>void updated(project)} key={project.id}/>)}</div>:projectData?<p className="panel">Import a production sheet to create your first checklist and teleprompter.</p>:<div className="panel loading" role="status">Loading production sheets…</div>}
    </section>
    {connected?<section className="youtube-section"><UploadForm connected={connected}/></section>:<section className="youtube-section"><div className="panel youtube-connect-callout"><div><p className="eyebrow">PUBLISH A FINISHED VIDEO</p><h2>Connect your channel to upload</h2><p className="field-hint">Production sheets are available now. Connect YouTube to see analytics and upload a private draft.</p></div><button className="primary" type="button" onClick={beginYouTubeConnection}>Connect YouTube</button></div></section>}
    {showImporter&&<JsonImporterModal onClose={()=>setShowImporter(false)} onCreated={project=>void created(project)}/>}
  </main>;
}

function Metric({label,value,note}:{label:string;value:string;note?:string}){return <article className="panel youtube-metric"><span>{label}</span><strong>{value}</strong>{note&&<small>{note}</small>}</article>;}
