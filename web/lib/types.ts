export const STEPS = ["script", "broll", "voiceover", "subtitles", "render"] as const;
export type Step = typeof STEPS[number];
export type StepState = "pending" | "running" | "done" | "skipped" | "failed";
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
export type VideoFormat = "landscape" | "vertical";
export type VideoResolution = "720p"|"1080p"|"1440p";
export type FrameRate = 24|25|30|60;
export type TTSProvider = "edge"|"elevenlabs";
export type StockSearchMode = "standard"|"intelligent";
export interface MediaRanking {total:number; components:Record<"semantic"|"quality"|"keyword"|"aspect"|"continuity",number>; weights:MediaRanking["components"]; reason:string; basis:string}
export interface Voice {name:string; label?:string; locale:string; gender:string}
export interface JobOptions {duration:number; format:VideoFormat; resolution?:string; frame_rate?:FrameRate; voice:string; language:string; bgm:string; tts_provider?:TTSProvider; demo_mode?:boolean; bgm_attribution?:string; bgm_title?:string; subtitles_enabled?:boolean; voiceover_enabled?:boolean; stock_search_mode?:StockSearchMode}
export interface NewJob {voiceover_enabled:boolean; subtitles_enabled?:boolean; topic:string; stock_search_mode?:StockSearchMode; duration:number; format:VideoFormat; resolution:VideoResolution; frame_rate:FrameRate; voice?:string; bgm:string; tts_provider?:TTSProvider}
export interface Job {
  id:string; topic:string; title:string|null; options:JobOptions; status:JobStatus;
  steps:Record<Step,StepState>; attempts:{started_at:string; ended_at:string|null; exit_code:number|null}[];
  error:string|null; failed_step:string|null; output_file:string|null;
  created_at:string; updated_at:string; source:"ui"|"cli"; resumable:boolean;
  queue_position:number|null; log?:string[];
}
export interface StudioOptions {
  stock_search?:{available:boolean;embedding_ready:boolean;weights:MediaRanking["components"]};
  voices:Voice[]; bgm_files:string[]; bgm_metadata?:import("@/components/audio-library").AudioTrack[]; duration_presets:number[];
  resolution_presets:{value:VideoResolution; label:string}[];
  frame_rate_presets:{value:FrameRate; label:string}[];
  defaults:{duration:number; format:VideoFormat; resolution:VideoResolution; frame_rate:FrameRate; voice:string; bgm:string; tts_provider?:TTSProvider; voiceover_enabled?:boolean; stock_search_mode?:StockSearchMode}; fake_mode:boolean;
  tts_providers?:{id:TTSProvider; label:string; configured:boolean; default_voice:string; voices:Voice[]}[];
}
export interface StatusItem {name:string; ok:boolean; hint:string; required:boolean; required_for?:("voiceover"|"subtitles")[]}
export interface Source {scene_index:number; provider:string; video_id:string; page_url:string; author:string; keyword:string; license_url?:string; ranking?:MediaRanking}
