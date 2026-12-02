"use client";
import {useState} from "react";
import {api,FieldErrors} from "@/lib/api";
export interface AudioTrack {filename:string;title:string;artist:string;attribution_required:boolean;attribution:string}
export function AudioLibraryImport({onImported}:{onImported:(track:AudioTrack)=>void}){
 const [file,setFile]=useState<File|null>(null),[title,setTitle]=useState(""),[artist,setArtist]=useState("");
 const [required,setRequired]=useState(false),[attribution,setAttribution]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState("");
 async function upload(){
  if(!file||!file.name.toLowerCase().endsWith(".mp3")||file.size>20*1024*1024){setError("Choose an MP3 smaller than 20 MB.");return;}
  if(required&&!attribution.trim()){setError("Paste the attribution text supplied by YouTube.");return;}
  setBusy(true);setError("");
  try{
   const audio=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=()=>reject(new Error("Could not read the MP3."));reader.readAsDataURL(file);});
   const track=await api<AudioTrack>("/music/youtube/import",{method:"POST",body:JSON.stringify({filename:file.name,audio_base64:audio,title,artist,attribution_required:required,attribution})});
   onImported(track);setFile(null);
  }catch(error){setError(error instanceof FieldErrors?Object.values(error.fields).filter(Boolean).join(" "):error instanceof Error?error.message:"Import failed.");}finally{setBusy(false);}
 }
 return <details style={{marginTop:14}}><summary className="text-link" style={{cursor:"pointer"}}>Use YouTube Audio Library music</summary><p className="field-hint">Download an MP3 in YouTube Studio, then import it here. Track and attribution details are provided by you.</p><a className="text-link" href="https://www.youtube.com/audiolibrary" target="_blank" rel="noopener noreferrer">Open YouTube Audio Library ↗</a><div className="audio-library-fields" style={{marginTop:14}}><label htmlFor="youtube-mp3">Audio Library MP3 (up to 20 MB)</label><input id="youtube-mp3" type="file" accept=".mp3,audio/mpeg" onChange={event=>setFile(event.target.files?.[0]||null)}/><label htmlFor="music-title">Track title</label><input id="music-title" value={title} maxLength={200} onChange={event=>setTitle(event.target.value)}/><label htmlFor="music-artist">Artist</label><input id="music-artist" value={artist} maxLength={200} onChange={event=>setArtist(event.target.value)}/><label><input type="checkbox" checked={required} onChange={event=>setRequired(event.target.checked)}/> This track requires attribution</label><label htmlFor="music-attribution">Attribution text from YouTube</label><textarea id="music-attribution" value={attribution} maxLength={10000} onChange={event=>setAttribution(event.target.value)} rows={3}/><p className="field-hint">Check the track&apos;s licence in YouTube Studio. Required credits must be included in your video description.</p>{error&&<p className="error-text" role="alert">{error}</p>}<button type="button" className="secondary" disabled={busy} onClick={upload}>{busy?"Importing…":"Import and select track"}</button></div></details>;
}
