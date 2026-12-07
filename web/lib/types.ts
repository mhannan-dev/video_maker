export const STEPS = ["script", "broll", "voiceover", "subtitles", "render"] as const;
export type Step = typeof STEPS[number];
export type StepState = "pending" | "running" | "done" | "skipped" | "failed";
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
export type VideoFormat = "landscape" | "vertical" | "square" | "portrait" | "cinema";
export type VideoResolution = "720p"|"1080p"|"1440p";
export type FrameRate = 24|25|30|60;
export type TTSProvider = "edge"|"elevenlabs";
export type LanguageCode = "bn"|"en";
export type StockSearchMode = "standard"|"intelligent";
export type EffectsMode = "off"|"subtle";
export type VisualGenerationMode = "off"|"image"|"video";
export type CaptionStyle = "outline"|"box"|"highlight";
export type CaptionPosition = "bottom"|"middle"|"top";
export type CaptionSize = "small"|"medium"|"large";
export type CaptionTextColor = "white"|"yellow";
export type CaptionHighlightColor = "yellow"|"green"|"cyan";
export interface MediaRanking {total:number; components:Record<"semantic"|"quality"|"keyword"|"aspect"|"continuity",number>; weights:MediaRanking["components"]; reason:string; basis:string}
export interface Voice {provider:TTSProvider; voice_id:string; label:string; locale:string; languages:string[]|null; gender:string; models:string[]}
export interface ElevenLabsModel {model_id:string; can_do_text_to_speech:boolean|null; languages:string[]|null; supports_language_code:boolean}
export interface CaptionDefaults {style:CaptionStyle; position:CaptionPosition; size:CaptionSize; text_color:CaptionTextColor; highlight_color:CaptionHighlightColor; words:number; burn:boolean}
export interface CaptionOption<T> {value:T; label:string}
export interface CaptionOptions {styles:CaptionOption<CaptionStyle>[]; positions:CaptionOption<CaptionPosition>[]; sizes:CaptionOption<CaptionSize>[]; text_colors:CaptionOption<CaptionTextColor>[]; highlight_colors:CaptionOption<CaptionHighlightColor>[]; words_range:{min:number; max:number}; defaults:CaptionDefaults}
export type UploadKind = "clip"|"voice";
export interface UploadRecord {id:string; kind:UploadKind; filename:string; size_bytes:number; duration:number; width:number|null; height:number|null; has_audio:boolean; created_at:string; used_by_job:string|null}
export interface ScriptScene {narration:string; visual_keyword:string}
export interface CreatorScript {title:string; scenes:ScriptScene[]}
export type ScriptHintField = "narration"|"visual_keyword"|"script";
export interface ScriptHint {scene:number|null; field:ScriptHintField; code:string; message:string}
export interface ScriptHintsResult {hints:ScriptHint[]}
export interface DraftScriptResult extends CreatorScript {hints:ScriptHint[]}
export interface SplitScriptResult extends CreatorScript {fallback:boolean; hints:ScriptHint[]}
export interface ScriptQualityCheckRequest extends CreatorScript {duration:number; language:LanguageCode}
export type PublishPlatform = "youtube"|"facebook"|"instagram";
export type PublishVideoType = "reel"|"short"|"long";
export type SheetVoiceoverProvider = "elevenlabs"|"edge"|"own_recording";
/** Publishing fields are optional: projects saved before they existed have none of them. */
export interface ProductionSheet {title_options:string[]; hook:string; script_outline:string[]; visual_editing_notes:string[]; thumbnail_idea:string; description:string; hashtags:string[]; cta:string; publish_title?:string|null; platforms?:PublishPlatform[]; video_type?:PublishVideoType; voiceover_provider?:SheetVoiceoverProvider|null; voiceover_script?:string; meta_tags?:string[]}
export interface ProductionProject {id:string; sheet:ProductionSheet; selected_title:string|null; checked_items:number[]; created_at:string; updated_at:string}
export interface ProductionProjectsResult {projects:ProductionProject[]}
export interface ProductionProjectUpdate {selected_title?:string|null; checked_items?:number[]}
export interface YouTubeConnection {connected:boolean; channel_id?:string; channel_title?:string; connected_at?:string}
export interface YouTubeStats {start_date:string; end_date:string; views:number; estimatedMinutesWatched:number; watchTimeHours:number; subscribersGained:number; subscribersLost:number; subscriberChange:number}
export interface YouTubeVideo {id:string; title:string; thumbnail:string|null; published_at:string|null; url:string; view_count:number}
export interface YouTubeVideosResult {videos:YouTubeVideo[]}
export type YouTubePrivacy = "private"|"unlisted"|"public";
export interface YouTubeUploadResult {id:string; url:string; privacy_status:YouTubePrivacy; upload_status:string}
export interface SceneClip {scene:number; upload_id:string; keep_audio:boolean}
export type FrameFit="auto"|"crop"|"blur";
export interface JobOptions {effects_mode?:EffectsMode; visual_generation_mode?:VisualGenerationMode; frame_fit?:FrameFit; duration:number; format:VideoFormat; resolution?:string; frame_rate?:FrameRate; voice:string; language?:LanguageCode|string; bgm:string; tts_provider?:TTSProvider; demo_mode?:boolean; bgm_attribution?:string; bgm_title?:string; subtitles_enabled?:boolean; subtitle_style?:CaptionStyle; subtitle_position?:CaptionPosition; subtitle_size?:CaptionSize; subtitle_color?:CaptionTextColor; subtitle_highlight_color?:CaptionHighlightColor; subtitle_words?:number; burn_subtitles?:boolean; voiceover_enabled?:boolean; stock_search_mode?:StockSearchMode; custom_script?:boolean; voice_recording?:boolean; user_clip_count?:number}
export interface NewJob {effects_mode?:EffectsMode; visual_generation_mode?:VisualGenerationMode; frame_fit?:FrameFit; voiceover_enabled:boolean; subtitles_enabled?:boolean; subtitle_style?:CaptionStyle; subtitle_position?:CaptionPosition; subtitle_size?:CaptionSize; subtitle_color?:CaptionTextColor; subtitle_highlight_color?:CaptionHighlightColor; subtitle_words?:number; burn_subtitles?:boolean; topic?:string; script?:CreatorScript; voice_upload_id?:string|null; scene_clips?:SceneClip[]; stock_search_mode?:StockSearchMode; duration:number; format:VideoFormat; resolution:VideoResolution; frame_rate:FrameRate; voice?:string; bgm:string; tts_provider?:TTSProvider; language:LanguageCode}
export interface RegenerationDraft {source_job_id:string; topic:string; options:Partial<NewJob>; script:CreatorScript|null; script_mode:"creator"|"review"|"none"; custom_media:{voice_recording:boolean;scene_clips:number[];scene_clip_count:number}}
export interface Job {
  id:string; topic:string; title:string|null; options:JobOptions; status:JobStatus;
  steps:Record<Step,StepState>; attempts:{started_at:string; ended_at:string|null; exit_code:number|null}[];
  error:string|null; failed_step:string|null; output_file:string|null;
  created_at:string; updated_at:string; source:"ui"|"cli"; resumable:boolean;
  queue_position:number|null; log?:string[];
}
export interface StudioOptions {
  languages:{code:LanguageCode;name:string}[]; default_language:LanguageCode;
  elevenlabs_models:ElevenLabsModel[]; elevenlabs_model_defaults:Record<LanguageCode,string>;
  visual_generation?:{modes:VisualGenerationMode[]; default:VisualGenerationMode; configured:boolean; image_model:string; video_model:string; max_scenes:number};
  effects_presets?:{value:EffectsMode;label:string}[];
  stock_search?:{available:boolean;embedding_ready:boolean;weights:MediaRanking["components"]};
  bgm_files:string[]; bgm_metadata?:import("@/components/audio-library").AudioTrack[]; duration_presets:number[];
  resolution_presets:{value:VideoResolution; label:string}[];
  format_presets?:{value:VideoFormat; label:string; ratio:string; hint:string}[];
  frame_rate_presets:{value:FrameRate; label:string}[];
  captions?:CaptionOptions;
  defaults:{effects_mode?:EffectsMode; visual_generation_mode?:VisualGenerationMode; frame_fit?:FrameFit; duration:number; format:VideoFormat; resolution:VideoResolution; frame_rate:FrameRate; voice:string; language:LanguageCode; bgm:string; tts_provider?:TTSProvider; voiceover_enabled?:boolean; stock_search_mode?:StockSearchMode}; fake_mode:boolean;
  tts_providers:{id:TTSProvider; label:string; configured:boolean; default_voice:string; default_voices:Record<LanguageCode,string>; voices:Voice[]}[];
  tts_fallbacks?:{id:"coqui"|"piper";label:string;ready:boolean;hint:string}[];
}
export interface StatusItem {name:string; ok:boolean; hint:string; required:boolean; required_for?:("voiceover"|"subtitles")[]}
export interface CutawaySource {provider:string;video_id:string;page_url:string;author:string;keyword:string;license_url:string}
export interface Source {cutaway?:CutawaySource; fill?:CutawaySource; scene_index:number; kind?:"video"|"photo"|"card"; provider:string; video_id:string; page_url:string; author:string; keyword:string; license_url?:string; license_id?:string; license_version?:string; license_name?:string; attribution?:string; model?:string; generation_mode?:"image"|"video"; ranking?:MediaRanking}
export interface QaCheck {id:"duration"|"black_frames"|"frozen_frames"|"silence"|"loudness"|"true_peak"|"caption_timing"|"held_scene"; ok:boolean; message:string; details?:{start?:number; end?:number; scene?:number; value?:number; expected?:number; limit?:number}}
export interface QaReport {version:1; status:"passed"|"warnings"|"unavailable"; created_at:string; checks:QaCheck[]; reason?:string}
