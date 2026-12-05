"use client";
import { useEffect, useState } from "react";
import { api, deleteUpload, FieldErrors, uploadFile } from "@/lib/api";
import type { CreatorScript, LanguageCode, ScriptScene, SplitScriptResult } from "@/lib/types";

export interface OwnClip {
  uploadId: string;
  filename: string;
  keepAudio: boolean;
}
export interface OwnVoice {
  uploadId: string;
  filename: string;
}
export interface OwnMediaValue {
  script: CreatorScript | null;
  voiceUploadId: string | null;
  voiceFilename: string | null;
  clips: Record<number, OwnClip>;
}
export const EMPTY_OWN_MEDIA: OwnMediaValue = { script: null, voiceUploadId: null, voiceFilename: null, clips: {} };

function messageOf(error: unknown) {
  if (error instanceof FieldErrors) return Object.values(error.fields)[0] || error.message;
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

export function OwnMedia({ language, duration, onChange }: { language: LanguageCode; duration: number; onChange: (value: OwnMediaValue) => void }) {
  const [enabled, setEnabled] = useState(false);
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [scenes, setScenes] = useState<ScriptScene[] | null>(null);
  const [fallback, setFallback] = useState(false);
  const [splitting, setSplitting] = useState(false);
  const [voice, setVoice] = useState<OwnVoice | null>(null);
  const [voiceProgress, setVoiceProgress] = useState<number | null>(null);
  const [clips, setClips] = useState<Record<number, OwnClip>>({});
  const [clipProgress, setClipProgress] = useState<Record<number, number>>({});
  const [error, setError] = useState("");

  useEffect(() => {
    onChange({
      script: scenes ? { title: title.trim() || "My video", scenes } : null,
      voiceUploadId: voice?.uploadId ?? null,
      voiceFilename: voice?.filename ?? null,
      clips,
    });
  }, [onChange, scenes, title, voice, clips]);

  function toggleEnabled(next: boolean) {
    setEnabled(next);
    setError("");
    if (!next) {
      setText(""); setTitle(""); setScenes(null); setFallback(false);
      setVoice(null); setVoiceProgress(null); setClips({}); setClipProgress({});
    }
  }

  function changeText(value: string) {
    setText(value);
    // The creator's words changed, so old scenes and uploads no longer match.
    setScenes(null);
    setTitle("");
    setFallback(false);
    setVoice(null);
    setVoiceProgress(null);
    setClips({});
    setClipProgress({});
    setError("");
  }

  async function split() {
    const value = text.trim();
    if (!value) { setError("Write your script first."); return; }
    setSplitting(true); setError("");
    try {
      const result = await api<SplitScriptResult>("/scripts/split", {
        method: "POST",
        body: JSON.stringify({ text: value, language, duration }),
      });
      setTitle(result.title || value.split(/\r?\n/)[0].slice(0, 200));
      setScenes(result.scenes);
      setFallback(result.fallback);
      setClips({});
      setClipProgress({});
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setSplitting(false);
    }
  }

  function changeKeyword(index: number, value: string) {
    setScenes(current => current ? current.map((scene, position) => position === index ? { ...scene, visual_keyword: value } : scene) : current);
  }

  function changeKeepAudio(scene: number, keepAudio: boolean) {
    setClips(current => current[scene] ? { ...current, [scene]: { ...current[scene], keepAudio } } : current);
  }

  async function chooseClip(scene: number, file: File | undefined) {
    if (!file) return;
    setError("");
    setClipProgress(current => ({ ...current, [scene]: 0 }));
    try {
      const record = await uploadFile("clip", file, percent => setClipProgress(current => ({ ...current, [scene]: percent })));
      setClips(current => ({ ...current, [scene]: { uploadId: record.id, filename: record.filename, keepAudio: current[scene]?.keepAudio ?? false } }));
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setClipProgress(current => { const next = { ...current }; delete next[scene]; return next; });
    }
  }

  async function removeClip(scene: number) {
    const clip = clips[scene];
    if (!clip) return;
    setError("");
    try { await deleteUpload(clip.uploadId); }
    catch (reason) { setError(messageOf(reason)); return; }
    setClips(current => { const next = { ...current }; delete next[scene]; return next; });
  }

  async function chooseVoice(file: File | undefined) {
    if (!file) return;
    setError("");
    setVoiceProgress(0);
    try {
      const record = await uploadFile("voice", file, setVoiceProgress);
      setVoice({ uploadId: record.id, filename: record.filename });
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setVoiceProgress(null);
    }
  }

  async function removeVoice() {
    if (!voice) return;
    setError("");
    try { await deleteUpload(voice.uploadId); }
    catch (reason) { setError(messageOf(reason)); return; }
    setVoice(null);
  }

  return <details className="field own-media">
    <summary>Your own media</summary>
    <p className="field-hint">Write your own script, add your voice recording, and give any scene your own clip. Anything you leave out is generated as usual.</p>
    <label className="switch-row" htmlFor="own-script-enabled">
      <input id="own-script-enabled" type="checkbox" role="switch" checked={enabled} onChange={event => toggleEnabled(event.target.checked)} />
      <span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span>
      <span className="switch-text"><strong>Write your own script</strong><small>{enabled ? "Your narration is used word for word." : "Keep the studio's generated script."}</small></span>
    </label>
    {enabled && <>
      <div className="field">
        <label htmlFor="own-script">Your script</label>
        <textarea id="own-script" rows={6} value={text} placeholder="Paste or write your narration here." onChange={event => changeText(event.target.value)} />
        <div className="field-meta"><span className="field-hint">Up to 8,000 characters. Editing the text clears the scenes below.</span><span>{Array.from(text.trim()).length}/8000</span></div>
      </div>
      <button type="button" className="secondary" onClick={split} disabled={splitting || !text.trim()}>{splitting ? "Splitting…" : "Split into scenes"}</button>
      {error && <p className="error-text" role="alert">{error}</p>}
      {fallback && <p className="field-hint" role="status">Scenes were grouped into sentence blocks without AI.</p>}
      {scenes && <>
        <div className="field">
          <label htmlFor="own-title">Video title</label>
          <input id="own-title" value={title} maxLength={200} onChange={event => setTitle(event.target.value)} />
        </div>
        <div className="own-scene-list">
          {scenes.map((scene, index) => {
            const number = index + 1;
            const clip = clips[number];
            const progress = clipProgress[number];
            return <div className="field own-scene" key={number}>
              <strong>Scene {number}</strong>
              <p className="field-hint">{scene.narration}</p>
              <label htmlFor={`own-keyword-${number}`}>Scene {number} visual keyword</label>
              <input id={`own-keyword-${number}`} value={scene.visual_keyword} maxLength={60} onChange={event => changeKeyword(index, event.target.value)} />
              {clip ? <div className="field-row">
                <span className="field-hint">{clip.filename}</span>
                <button type="button" className="text-link" onClick={() => removeClip(number)}>Remove clip from scene {number}</button>
              </div> : <div className="field-row">
                <div className="field">
                  <label htmlFor={`own-clip-${number}`}>Add your clip for scene {number}</label>
                  <input id={`own-clip-${number}`} type="file" accept=".mp4,.mov,.webm" onChange={event => chooseClip(number, event.target.files?.[0])} />
                </div>
                {progress !== undefined && <p className="field-hint" role="status">Uploading clip for scene {number}… {progress}%</p>}
              </div>}
              <label className="switch-row" htmlFor={`own-keep-${number}`}>
                <input id={`own-keep-${number}`} type="checkbox" checked={clip?.keepAudio ?? false} disabled={!clip} onChange={event => changeKeepAudio(number, event.target.checked)} />
                <span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span>
                <span className="switch-text"><strong>Keep clip sound for scene {number}</strong><small>Plays under the narration at a lower level.</small></span>
              </label>
            </div>;
          })}
        </div>
        <div className="field">
          {voice ? <div className="field-row">
            <span className="field-hint">{voice.filename}</span>
            <button type="button" className="text-link" onClick={removeVoice}>Remove voice recording</button>
          </div> : <>
            <label htmlFor="own-voice-file">Use my voice recording</label>
            <input id="own-voice-file" type="file" accept=".mp3,.wav,.m4a" disabled={!scenes} onChange={event => chooseVoice(event.target.files?.[0])} />
            {voiceProgress !== null && <p className="field-hint" role="status">Uploading voice recording… {voiceProgress}%</p>}
            <p className="field-hint">MP3, WAV or M4A. The recording becomes the narration and sets the video length.</p>
          </>}
        </div>
      </>}
    </>}
  </details>;
}
