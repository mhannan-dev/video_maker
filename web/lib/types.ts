export const STEPS = ["script", "broll", "voiceover", "subtitles", "render"] as const;
export type Step = typeof STEPS[number];
export type StepState = "pending" | "running" | "done" | "skipped" | "failed";
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
export type VideoFormat = "landscape" | "vertical" | "square" | "portrait" | "cinema";
export type VideoResolution = "720p"|"1080p"|"1440p";
export type FrameRate = 24|25|30|60;
export type TTSProvider = "edge"|"elevenlabs";
export type StockSearchMode = "standard"|"intelligent";
export type EffectsMode = "off"|"subtle";
export type VisualGenerationMode = "off"|"image"|"video";
export type CaptionStyle = "outline"|"box"|"highlight";
export type CaptionPosition = "bottom"|"middle"|"top";
export type CaptionSize = "small"|"medium"|"large";
export type CaptionTextColor = "white"|"yellow";
export type CaptionHighlightColor = "yellow"|"green"|"cyan";
export interface MediaRanking {total:number; components:Record<"semantic"|"quality"|"keyword"|"aspect"|"continuity",number>; weights:MediaRanking["components"]; reason:string; basis:string}
export interface Voice {name:string; label?:string; locale:string; gender:string}
export interface CaptionDefaults {style:CaptionStyle; position:CaptionPosition; size:CaptionSize; text_color:CaptionTextColor; highlight_color:CaptionHighlightColor; words:number; burn:boolean}
export interface CaptionOption<T> {value:T; label:string}
export interface CaptionOptions {styles:CaptionOption<CaptionStyle>[]; positions:CaptionOption<CaptionPosition>[]; sizes:CaptionOption<CaptionSize>[]; text_colors:CaptionOption<CaptionTextColor>[]; highlight_colors:CaptionOption<CaptionHighlightColor>[]; words_range:{min:number; max:number}; defaults:CaptionDefaults}
export interface JobOptions {effects_mode?:EffectsMode; visual_generation_mode?:VisualGenerationMode; duration:number; format:VideoFormat; resolution?:string; frame_rate?:FrameRate; voice:string; language:string; bgm:string; tts_provider?:TTSProvider; demo_mode?:boolean; bgm_attribution?:string; bgm_title?:string; subtitles_enabled?:boolean; subtitle_style?:CaptionStyle; subtitle_position?:CaptionPosition; subtitle_size?:CaptionSize; subtitle_color?:CaptionTextColor; subtitle_highlight_color?:CaptionHighlightColor; subtitle_words?:number; burn_subtitles?:boolean; voiceover_enabled?:boolean; stock_search_mode?:StockSearchMode}
export interface NewJob {effects_mode?:EffectsMode; visual_generation_mode?:VisualGenerationMode; voiceover_enabled:boolean; subtitles_enabled?:boolean; subtitle_style?:CaptionStyle; subtitle_position?:CaptionPosition; subtitle_size?:CaptionSize; subtitle_color?:CaptionTextColor; subtitle_highlight_color?:CaptionHighlightColor; subtitle_words?:number; burn_subtitles?:boolean; topic:string; stock_search_mode?:StockSearchMode; duration:number; format:VideoFormat; resolution:VideoResolution; frame_rate:FrameRate; voice?:string; bgm:string; tts_provider?:TTSProvider}
export interface Job {
  id:string; topic:string; title:string|null; options:JobOptions; status:JobStatus;
  steps:Record<Step,StepState>; attempts:{started_at:string; ended_at:string|null; exit_code:number|null}[];
  error:string|null; failed_step:string|null; output_file:string|null;
  created_at:string; updated_at:string; source:"ui"|"cli"; resumable:boolean;
  queue_position:number|null; log?:string[];
}
export interface StudioOptions {
  visual_generation?:{modes:VisualGenerationMode[]; default:VisualGenerationMode; configured:boolean; image_model:string; video_model:string; max_scenes:number};
  effects_presets?:{value:EffectsMode;label:string}[];
  stock_search?:{available:boolean;embedding_ready:boolean;weights:MediaRanking["components"]};
  voices:Voice[]; bgm_files:string[]; bgm_metadata?:import("@/components/audio-library").AudioTrack[]; duration_presets:number[];
  resolution_presets:{value:VideoResolution; label:string}[];
  format_presets?:{value:VideoFormat; label:string; ratio:string; hint:string}[];
  frame_rate_presets:{value:FrameRate; label:string}[];
  captions?:CaptionOptions;
  defaults:{effects_mode?:EffectsMode; visual_generation_mode?:VisualGenerationMode; duration:number; format:VideoFormat; resolution:VideoResolution; frame_rate:FrameRate; voice:string; bgm:string; tts_provider?:TTSProvider; voiceover_enabled?:boolean; stock_search_mode?:StockSearchMode}; fake_mode:boolean;
  tts_providers?:{id:TTSProvider; label:string; configured:boolean; default_voice:string; voices:Voice[]}[];
}
export interface StatusItem {name:string; ok:boolean; hint:string; required:boolean; required_for?:("voiceover"|"subtitles")[]}
export interface CutawaySource {provider:string;video_id:string;page_url:string;author:string;keyword:string;license_url:string}
export interface Source {cutaway?:CutawaySource; fill?:CutawaySource; scene_index:number; kind?:"video"|"photo"|"card"; provider:string; video_id:string; page_url:string; author:string; keyword:string; license_url?:string; model?:string; generation_mode?:"image"|"video"; ranking?:MediaRanking}
export interface QaCheck {id:"duration"|"black_frames"|"frozen_frames"|"silence"|"loudness"|"true_peak"|"caption_timing"|"held_scene"; ok:boolean; message:string; details?:{start?:number; end?:number; scene?:number; value?:number; expected?:number; limit?:number}}
export interface QaReport {version:1; status:"passed"|"warnings"|"unavailable"; created_at:string; checks:QaCheck[]; reason?:string}
