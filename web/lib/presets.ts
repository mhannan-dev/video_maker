import type { CaptionStyle, EffectsMode, VideoFormat } from "./types";

/** A one-click starting point for the new-video form. Every value stays editable afterwards. */
export interface StudioPreset {
  id: string;
  label: string;
  hint: string;
  format: VideoFormat;
  duration: number;
  effects: EffectsMode;
  subtitles: boolean;
  captionStyle: CaptionStyle;
}

// Subtitles stay off by default (2026-12-06, creator decision). A preset still picks the caption
// style used when the creator switches Subtitles on.
export const STUDIO_PRESETS: StudioPreset[] = [
  { id: "short", label: "YouTube Short / Reel", hint: "Vertical and fast. Turn on Subtitles for word-by-word captions", format: "vertical", duration: 15, effects: "subtle", subtitles: false, captionStyle: "highlight" },
  { id: "explainer", label: "Explainer", hint: "Landscape with gentle motion. Subtitles are optional", format: "landscape", duration: 20, effects: "subtle", subtitles: false, captionStyle: "outline" },
  { id: "square", label: "Square post", hint: "Square feed post. Turn on Subtitles for boxed captions", format: "square", duration: 15, effects: "subtle", subtitles: false, captionStyle: "box" },
  { id: "calm", label: "Calm documentary", hint: "Landscape, simple cuts, no captions", format: "landscape", duration: 20, effects: "off", subtitles: false, captionStyle: "outline" },
];

/** The allowed duration closest to the preset's, so a preset never selects a value the server rejects. */
export function nearestDuration(target: number, allowed: number[]): number | null {
  if (!allowed.length) return null;
  return allowed.reduce((best, value) => Math.abs(value - target) < Math.abs(best - target) ? value : best, allowed[0]);
}
