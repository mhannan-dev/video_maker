"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, FieldErrors, subtitleUrl, videoUrl } from "@/lib/api";
import { STEPS, type DraftScriptResult, type Job, type QaReport, type JobStatus, type Source, type StudioOptions, type StatusItem, type StockSearchMode, type EffectsMode, type VisualGenerationMode, type TTSProvider, type LanguageCode, type VideoFormat, type VideoResolution, type FrameRate, type CaptionStyle, type CaptionPosition, type CaptionSize, type CaptionTextColor, type CaptionHighlightColor, type CaptionDefaults, type ScriptHint } from "@/lib/types";
import { Icon } from "./shell";
import { AudioLibraryImport, type AudioTrack } from "./audio-library";
import { CutawayCredit } from "./cutaway-credit";
import { QualityChecks } from "./quality-checks";
import { SourceRanking } from "./source-ranking";
import { TOPIC_EXAMPLES, type TopicExample } from "@/lib/topic-examples";
import { canvasFormats, canvasRatio } from "@/lib/canvas";
import { SidebarPlayer } from "./sidebar-player";
import { CopyCredits } from "./copy-credits";
import { OwnMedia, EMPTY_OWN_MEDIA, type OwnMediaValue } from "./own-media";
import { ScriptReview, cleanDraft, draftProblem } from "./script-review";
import { STUDIO_PRESETS, nearestDuration, type StudioPreset } from "@/lib/presets";
import type { CreatorScript } from "@/lib/types";

export const stepLabels: Record<string, string> = { script: "Script", broll: "B-roll footage", voiceover: "Voiceover", subtitles: "Subtitles", render: "Final render" };
const statusLabels: Record<JobStatus, string> = { queued: "Queued", running: "In progress", succeeded: "Completed", failed: "Failed", cancelled: "Cancelled", interrupted: "Interrupted" };
const MAX_TOPIC_LENGTH = 5000;
const topicLimitFor = (duration: number) => Math.min(MAX_TOPIC_LENGTH, Math.floor(duration * 40));
const jobDate = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const formatJobDate = (value: string) => { const date = new Date(value); return Number.isNaN(date.getTime()) ? "" : jobDate.format(date); };
const captionFallback: CaptionDefaults = { style: "outline", position: "bottom", size: "medium", text_color: "white", highlight_color: "yellow", words: 6, burn: true };
const capitalise = (value: string) => value.charAt(0).toUpperCase() + value.slice(1);
const languageName = (value?: string) => value?.toLowerCase().startsWith("bn") || value?.toLowerCase() === "bangla" || value?.toLowerCase() === "bengali" || value === "বাংলা" ? "Bangla" : "English";
/** Error keys the new-video form renders next to a control; anything else goes to the form message. */
const SHOWN_ERRORS = new Set(["bgm","draft","burn_subtitles","duration","effects_mode","form","frame_rate","stock_search_mode","subtitle_color","subtitle_highlight_color","subtitle_position","subtitle_size","subtitle_style","subtitle_words","subtitles_enabled","topic","tts_provider","voice"]);

