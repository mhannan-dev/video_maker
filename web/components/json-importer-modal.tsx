"use client";
import {useState} from "react";
import {ActionError,createProductionProject,FieldErrors} from "@/lib/api";
import type {ProductionProject,ProductionSheet} from "@/lib/types";

export function JsonImporterModal({onClose,onCreated}:{onClose:()=>void;onCreated:(project:ProductionProject)=>void}){
  const [raw,setRaw]=useState("");
  const [error,setError]=useState("");
  const [saving,setSaving]=useState(false);
  async function submit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setError("");
    let parsed:unknown;
    try{parsed=JSON.parse(raw);}catch{setError("Paste valid JSON before importing.");return;}
    if(!parsed||typeof parsed!=="object"||Array.isArray(parsed)){setError("The production sheet must be a JSON object.");return;}
    setSaving(true);
    try{const project=await createProductionProject(parsed as ProductionSheet);onCreated(project);}
    catch(reason){
      if(reason instanceof FieldErrors)setError(Object.values(reason.fields)[0]||"Check the production sheet fields.");
      else if(reason instanceof ActionError)setError(reason.message);
      else setError("The production sheet could not be saved. Try again.");
    }finally{setSaving(false);}
  }
  return <div className="youtube-modal-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget)onClose();}}>
    <section className="panel youtube-modal" role="dialog" aria-modal="true" aria-labelledby="production-import-title">
      <div className="youtube-section-heading"><div><p className="eyebrow">PRODUCTION SHEET</p><h2 id="production-import-title">Import your JSON</h2></div><button type="button" className="secondary" onClick={onClose}>Close</button></div>
      <p className="field-hint">Paste a sheet with title options, hook, script outline, editing notes and thumbnail idea. Optional: publishing title, platforms (YouTube, Facebook, Instagram), video type (reel, short or long), voiceover provider (ElevenLabs, Edge or your own recording), voiceover script, meta tags, description, hashtags and CTA.</p>
      <form onSubmit={submit}>
        <label className="field">Production sheet JSON<textarea aria-label="Production sheet JSON" rows={14} value={raw} onChange={event=>setRaw(event.target.value)} placeholder={'{\n  "title_options": ["A better supply chain"],\n  "hook": "How do products reach you?",\n  "script_outline": ["Ports", "Warehouses"],\n  "visual_editing_notes": ["Show a cargo ship"],\n  "thumbnail_idea": "A ship and a truck",\n  "description": "Video description",\n  "hashtags": ["trade", "logistics"],\n  "cta": "Subscribe for more",\n  "publish_title": "How a product crosses the world",\n  "platforms": ["youtube", "instagram"],\n  "video_type": "reel",\n  "voiceover_provider": "elevenlabs",\n  "voiceover_script": "Every product you own crossed an ocean.",\n  "meta_tags": ["supply chain", "logistics"]\n}'} required/></label>
        {error&&<p className="error-text" role="alert">{error}</p>}
        <div className="youtube-form-actions"><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={saving||!raw.trim()}>{saving?"Importing…":"Import production sheet"}</button></div>
      </form>
    </section>
  </div>;
}
