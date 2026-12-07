import type { CaptionHighlightColor, CaptionPosition, CaptionSize, CaptionStyle, CaptionTextColor, EffectsMode, FrameFit, FrameRate, LanguageCode, StockSearchMode, TTSProvider, VideoFormat, VideoResolution, VisualGenerationMode } from "./types";

export const DRAFT_STORAGE_KEY = "vm:generate-video-draft:v1";
export const DRAFT_VERSION = 1;

export interface StoredDraft {
  version: number;
  topic: string;
  language: LanguageCode;
  provider: TTSProvider;
  chooseProvider: boolean;
  voiceoverEnabled: boolean;
  stockSearchMode: StockSearchMode;
  visualGenerationMode: VisualGenerationMode;
  duration: number;
  format: VideoFormat;
  resolution: VideoResolution;
  effectsMode: EffectsMode;
  frameRate: FrameRate;
  frameFit: FrameFit;
  voice: string;
  bgm: string;
  subtitlesEnabled: boolean;
  subtitleStyle: CaptionStyle;
  subtitlePosition: CaptionPosition;
  subtitleSize: CaptionSize;
  subtitleColor: CaptionTextColor;
  subtitleHighlightColor: CaptionHighlightColor;
  subtitleWords: number;
  burnSubtitles: boolean;
  presetId: string | null;
}

const LANGUAGES = ["bn", "en"] as const;
const PROVIDERS = ["edge", "elevenlabs"] as const;
const SEARCH_MODES = ["standard", "intelligent"] as const;
const VISUAL_MODES = ["off", "image", "video"] as const;
const FORMATS = ["landscape", "vertical", "square", "portrait", "cinema"] as const;
const RESOLUTIONS = ["720p", "1080p", "1440p"] as const;
const EFFECTS = ["off", "subtle"] as const;
const FRAME_RATES = [24, 25, 30, 60] as const;
const FITS = ["auto", "crop", "blur"] as const;
const CAPTION_STYLES = ["outline", "box", "highlight"] as const;
const CAPTION_POSITIONS = ["bottom", "middle", "top"] as const;
const CAPTION_SIZES = ["small", "medium", "large"] as const;
const TEXT_COLORS = ["white", "yellow"] as const;
const HIGHLIGHT_COLORS = ["yellow", "green", "cyan"] as const;

function pick<T>(value: unknown, allowed: readonly T[], fallback: T): T {
  return allowed.includes(value as T) ? value as T : fallback;
}

function text(value: unknown, fallback: string): string {
  return typeof value === "string" ? value : fallback;
}

function flag(value: unknown, fallback: boolean): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function whole(value: unknown, fallback: number, min: number, max: number): number {
  return typeof value === "number" && Number.isInteger(value) && value >= min && value <= max ? value : fallback;
}

export function readDraft(fallback: StoredDraft): StoredDraft | null {
  try {
    if (typeof window === "undefined" || !window.localStorage) return null;
    const raw = window.localStorage.getItem(DRAFT_STORAGE_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as Record<string, unknown> | null;
    if (!value || typeof value !== "object" || value.version !== DRAFT_VERSION) return null;
    return {
      version: DRAFT_VERSION,
      topic: text(value.topic, fallback.topic),
      language: pick(value.language, LANGUAGES, fallback.language),
      provider: pick(value.provider, PROVIDERS, fallback.provider),
      chooseProvider: flag(value.chooseProvider, fallback.chooseProvider),
      voiceoverEnabled: flag(value.voiceoverEnabled, fallback.voiceoverEnabled),
      stockSearchMode: pick(value.stockSearchMode, SEARCH_MODES, fallback.stockSearchMode),
      visualGenerationMode: pick(value.visualGenerationMode, VISUAL_MODES, fallback.visualGenerationMode),
      duration: whole(value.duration, fallback.duration, 1, 600),
      format: pick(value.format, FORMATS, fallback.format),
      resolution: pick(value.resolution, RESOLUTIONS, fallback.resolution),
      effectsMode: pick(value.effectsMode, EFFECTS, fallback.effectsMode),
      frameRate: pick(value.frameRate, FRAME_RATES, fallback.frameRate),
      frameFit: pick(value.frameFit, FITS, fallback.frameFit),
      voice: text(value.voice, fallback.voice),
      bgm: text(value.bgm, fallback.bgm),
      subtitlesEnabled: flag(value.subtitlesEnabled, fallback.subtitlesEnabled),
      subtitleStyle: pick(value.subtitleStyle, CAPTION_STYLES, fallback.subtitleStyle),
      subtitlePosition: pick(value.subtitlePosition, CAPTION_POSITIONS, fallback.subtitlePosition),
      subtitleSize: pick(value.subtitleSize, CAPTION_SIZES, fallback.subtitleSize),
      subtitleColor: pick(value.subtitleColor, TEXT_COLORS, fallback.subtitleColor),
      subtitleHighlightColor: pick(value.subtitleHighlightColor, HIGHLIGHT_COLORS, fallback.subtitleHighlightColor),
      subtitleWords: whole(value.subtitleWords, fallback.subtitleWords, 1, 20),
      burnSubtitles: flag(value.burnSubtitles, fallback.burnSubtitles),
      presetId: typeof value.presetId === "string" ? value.presetId : value.presetId === null ? null : fallback.presetId,
    };
  } catch {
    return null;
  }
}

export function writeDraft(draft: StoredDraft): void {
  try {
    if (typeof window === "undefined" || !window.localStorage) return;
    window.localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(draft));
  } catch {
    return;
  }
}

export function clearDraft(): void {
  try {
    if (typeof window === "undefined" || !window.localStorage) return;
    window.localStorage.removeItem(DRAFT_STORAGE_KEY);
  } catch {
    return;
  }
}
