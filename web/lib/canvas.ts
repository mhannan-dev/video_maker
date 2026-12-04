import type { VideoFormat } from "./types";

export interface CanvasFormat {
  value: VideoFormat;
  label: string;
  ratio: string;
  hint: string;
}

export const FALLBACK_CANVAS_FORMATS: CanvasFormat[] = [
  { value: "landscape", label: "Landscape", ratio: "16:9", hint: "YouTube & more" },
  { value: "vertical", label: "Vertical", ratio: "9:16", hint: "Shorts & Reels" },
  { value: "square", label: "Square", ratio: "1:1", hint: "Social square" },
  { value: "portrait", label: "Portrait", ratio: "4:5", hint: "Feed portrait" },
  { value: "cinema", label: "Cinema", ratio: "21:9", hint: "Cinematic widescreen" },
];

export function canvasFormats(presets?: CanvasFormat[]): CanvasFormat[] {
  return presets?.length ? presets : FALLBACK_CANVAS_FORMATS;
}

export function canvasRatio(format: VideoFormat): string {
  return FALLBACK_CANVAS_FORMATS.find(item => item.value === format)?.ratio ?? "16:9";
}
