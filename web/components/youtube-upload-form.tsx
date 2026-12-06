"use client";
import {useState} from "react";
import {ActionError,FieldErrors,uploadYouTubeVideo} from "@/lib/api";
import type {YouTubePrivacy,YouTubeUploadResult} from "@/lib/types";

export function UploadForm({connected}:{connected:boolean}){
  const [file,setFile]=useState<File|null>(null);
  const [title,setTitle]=useState("");
  const [description,setDescription]=useState("");
  const [tags,setTags]=useState("");
  const [privacy,setPrivacy]=useState<YouTubePrivacy>("private");
  const [progress,setProgress]=useState<number|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [result,setResult]=useState<YouTubeUploadResult|null>(null);

  async function submit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setError("");setResult(null);
    if(!connected){setError("Connect a YouTube channel before uploading.");return;}
    if(!file){setError("Choose a rendered video file.");return;}
    if(file.size>300*1024*1024){setError("Choose a video smaller than 300 MB.");return;}
    setBusy(true);setProgress(0);
    try{
      const uploaded=await uploadYouTubeVideo(file,{title:title.trim(),description,tags:tags.split(",").map(tag=>tag.trim().replace(/^#/u,"")).filter(Boolean),privacy_status:privacy},setProgress);
      setResult(uploaded);
    }catch(reason){
      if(reason instanceof FieldErrors)setError(Object.values(reason.fields)[0]||"Check the upload details.");
      else if(reason instanceof ActionError)setError(reason.message);
      else setError("Upload failed. Check your connection and try again.");
    }finally{setBusy(false);setProgress(null);}
  }

  return <form className="panel youtube-upload-form" onSubmit={submit}>
    <div className="youtube-section-heading"><div><p className="eyebrow">READY TO SHARE</p><h2>Upload a rendered video</h2></div><span className="youtube-private-pill">Private by default</span></div>
    <p className="field-hint">Your video uploads resumably to YouTube. Review it in YouTube Studio before changing visibility.</p>
    <label className="field">Rendered video<input aria-label="Rendered video" type="file" accept="video/*,.mp4,.mov,.m4v,.webm,.avi,.mkv,.mpeg,.mpg,.3gp" onChange={event=>setFile(event.target.files?.[0]||null)} disabled={busy}/></label>
    <div className="youtube-form-grid">
      <label className="field">Title<input value={title} onChange={event=>setTitle(event.target.value)} maxLength={100} required disabled={busy}/></label>
      <label className="field">Privacy<select aria-label="Privacy status" value={privacy} onChange={event=>setPrivacy(event.target.value as YouTubePrivacy)} disabled={busy}><option value="private">Private — only you can view</option><option value="unlisted">Unlisted — link access</option><option value="public">Public — anyone can view</option></select></label>
    </div>
    <label className="field">Description<textarea rows={4} value={description} onChange={event=>setDescription(event.target.value)} maxLength={5000} disabled={busy}/></label>
    <label className="field">Tags <span className="field-hint">Separate tags with commas.</span><input value={tags} onChange={event=>setTags(event.target.value)} placeholder="trade, logistics, supply chain" disabled={busy}/></label>
    {progress!==null&&<div className="youtube-progress" role="status"><span>{progress<100?`Sending video · ${progress}%`:"Sending video to YouTube…"}</span><progress value={progress} max={100}/></div>}
    {error&&<p className="error-text" role="alert">{error}</p>}
    {result&&<p className="youtube-success" role="status">Upload complete. <a href={result.url} target="_blank" rel="noreferrer">Review in YouTube Studio</a></p>}
    <button className="primary" disabled={busy||!connected}>{busy?"Uploading…":"Upload video"}</button>
    {!connected&&<p className="field-hint">Connect your YouTube channel to enable uploads.</p>}
  </form>;
}