function captionSummary(options: Job["options"]) {
  if (!options.subtitles_enabled) return "Subtitles: off";
  const style = options.subtitle_style || "outline";
  const position = options.subtitle_position || "bottom";
  const size = options.subtitle_size || "medium";
  const colour = options.subtitle_color || "white";
  const words = options.subtitle_words || 6;
  const delivery = options.burn_subtitles === false ? "file only" : "burned in";
  return `Subtitles: ${capitalise(style)}, ${position}, ${size}, ${colour}, ${words} words, ${delivery}`;
}
export function Badge({ status }: { status: JobStatus }) { return <span className={`pill ${status}`}>{statusLabels[status]}</span>; }
export function Intro({ eyebrow, title, description, children }: { eyebrow: string; title: string; description: string; children?: React.ReactNode }) {
  return <div className="page-intro"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{children || <div className="intro-mark"><Icon name="spark" size={23} /></div>}</div>;
}
export function SetupWarning({ items, voiceoverEnabled = true, subtitlesEnabled = false, provider = "edge", allowVoiceoverFallback = false }: { items: StatusItem[]; voiceoverEnabled?: boolean; subtitlesEnabled?: boolean; provider?: TTSProvider; allowVoiceoverFallback?: boolean }) {
  const missing = items.filter(item => {
    if (item.ok) return false;
    if (!item.required_for?.length) return item.required;
    return item.required_for.some(feature =>
      (feature === "voiceover" && voiceoverEnabled && provider === "elevenlabs" && !allowVoiceoverFallback) ||
      (feature === "subtitles" && subtitlesEnabled));
  });
  return missing.length ? <div className="warning" role="alert"><strong>A quick setup before your first video.</strong><ul>{missing.map(item => <li key={item.name}>{item.hint}</li>)}</ul><Link href="/setup">View setup checklist →</Link></div> : null;
}
export function NewVideoForm({ options, status, onCreated, latestJob = null }: { options: StudioOptions; status: StatusItem[]; onCreated: (job: Job) => void; latestJob?: Job | null }) {
  const providers = options.tts_providers;
  const defaultProvider = options.defaults.tts_provider || "edge";
  const [provider, setProvider] = useState<TTSProvider>(defaultProvider);
  const [language, setLanguage] = useState<LanguageCode>(options.default_language);
  const [chooseProvider, setChooseProvider] = useState(false);
  const [voiceoverEnabled, setVoiceoverEnabled] = useState(options.defaults.voiceover_enabled ?? true);
  const selected = providers.find(item => item.id === provider) || providers[0];
  const visibleVoices = selected.voices.filter(item => item.languages === null || item.languages.includes(language) || item.languages.includes("multilingual"));
  const elevenlabsModelId = options.elevenlabs_model_defaults[language];
  const elevenlabsModel = options.elevenlabs_models.find(item => item.model_id === elevenlabsModelId);
  const elevenlabsModelUnsupported = provider === "elevenlabs" && voiceoverEnabled && !!elevenlabsModel &&
    (elevenlabsModel.can_do_text_to_speech === false || (elevenlabsModel.languages !== null && !elevenlabsModel.languages.includes(language)));
  const localFallbackReady = options.tts_fallbacks?.some(item => item.ready) ?? false;
  const [stockSearchMode, setStockSearchMode] = useState<StockSearchMode>(options.defaults.stock_search_mode ?? "standard");
  const [visualGenerationMode, setVisualGenerationMode] = useState<VisualGenerationMode>(options.visual_generation?.default ?? "off");
  const searchUnavailable = stockSearchMode === "intelligent" && !options.fake_mode && !options.stock_search?.available;
  const [topic, setTopic] = useState("");
  const trimmedTopic = topic.trim();
  const topicLength = Array.from(trimmedTopic).length;
  const [duration, setDuration] = useState(15);
  const maxTopicLength = topicLimitFor(duration);
  const [ownMedia, setOwnMedia] = useState<OwnMediaValue>(EMPTY_OWN_MEDIA);
  const ownScript = ownMedia.script;
  const hasOwnScript = !!ownScript;
  const recordingInUse = hasOwnScript && !!ownMedia.voiceUploadId;
  const narrationEnabled = recordingInUse || voiceoverEnabled;
  const [format, setFormat] = useState<VideoFormat>(options.defaults.format);
  const [resolution, setResolution] = useState<VideoResolution>(options.defaults.resolution);
  const [effectsMode, setEffectsMode] = useState<EffectsMode>("subtle");
  const [frameRate, setFrameRate] = useState<FrameRate>(options.defaults.frame_rate);
  const [voice, setVoice] = useState(options.defaults.voice);
  const [bgm, setBgm] = useState(options.defaults.bgm);
  const [importedTracks, setImportedTracks] = useState<AudioTrack[]>(options.bgm_metadata || []);
  const musicFiles = Array.from(new Set([...options.bgm_files, ...importedTracks.map(track => track.filename)]));
  const selectedMusic = importedTracks.find(track => track.filename === bgm);
  const [subtitlesEnabled, setSubtitlesEnabled] = useState(false);
  const captionOptions = options.captions;
  const captionDefaults = captionOptions?.defaults ?? captionFallback;
  const captionStyles = captionOptions?.styles ?? [
    { value: "outline" as CaptionStyle, label: "Outline" },
    { value: "box" as CaptionStyle, label: "Box" },
    { value: "highlight" as CaptionStyle, label: "Highlight" },
  ];
  const captionPositions = captionOptions?.positions ?? [
    { value: "bottom" as CaptionPosition, label: "Bottom" },
    { value: "middle" as CaptionPosition, label: "Middle" },
    { value: "top" as CaptionPosition, label: "Top" },
  ];
  const captionSizes = captionOptions?.sizes ?? [
    { value: "small" as CaptionSize, label: "Small" },
    { value: "medium" as CaptionSize, label: "Medium" },
    { value: "large" as CaptionSize, label: "Large" },
  ];
  const captionTextColors = captionOptions?.text_colors ?? [
    { value: "white" as CaptionTextColor, label: "White" },
    { value: "yellow" as CaptionTextColor, label: "Yellow" },
  ];
  const captionHighlightColors = captionOptions?.highlight_colors ?? [
    { value: "yellow" as CaptionHighlightColor, label: "Yellow" },
    { value: "green" as CaptionHighlightColor, label: "Green" },
    { value: "cyan" as CaptionHighlightColor, label: "Cyan" },
  ];
  const captionWordMin = captionOptions?.words_range.min ?? 1;
  const captionWordMax = captionOptions?.words_range.max ?? 8;
  const captionWords = Array.from({ length: captionWordMax - captionWordMin + 1 }, (_, index) => captionWordMin + index);
  const [subtitleStyle, setSubtitleStyle] = useState<CaptionStyle>(captionDefaults.style);
  const [subtitlePosition, setSubtitlePosition] = useState<CaptionPosition>(captionDefaults.position);
  const [subtitleSize, setSubtitleSize] = useState<CaptionSize>(captionDefaults.size);
  const [subtitleColor, setSubtitleColor] = useState<CaptionTextColor>(captionDefaults.text_color);
  const [subtitleHighlightColor, setSubtitleHighlightColor] = useState<CaptionHighlightColor>(captionDefaults.highlight_color);
  const [subtitleWords, setSubtitleWords] = useState(captionDefaults.words);
  const [burnSubtitles, setBurnSubtitles] = useState(captionDefaults.burn);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [presetId, setPresetId] = useState<string | null>(null);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [draft, setDraft] = useState<CreatorScript | null>(null);
  const [draftHints, setDraftHints] = useState<ScriptHint[]>([]);
  const [drafting, setDrafting] = useState(false);
  const reviewing = !hasOwnScript && !!draft;
  // Keep the advanced section open whenever it holds a problem the creator must see.
  const advancedProblem = searchUnavailable || !!errors.stock_search_mode || !!errors.frame_rate;
  function applyPreset(preset: StudioPreset) {
    setPresetId(preset.id);
    if (canvasFormats(options.format_presets).some(item => item.value === preset.format)) setFormat(preset.format);
    const length = nearestDuration(preset.duration, options.duration_presets);
    if (length !== null && !reviewing) setDuration(length);
    setEffectsMode(preset.effects);
    setSubtitlesEnabled(preset.subtitles);
    if (captionStyles.some(item => item.value === preset.captionStyle)) setSubtitleStyle(preset.captionStyle);
  }
  function changeTopic(value: string) {
    setTopic(value);
    // The draft was written for the old topic.
    if (draft) { setDraft(null); setDraftHints([]); }
  }
  async function draftScript() {
    if (!trimmedTopic) { setErrors({ topic: "Tell us what your video is about." }); return; }
    if (topicLength > maxTopicLength) { setErrors({ topic: `Keep your topic within ${maxTopicLength} characters.` }); return; }
    setErrors({}); setDrafting(true);
    try {
      const result = await api<DraftScriptResult>("/scripts/draft", { method: "POST", body: JSON.stringify({ topic: trimmedTopic, duration, language }) });
      setDraft({ title: result.title, scenes: result.scenes });
      setDraftHints(result.hints ?? []);
    } catch (error) {
      if (error instanceof FieldErrors) setErrors({ draft: Object.values(error.fields).join(" ") });
      else setErrors({ draft: error instanceof Error ? error.message : "The script could not be drafted." });
    } finally { setDrafting(false); }
  }
  function applyExample(example: TopicExample) {
    changeTopic(example.text);
    if (options.duration_presets.includes(example.duration)) setDuration(example.duration);
    setErrors(current => { const rest = { ...current }; delete rest.topic; return rest; });
  }
  function toggleProvider(on: boolean) {
    setChooseProvider(on);
    if (!on) {
      // Off means "use the studio default": reset provider and its default voice.
      setProvider(defaultProvider);
      const defaults = providers.find(item => item.id === defaultProvider);
      setVoice(defaults?.default_voices[language] ?? defaults?.default_voice ?? options.defaults.voice);
    }
  }
  function changeLanguage(value: LanguageCode) {
    setLanguage(value);
    const current = providers.find(item => item.id === provider);
    setVoice(current?.default_voices[value] ?? current?.default_voice ?? options.defaults.voice);
  }
  function toggleVoiceover(enabled: boolean) {
    setVoiceoverEnabled(enabled);
    if (!enabled) setSubtitlesEnabled(false);
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!hasOwnScript && !trimmedTopic) { setErrors({ topic: "Tell us what your video is about." }); return; }
    if (!hasOwnScript && topicLength > maxTopicLength) { setErrors({ topic: `Keep your topic within ${maxTopicLength} characters.` }); return; }
    if (searchUnavailable) { setErrors({stock_search_mode:"Prepare intelligent stock search in Setup first."}); return; }
    if (hasOwnScript && ownMedia.uploading) { setErrors({ form: "Wait for your uploads to finish." }); return; }
    if (hasOwnScript && ownMedia.problem) { setErrors({ form: ownMedia.problem }); return; }
    const reviewProblem = reviewing && draft ? draftProblem(draft) : null;
    if (reviewProblem) { setErrors({ draft: reviewProblem }); return; }
    setErrors({}); setBusy(true);
    const captionFields = subtitlesEnabled && narrationEnabled ? {
      ...(subtitleStyle !== captionDefaults.style ? { subtitle_style: subtitleStyle } : {}),
      ...(subtitlePosition !== captionDefaults.position ? { subtitle_position: subtitlePosition } : {}),
      ...(subtitleSize !== captionDefaults.size ? { subtitle_size: subtitleSize } : {}),
      ...(subtitleColor !== captionDefaults.text_color ? { subtitle_color: subtitleColor } : {}),
      ...(subtitleStyle === "highlight" && subtitleHighlightColor !== captionDefaults.highlight_color ? { subtitle_highlight_color: subtitleHighlightColor } : {}),
      ...(subtitleWords !== captionDefaults.words ? { subtitle_words: subtitleWords } : {}),
      ...(burnSubtitles !== captionDefaults.burn ? { burn_subtitles: burnSubtitles } : {}),
    } : {};
    const sceneClips = hasOwnScript ? Object.entries(ownMedia.clips)
      .map(([scene, clip]) => ({ scene: Number(scene), upload_id: clip.uploadId, keep_audio: clip.keepAudio }))
      .sort((left, right) => left.scene - right.scene) : [];
    const reviewedFields = reviewing && draft ? { script: cleanDraft(draft) } : {};
    const ownFields = ownScript ? {
      script: ownScript,
      ...(ownMedia.voiceUploadId ? { voice_upload_id: ownMedia.voiceUploadId } : {}),
      ...(sceneClips.length ? { scene_clips: sceneClips } : {}),
    } : {};
    const body = {
      ...(hasOwnScript || reviewing ? {} : { topic: trimmedTopic }),
      duration, format, resolution, frame_rate: frameRate, effects_mode: effectsMode, bgm, stock_search_mode: stockSearchMode, visual_generation_mode: visualGenerationMode,
      voiceover_enabled: narrationEnabled, subtitles_enabled: narrationEnabled && subtitlesEnabled,
      language, ...(voiceoverEnabled && !recordingInUse ? { voice, tts_provider: provider } : {}),
      ...captionFields, ...reviewedFields, ...ownFields,
    };
    try { const job = await api<Job>("/jobs", { method: "POST", body: JSON.stringify(body) }); onCreated(job); }
    catch (error) {
      if (error instanceof FieldErrors) {
        // Errors for fields this form has no slot for (own script, clips, recording) are shown at the bottom.
        const unshown = Object.entries(error.fields).filter(([key]) => !SHOWN_ERRORS.has(key) || (key === "topic" && hasOwnScript) || key === "draft");
        setErrors(unshown.length ? { ...error.fields, form: unshown.map(([, message]) => message).join(" ") } : error.fields);
      } else setErrors({ form: error instanceof Error ? error.message : "Couldn't create the video." });
    }
    finally { setBusy(false); }
  }
  return <>
    {!options.fake_mode && <SetupWarning items={status} voiceoverEnabled={voiceoverEnabled && !recordingInUse} subtitlesEnabled={narrationEnabled && subtitlesEnabled} provider={provider} allowVoiceoverFallback={localFallbackReady} />}
    {options.fake_mode && <div className="demo-note"><span className="status-dot" />Demo mode · Explore the full workflow with an offline sample. No API calls.</div>}
    <div className="creation-grid"><form className="panel create-panel" onSubmit={submit} noValidate>
      <div className="panel-heading"><div><h2>Make something worth watching</h2><p>You bring the idea. Your studio takes it from here.</p></div><span className="mini-number">01</span></div>
      <div className="form-body">
        <div className="field"><label htmlFor="video-language">Video language</label><select id="video-language" value={language} onChange={event => changeLanguage(event.target.value as LanguageCode)}>{options.languages.map(item => <option value={item.code} key={item.code}>{item.name}</option>)}</select><p className="field-hint">Language is used for the script, narration and subtitles.</p></div>
        <div className="field"><p className="field-title" id="preset-label"><strong>Start from a preset</strong></p><div className="preset-options" role="group" aria-labelledby="preset-label">{STUDIO_PRESETS.map(preset => <button key={preset.id} type="button" className={`example-chip preset-chip${presetId === preset.id ? " chosen" : ""}`} aria-pressed={presetId === preset.id} title={preset.hint} onClick={() => applyPreset(preset)}>{preset.label}</button>)}</div><p className="field-hint">{STUDIO_PRESETS.find(preset => preset.id === presetId)?.hint ?? "Sets canvas, length, effects and captions. You can still change each one."}</p></div>
        <OwnMedia language={language} duration={duration} onChange={setOwnMedia} />
        {!hasOwnScript && <div className="field"><label htmlFor="topic">What&apos;s your video about? <span className="required-dot">*</span></label><textarea id="topic" placeholder="e.g. Why do we dream?" value={topic} onChange={event => changeTopic(event.target.value)} aria-invalid={!!errors.topic} aria-describedby="topic-help topic-error" rows={3} /><div className="field-meta"><span id="topic-help">Say what to cover, who it&apos;s for, and how to end.</span><span className={topicLength > maxTopicLength ? "error-text" : ""}>{topicLength}/{maxTopicLength}</span></div>{errors.topic && <p id="topic-error" className="error-text" role="alert">{errors.topic}</p>}<div className="topic-examples" role="group" aria-label="Example topics"><span>Try an example:</span>{TOPIC_EXAMPLES.map(example => <button key={example.label} type="button" className="example-chip" title={example.text} onClick={() => applyExample(example)}>{example.label}<small>{example.duration}s</small></button>)}</div></div>}
        {!hasOwnScript && (reviewing && draft ? <ScriptReview draft={draft} duration={duration} language={language} initialHints={draftHints} onChange={setDraft} onDiscard={() => { setDraft(null); setDraftHints([]); setErrors(current => { const rest = { ...current }; delete rest.draft; return rest; }); }} /> : <div className="field"><button type="button" className="secondary" onClick={draftScript} disabled={drafting || !trimmedTopic}>{drafting ? "Writing your script…" : "Review script first"}</button><p className="field-hint">See and edit the scenes before anything is rendered. Optional: Create video also writes the script for you.</p></div>)}
        {errors.draft && <p className="error-text" role="alert">{errors.draft}</p>}
        {hasOwnScript || reviewing ? <div className="field"><p className="field-title"><strong>Video length</strong></p><p className="field-hint">Set by your {recordingInUse ? "recording" : "script"}.</p></div> : <fieldset className="field"><legend>How long should the video be?</legend><div className="duration-options">{options.duration_presets.map(value => <label key={value} className={duration === value ? "chosen" : ""}><input type="radio" name="duration" value={value} checked={duration === value} onChange={() => setDuration(value)} />{value}<span>sec</span></label>)}</div>{errors.duration && <p className="error-text">{errors.duration}</p>}</fieldset>}
        <fieldset className="field"><legend>Choose your canvas</legend><div className="format-options">{canvasFormats(options.format_presets).map(({value, label, ratio, hint}) => <label key={value} className={format === value ? "chosen" : ""}><input type="radio" name="format" value={value} checked={format === value} onChange={() => setFormat(value)} /><span className={`format-icon ${value}`} /><div><strong>{label}</strong><small>{ratio} · {hint}</small></div><span className="radio-dot" /></label>)}</div></fieldset>
        <div className="field"><label htmlFor="effects-mode">Video effects</label><select id="effects-mode" value={effectsMode} onChange={event => setEffectsMode(event.target.value as EffectsMode)}>{(options.effects_presets || [{value:"off",label:"Off"},{value:"subtle",label:"Subtle"}]).map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select><p className="field-hint">{effectsMode === "subtle" ? "Gentle zoom and pan, fades, animated key text and related cutaways when available. Takes longer to render." : "Keep the original framing and simple scene cuts."}</p>{errors.effects_mode && <p className="error-text" role="alert">{errors.effects_mode}</p>}</div>
        <label className="switch-row" htmlFor="voiceover">
          <input id="voiceover" type="checkbox" role="switch" checked={voiceoverEnabled} onChange={event => toggleVoiceover(event.target.checked)} />
          <span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span>
          <span className="switch-text"><strong>Voiceover</strong><small>{voiceoverEnabled ? "Add spoken narration to your video." : "Create this video without spoken narration."}</small></span>
        </label>
        {voiceoverEnabled && <>
          <label className="switch-row" htmlFor="choose-provider">
            <input id="choose-provider" type="checkbox" role="switch" checked={chooseProvider} onChange={event => toggleProvider(event.target.checked)} />
            <span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span>
            <span className="switch-text"><strong>Choose voice provider</strong><small>{chooseProvider ? "Pick the text-to-speech service for this video." : `Using the default: ${providers.find(item => item.id === defaultProvider)?.label ?? defaultProvider}.`}</small></span>
          </label>
          <div className="field-row">{chooseProvider && <div className="field"><label htmlFor="provider">Voice provider</label><select id="provider" value={provider} onChange={event => { const id = event.target.value as TTSProvider; setProvider(id); const next = providers.find(item => item.id === id)!; setVoice(next.default_voices[language] ?? next.default_voice); }}>{providers.map(item => <option value={item.id} key={item.id}>{item.label}</option>)}</select>{errors.tts_provider && <p className="error-text">{errors.tts_provider}</p>}</div>}<div className="field"><label htmlFor="voice">Narration voice</label><select id="voice" value={voice} onChange={event => setVoice(event.target.value)}>{visibleVoices.map(item => <option key={item.voice_id} value={item.voice_id}>{item.label} · {item.locale || (item.languages?.includes("multilingual") ? "Multilingual" : "Language unknown")}</option>)}</select>{errors.voice && <p className="error-text">{errors.voice}</p>}</div></div>
          {elevenlabsModelUnsupported && <p className="warning" role="alert">ElevenLabs model {elevenlabsModelId} does not support {language === "bn" ? "Bangla" : "English"}. Change the model in server settings before submitting.</p>}
        {!options.fake_mode && !!options.tts_fallbacks?.length && <p className="field-hint" data-testid="tts-fallback-hint">If the selected provider fails, local fallback: {options.tts_fallbacks.map(item => `${item.label} — ${item.hint}`).join("; ")}.</p>}
          {!selected.configured && !options.fake_mode && !status.some(item => item.name === "ElevenLabs") && <p className="warning" role="alert">Add ELEVENLABS_API_KEY to .env to use ElevenLabs, then refresh this page.</p>}
        </>}
        <div className="field"><label htmlFor="bgm">Background music <span className="optional">OPTIONAL</span></label><select id="bgm" value={bgm} onChange={event => setBgm(event.target.value)} aria-invalid={!!errors.bgm}><option value="random">Surprise me · Random track</option><option value="none">{voiceoverEnabled ? "No music · Voiceover only" : "No music · Silent video"}</option>{musicFiles.map(file => <option value={file} key={file}>{importedTracks.find(track => track.filename === file)?.title || file}</option>)}</select>{errors.bgm && <p className="error-text" role="alert">{errors.bgm}</p>}<p className="field-hint">{voiceoverEnabled ? "Music automatically softens while your narrator speaks." : "Music plays on its own; choose No music for a silent video."}</p>{selectedMusic?.attribution && <div><label htmlFor="selected-attribution">Copy this attribution into your video description</label><textarea id="selected-attribution" readOnly value={selectedMusic.attribution} rows={3} /></div>}<AudioLibraryImport onImported={track => { setImportedTracks(items => [...items, track]); setBgm(track.filename); }} /></div>
        <fieldset className="field caption-fieldset"><legend>Subtitles</legend>
          <label className="switch-row" htmlFor="subtitles">
            <input id="subtitles" type="checkbox" role="switch" checked={subtitlesEnabled && narrationEnabled} disabled={!narrationEnabled} onChange={event => setSubtitlesEnabled(event.target.checked)} />
            <span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span>
            <span className="switch-text"><strong>Subtitles</strong><small>{narrationEnabled ? (subtitlesEnabled ? "Create captions and choose how they look." : "Skip transcription and create a video without captions.") : "Subtitles require voiceover."}</small></span>
          </label>
          {narrationEnabled && subtitlesEnabled && <div className="caption-controls">
            <div className="field-row">
              <div className="field"><label htmlFor="caption-style">Caption style</label><select id="caption-style" value={subtitleStyle} onChange={event => setSubtitleStyle(event.target.value as CaptionStyle)}>{captionStyles.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select>{errors.subtitle_style && <p className="error-text" role="alert">{errors.subtitle_style}</p>}</div>
              <div className="field"><label htmlFor="caption-position">Caption position</label><select id="caption-position" value={subtitlePosition} onChange={event => setSubtitlePosition(event.target.value as CaptionPosition)}>{captionPositions.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select>{errors.subtitle_position && <p className="error-text" role="alert">{errors.subtitle_position}</p>}</div>
            </div>
            <div className="field-row">
              <div className="field"><label htmlFor="caption-size">Caption size</label><select id="caption-size" value={subtitleSize} onChange={event => setSubtitleSize(event.target.value as CaptionSize)}>{captionSizes.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select>{errors.subtitle_size && <p className="error-text" role="alert">{errors.subtitle_size}</p>}</div>
              <div className="field"><label htmlFor="caption-color">Text colour</label><select id="caption-color" value={subtitleColor} onChange={event => setSubtitleColor(event.target.value as CaptionTextColor)}>{captionTextColors.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select>{errors.subtitle_color && <p className="error-text" role="alert">{errors.subtitle_color}</p>}</div>
            </div>
            {subtitleStyle === "highlight" && <div className="field"><label htmlFor="caption-highlight-color">Highlight colour</label><select id="caption-highlight-color" value={subtitleHighlightColor} onChange={event => setSubtitleHighlightColor(event.target.value as CaptionHighlightColor)}>{captionHighlightColors.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select><p className="field-hint">Colour of the word being spoken.</p>{errors.subtitle_highlight_color && <p className="error-text" role="alert">{errors.subtitle_highlight_color}</p>}</div>}
            <div className="caption-bottom-row">
              <div className="field"><label htmlFor="caption-words">Words per caption</label><select id="caption-words" value={subtitleWords} onChange={event => setSubtitleWords(Number(event.target.value))}>{captionWords.map(value => <option key={value} value={value}>{value}</option>)}</select>{errors.subtitle_words && <p className="error-text" role="alert">{errors.subtitle_words}</p>}</div>
              <div className="field caption-burn-field"><label className="switch-row" htmlFor="burn-subtitles"><input id="burn-subtitles" type="checkbox" role="switch" checked={burnSubtitles} onChange={event => setBurnSubtitles(event.target.checked)} /><span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span><span className="switch-text"><strong>Burn into video</strong><small>{burnSubtitles ? "Captions are baked into the MP4." : "Deliver an SRT file without burning captions."}</small></span></label>{errors.burn_subtitles && <p className="error-text" role="alert">{errors.burn_subtitles}</p>}</div>
            </div>
          </div>}
          {errors.subtitles_enabled && <p className="error-text" role="alert">{errors.subtitles_enabled}</p>}
        </fieldset>
        <details className="field advanced-settings" open={advancedOpen || advancedProblem} onToggle={event => setAdvancedOpen((event.currentTarget as HTMLDetailsElement).open)}>
          <summary>Advanced settings</summary>
          <p className="field-hint">Resolution, frame rate and how footage is found. The defaults suit most videos.</p>
        <div className="field"><label htmlFor="resolution">Video resolution</label><select id="resolution" value={resolution} onChange={event => setResolution(event.target.value as VideoResolution)}>{options.resolution_presets.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select><p className="field-hint">Higher resolution takes longer to render and creates a larger file.</p></div>
        <div className="field"><label htmlFor="frame-rate">Frame rate</label><select id="frame-rate" value={frameRate} onChange={event => setFrameRate(Number(event.target.value) as FrameRate)}>{options.frame_rate_presets.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select><p className="field-hint">Higher frame rates take longer to render and make larger files. Stock footage is usually 24–30 fps.</p>{errors.frame_rate && <p className="error-text" role="alert">{errors.frame_rate}</p>}</div>
        <div className="field"><label htmlFor="stock-search-mode">Stock video search</label><select id="stock-search-mode" value={stockSearchMode} onChange={event=>setStockSearchMode(event.target.value as StockSearchMode)}><option value="standard">Standard search</option><option value="intelligent">Intelligent search - DeepSeek + semantic ranking</option></select><p className="field-hint">{stockSearchMode === "intelligent" ? "Ranks clips across providers using scene context. Quality and continuity use metadata." : "Finds clips using the scene's visual keywords."}</p>{searchUnavailable && <p className="warning" role="alert">Intelligent search needs setup. <Link href="/setup">Open setup checklist</Link></p>}{errors.stock_search_mode && <p className="error-text" role="alert">{errors.stock_search_mode}</p>}</div>
        <div className="field"><label htmlFor="visual-generation-mode">Unmatched scene visuals</label><select id="visual-generation-mode" value={visualGenerationMode} onChange={event => setVisualGenerationMode(event.target.value as VisualGenerationMode)}><option value="off">Stock footage, photos and text cards</option><option value="image">Generate an AI image when stock is unavailable</option><option value="video">Generate an AI video when stock is unavailable</option></select><p className="field-hint">AI generation is opt-in, runs only after stock search, and may incur charges from the configured provider. Up to {options.visual_generation?.max_scenes ?? 3} scenes can be generated per video.{visualGenerationMode !== "off" && options.visual_generation?.configured ? ` Model: ${visualGenerationMode === "image" ? options.visual_generation.image_model : options.visual_generation.video_model}.` : ""}</p>{!options.visual_generation?.configured && visualGenerationMode !== "off" && <p className="warning" role="status">Replicate is not configured. Unmatched scenes will use the normal text-card fallback. Set up the provider on the server to enable AI generation.</p>}</div>
        </details>
        {errors.form && <p className="error-text" role="alert">{errors.form}</p>}
      </div><div className="form-footer"><span><Icon name="info" size={14} />Your finished video stays local.</span><button className="primary" type="submit" disabled={busy || searchUnavailable || (hasOwnScript && ownMedia.uploading) || (elevenlabsModelUnsupported && !recordingInUse) || (!recordingInUse && voiceoverEnabled && !selected.configured && !localFallbackReady && !options.fake_mode)}>{busy ? "Creating your project…" : "Create video"}<Icon name="arrow" size={16} /></button></div>
    </form><aside className="creative-aside">{latestJob && <><div className="preview-caption"><span className="eyebrow">YOUR LATEST VIDEO</span><span className="small muted">Ready to watch</span></div><SidebarPlayer job={latestJob} /></>}<div className={`preview-caption${latestJob ? " after-player" : ""}`}><span className="eyebrow">FROM IDEA TO FRAME</span><span className="small muted">A little inspiration</span></div><div className={`idea-poster ${format}`} aria-hidden="true"><div className="poster-orbit one" /><div className="poster-orbit two" /><div className="poster-top"><span>AI VIDEO MAKER</span><span>{canvasRatio(format)}</span></div><div className="poster-title">{topic.trim() || "Small ideas.\nBig perspectives."}</div><div className="poster-bottom"><span>YOUR NEXT STORY</span><Icon name="play" size={17} /></div>{subtitlesEnabled && <div className={`poster-caption ${subtitleStyle} ${subtitlePosition} ${subtitleSize} text-${subtitleColor}${subtitleStyle === "highlight" ? ` highlight-${subtitleHighlightColor}` : ""}`}>{subtitleStyle === "highlight" ? <>Speak with <span className="caption-active">confidence</span></> : "Speak with confidence"}</div>}</div>{subtitlesEnabled && <div className="preview-caption"><span className="eyebrow">CAPTION PREVIEW</span><span className="small muted">Your words, in sync with the story.</span></div>}<div className="workflow-guide"><h3>One idea. Five simple steps.</h3><p>A complete video, without the timeline.</p><ol>{STEPS.map((step, index) => <li key={step}><span>{String(index + 1).padStart(2, "0")}</span><div><strong>{stepLabels[step]}</strong><small>{["An original story, written for your topic", "Footage that brings the story to life", "Your chosen voice sets the tone", "Easy to follow, word by word", "Everything comes together"][index]}</small></div></li>)}</ol></div></aside></div>
  </>;
}

export function HistoryTable({ jobs, compact = false, onRemove }: { jobs: Job[]; compact?: boolean; onRemove?: (jobId: string) => Promise<void> }) {
  const [filter, setFilter] = useState("all");
  const [removing, setRemoving] = useState<Job | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [removeError, setRemoveError] = useState("");
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (removing && !dialogRef.current?.open) dialogRef.current?.showModal();
    else if (!removing && dialogRef.current?.open) dialogRef.current.close();
  }, [removing]);
  async function confirmRemove() {
    if (!removing || !onRemove) return;
    setRemoveBusy(true); setRemoveError("");
    try { await onRemove(removing.id); setRemoving(null); }
    catch (error) { setRemoveError(error instanceof Error ? error.message : "Could not remove this project. Please try again."); }
    finally { setRemoveBusy(false); }
  }
  const shown = jobs.filter(job => filter === "all" || job.status === filter);
  return <section className="panel"><div className="panel-heading"><div><h2>{compact ? "Your recent projects" : "All projects"} <span className="count-label">{jobs.length}</span></h2>{!compact && <p>Every story you&apos;ve started, all in one place.</p>}</div>{compact ? <Link className="text-link" href="/jobs">View history <Icon name="arrow" size={14} /></Link> : <select className="filter-select" aria-label="Filter by status" value={filter} onChange={event => setFilter(event.target.value)}><option value="all">All statuses</option>{Object.entries(statusLabels).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select>}</div>
    {shown.length ? <div className="table-wrap"><table className="history-table"><thead><tr><th>PROJECT</th><th>LANGUAGE</th><th>DURATION</th><th>FORMAT</th><th>STATUS</th><th>CREATED</th><th><span className="sr-only">Open</span></th>{onRemove && !compact && <th><span className="sr-only">Actions</span></th>}</tr></thead><tbody>{shown.slice(0, compact ? 5 : undefined).map(job => { const active = job.status === "queued" || job.status === "running"; return <tr key={job.id}><td><Link className="project-title" href={`/jobs/${job.id}`}><span className="project-thumb"><Icon name="play" size={15} /></span><span>{job.title || job.topic}{job.source === "cli" && <small className="cli-tag">CLI run</small>}</span></Link></td><td>{languageName(job.options.language)}</td><td>{job.options.duration}s</td><td><span className="format-table">{canvasRatio(job.options.format)}</span></td><td><Badge status={job.status} /></td><td className="date-cell">{formatJobDate(job.created_at)}</td><td><Link href={`/jobs/${job.id}`} aria-label={`Open ${job.topic}`}><Icon name="chevron" size={15} /></Link></td>{onRemove && !compact && <td>{active ? <span className="remove-unavailable">Stop job first</span> : <button className="remove-job-button" type="button" onClick={() => { setRemoveError(""); setRemoving(job); }}>Remove</button>}</td>}</tr>; })}</tbody></table></div> : <div className="empty"><div className="empty-icon"><Icon name="play" size={24} /></div><h3>{jobs.length ? "No projects with this status" : "Your first story starts here"}</h3><p>{jobs.length ? "Try another filter to find your projects." : "Create a video above. Your projects will appear here."}</p></div>}
    {onRemove && !compact && <dialog ref={dialogRef} className="remove-job-dialog" aria-labelledby="remove-job-title" onCancel={event => { event.preventDefault(); if (!removeBusy) setRemoving(null); }}><h2 id="remove-job-title">Remove this project?</h2><p><strong>{removing?.title || removing?.topic}</strong> and its project files will be permanently deleted, including its finished video if it has one.</p>{removeError && <p className="remove-job-error" role="alert">{removeError}</p>}<div className="remove-job-actions"><button className="secondary" type="button" disabled={removeBusy} onClick={() => setRemoving(null)}>Cancel</button><button className="remove-job-confirm" type="button" disabled={removeBusy} onClick={confirmRemove}>{removeBusy ? "Removing…" : "Remove project"}</button></div></dialog>}
  </section>;
}

function audioMode(options: Job["options"]) {
  const hasMusic = options.bgm !== "none";
  if (options.voiceover_enabled === false) return hasMusic ? "Music only" : "Silent";
  return hasMusic ? "Voiceover + music" : "Voiceover only";
}

export function JobView({ job, sources, onAction, qa }: { job: Job; sources: Source[]; onAction: (action: "cancel" | "resume") => Promise<void>; qa?: QaReport | null }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const active = job.status === "queued" || job.status === "running";
  const stopped = ["failed", "cancelled", "interrupted"].includes(job.status);
  const completed = STEPS.filter(step => job.steps[step] === "done" || job.steps[step] === "skipped").length;
  const providerLabel = job.options.voice_recording ? " · Your recording" : job.options.voiceover_enabled === false ? "" : ` · ${job.options.tts_provider === "elevenlabs" ? "ElevenLabs" : "Edge TTS"}`;
  async function action(name: "cancel" | "resume") {
    if (name === "cancel" && !window.confirm("Cancel this video? Completed steps will be kept so you can resume.")) return;
    setError(""); setBusy(true);
    try { await onAction(name); } catch (error) { setError(error instanceof Error ? error.message : "Action failed. Please try again."); } finally { setBusy(false); }
  }
  return <><Link className="back-link" href="/jobs">← Back to projects</Link><Intro eyebrow="YOUR VIDEO PROJECT" title={job.title || job.topic} description={`${job.options.voice_recording ? "Length set by your recording" : job.options.custom_script ? "Length set by your script" : `${job.options.duration} second target`} · ${languageName(job.options.language)} · ${canvasRatio(job.options.format)} · ${job.options.resolution || "1080p"} · ${job.options.frame_rate ?? 30} fps · ${job.options.effects_mode === "subtle" ? "Subtle effects" : "Effects off"}${providerLabel} · ${audioMode(job.options)}${job.options.stock_search_mode === "intelligent" ? " · Intelligent stock search" : " · Standard stock search"} · ${captionSummary(job.options)}`}><div className="actions"><Badge status={job.status} />{active ? <button className="danger" disabled={busy} onClick={() => action("cancel")}>Cancel</button> : job.status !== "succeeded" && <button className="primary" disabled={busy || !job.resumable} onClick={() => action("resume")}>Resume<Icon name="arrow" size={15} /></button>}</div></Intro>
    {error && <p className="warning" role="alert">{error}</p>}
    {!job.resumable && job.status !== "succeeded" && <p className="warning">This CLI run has no saved script to resume. Start a Generate Video with the same topic.</p>}
    <section className="panel progress-panel"><div className="panel-heading"><div><h2>{job.status === "succeeded" ? "Your story is ready" : "Bringing your story to life"}</h2><p>{audioMode(job.options)} · {job.status === "queued" ? `In the queue${job.queue_position ? ` · Position ${job.queue_position}` : ""}. Your studio makes one video at a time.` : `${completed} of 5 steps complete`}</p></div><span className="progress-number">{Math.round(completed / 5 * 100)}<small>%</small></span></div><div className="progress-track"><span style={{ width: `${completed / 5 * 100}%` }} /></div><ol className="step-list">{STEPS.map((step, index) => <li key={step} className={`step ${job.steps[step]}`}><span className="step-number">{["done", "skipped"].includes(job.steps[step]) ? <Icon name="check" size={16} /> : index + 1}</span><strong>{stepLabels[step]}</strong><small>{job.steps[step]}</small></li>)}</ol></section>
    {stopped && <div className="warning section-spacer" role="alert"><strong>{job.failed_step ? `Stopped at ${stepLabels[job.failed_step] || job.failed_step}` : job.status === "cancelled" ? "This attempt was cancelled" : "This attempt was interrupted"}</strong><p>{job.error || "Resume to reuse completed steps. The project log below shows where this attempt stopped."}</p></div>}
    {job.status === "succeeded" && <section className="panel section-spacer"><div className="panel-heading"><div><h2>The finished frame</h2><p>Take a moment to watch, then make it yours.</p></div><div className="actions"><a className="secondary" href={videoUrl(job.id, true)} download><Icon name="download" size={15} />Download MP4</a>{job.options.subtitles_enabled && <a className="secondary" href={subtitleUrl(job.id)} download><Icon name="download" size={15} />Download SRT</a>}<CopyCredits jobId={job.id} /></div></div><div className="player-surround"><video aria-label="Finished video" className={`video-player ${job.options.format}`} controls playsInline preload="metadata" src={videoUrl(job.id)} /></div></section>}
    {job.status === "succeeded" && qa !== undefined && <QualityChecks report={qa} />}
    {job.options.bgm_attribution && <section className="panel section-spacer" style={{ padding: 24 }}><h2>Music attribution</h2><p className="field-hint">Copy these credits into your video description when publishing.</p><textarea aria-label="Music attribution" readOnly value={job.options.bgm_attribution} style={{ width: "100%", marginTop: 12 }} rows={4} /></section>}
    <section className="panel section-spacer"><div className="panel-heading"><div><h2>Behind the footage</h2><p>Sources and licences for every scene.</p></div><span className="count-label">{sources.length} {sources.length === 1 ? "clip" : "clips"}</span></div>{sources.length ? <div className="table-wrap"><table className="sources-table"><thead><tr><th>SCENE</th><th>PROVIDER</th><th>CREATOR</th><th>VISUAL KEYWORD</th><th>SOURCE</th></tr></thead><tbody>{sources.map((source, index) => <tr key={index}><td>{String(source.scene_index).padStart(2, "0")}</td><td className="capitalize">{source.kind === "card" ? "Text card · no footage found" : source.provider === "user" ? "Your clip" : source.provider === "replicate" ? `AI ${source.generation_mode === "video" ? "video" : "image"} · ${source.model || "generated"}` : source.kind === "photo" ? `${source.provider} · Photo` : source.provider}</td><td>{source.provider === "user" ? "Provided by you" : source.author || "—"}</td><td>{source.keyword}{source.ranking && <SourceRanking ranking={source.ranking}/>}{source.cutaway && <CutawayCredit source={source.cutaway}/>}{source.fill && <CutawayCredit source={source.fill} label="Fill clip"/>}</td><td>{source.kind !== "card" && source.provider !== "replicate" && /^https?:\/\//.test(source.page_url) && <a className="text-link" href={source.page_url} target="_blank" rel="noopener">View clip ↗</a>}{source.kind !== "card" && source.provider !== "replicate" && source.license_url && /^https?:\/\//.test(source.license_url) && <a className="licence-link" href={source.license_url} target="_blank" rel="noopener">{source.license_name ? `Licence: ${source.license_name}` : "Licence"}</a>}{source.kind !== "card" && source.license_name && !(source.license_url && /^https?:\/\//.test(source.license_url)) && <span className="licence-link">{source.license_id === "unknown" || source.attribution === "check" ? "Licence unknown — check before publishing" : source.license_name}</span>}</td></tr>)}</tbody></table></div> : <p className="empty">Source records appear after the footage step.</p>}</section>
    <details className="panel section-spacer log-panel" open={stopped}><summary>Project log <span className="muted small">Recent activity · last 200 lines</span></summary><pre>{job.log?.length ? job.log.join("\n") : "Waiting for the first step…"}</pre></details>
  </>;
}

export function SetupList({ items }: { items: StatusItem[] }) {
  const ready = items.filter(item => item.ok).length;
  return <section className="panel"><div className="panel-heading"><div><h2>Your studio checklist</h2><p>A few essentials for your next video.</p></div><span className="count-label">{ready}/{items.length} ready</span></div><div className="setup-list">{items.map(item => <div className="setup-item" key={item.name}><span className={`setup-icon ${item.ok ? "ready" : "missing"}`}><Icon name={item.ok ? "check" : "info"} /></span><div><h3>{item.name}{!item.required && <span className="optional">OPTIONAL</span>}</h3><p>{item.hint}</p></div><span className={`pill ${item.ok ? "succeeded" : "queued"}`}>{item.ok ? "Ready" : "Missing"}</span></div>)}</div><p className="setup-footer"><Icon name="info" size={15} />Credentials stay in your local .env file. Their values are never shown here.</p></section>;
}
