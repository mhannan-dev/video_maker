# Design

## Context

Text cards and data-graphic text should share the libass text helper introduced by `add-visual-fallbacks`.

See `proposal.md` for motivation, and `specs/` for behaviour contracts.

The pipeline today runs five file-based steps (`script → broll → voiceover → subtitles → render`) from `pipeline/cli.py`. Their completion is decided by `Workspace.done()`. The script is `{title, scenes:[{narration, visual_keyword}]}`, validated in `script_gen.validate_script` with a retry loop. `render.render_video` makes three FFmpeg passes:

1. Normalise each `clips/scene_NN.mp4` to the target size at 30 fps.
2. Concatenate the scenes.
3. Mix voiceover and ducked music, and burn `subs.srt` through the libass `subtitles` filter with `fontsdir=render/fonts`, copied from `assets/fonts/`.

Captions are bottom-centre (`Alignment=2`, `MarginV=20`). `Settings` in `pipeline/config.py` loads `.env` and CLI overrides, and validates them in `__post_init__`. Bangla is already a supported language for script and Whisper. `assets/fonts/` is empty by default, so captions use the system Arial through libass.

## Goals / Non-Goals

**Goals:**

- Animated counter, bar and line graphics that look editorial, not like default charts.
- Correct text shaping for Bangla and Latin from one text path.
- No change for runs without graphics: same steps outcome, same FFmpeg commands, same video.
- Deterministic, offline, testable rendering with no browser or Node runtime.
- Visible provenance for every number, and a review surface in the UI.

**Non-Goals:**

- Fact-checking or fetching figures from data APIs.
- Maps, routes, CSV upload, document highlighter shots, 4K/60 fps, auto-reframe.
- A brand settings UI, per-job brands, or multiple brand profiles.
- Editing figures in the web UI. Users edit `script.json` and resume; an in-app editor can follow with `add-clip-review`'s pause-before-render.

## Decisions

### 1. Pillow for shapes, libass for text

Graphic clips are made in two passes per scene:

1. Python draws shape frames (background, gridlines, bars, the line path, accent marks) with Pillow and pipes raw RGB frames to FFmpeg (`-f rawvideo -pix_fmt rgb24 -s WxH -r 30 -i -`), encoding `graphics/.scene_NN.shapes.mp4`.
2. FFmpeg burns a generated `graphics/scene_NN.ass` with the same `subtitles` filter and `fontsdir` as captions, producing `graphics/scene_NN.mp4`.

**Why:** libass shapes complex scripts with HarfBuzz, and it is already a hard requirement of this project (the Setup page checks for it). Pillow's basic layout does not shape Bengali conjuncts, and Pillow's raqm support depends on native libraries that are not reliably present on Windows. Drawing text only through libass gives one text path, one font directory and one set of failure modes.

**Considered:**

- *Remotion or HTML-to-video:* best visual ceiling, but it adds Node rendering and a headless browser to the Python pipeline, plus licence terms for company use.
- *matplotlib animation:* heavy dependency, slow per frame, and the same Bengali shaping problem.
- *Pure FFmpeg `drawbox`/`drawtext` expressions:* no extra dependency, but line charts and easing get unmaintainable, and `drawtext` has escaping hazards.

### 2. One layout module owns all positions

`pipeline/graphics.py` has a pure `layout(format, resolution, caption_position)` that returns named zones in pixels:

- `chart` (the plot area, kept above the lower 20%)
- `title`
- `kicker` (top-left strip)
- `source` (bottom-left above the caption zone in landscape; under the kicker, top-left, in vertical)
- `logo` (the configured corner, moved off the caption zone when needed)
- `captions`

Shape drawing, the graphic ASS file and the overlay ASS file all read from this single result, so text lines up with bars and no overlay can overlap captions. `caption_position` is fixed to `bottom` in this change. `add-subtitle-options` passes its own value through the same function.

**Why:** alignment between Pillow-drawn bars and libass-drawn labels only stays correct if both use the same numbers, and caption avoidance is a single rule to test.

### 3. Animation model

Time runs `t ∈ [0, 1]` over the first 60% of the clip, with an ease-out cubic `1 − (1 − t)³`. Then the clip holds.

- **Counter:** the displayed value is `value × ease(t)`, formatted at every frame. Its ASS file has one event per frame for the animated span (≤ ~180 events for 10 s), then one hold event. A frame-locked event list keeps the digits exact, with no ASS transform tricks.
- **Bar:** bars grow with staggered starts (`i × 0.08`, clamped). Value labels appear once a bar has finished growing.
- **Line:** the path is revealed by cumulative length, and a dot sits at the head. Point labels show only for the first point, the last point, and the maximum.

Scale is `0` to `max(values) × 1.15`, or symmetric when there are negative values. Grid lines use "nice" steps (1/2/5 × 10ⁿ).

### 4. Number formatting

`pipeline/numbers.py` has `format_number(value, unit, language)` and `digits(text, language)`.

- **English:** short scale (K/M/B/T) at ≥ 1,000, three significant digits, trailing zeros trimmed (`55B`, `1.25M`).
- **Bangla:** below 1 lakh, Bengali digits with Indian grouping (`৯৫,০০০`); then লাখ (10⁵) and কোটি (10⁷), with up to two decimals trimmed.
- **Values below 1,000:** shown with up to two decimals.
- **Units:** `%` attaches without a space, and any other unit follows after a space.

The source label uses the `Source:`/`সূত্র:` prefix, and Bangla years use Bengali digits. Values are formatted when the clip is rendered and never stored back into the script.

### 5. Script schema and prompt

Validation gains optional `graphic` and `kicker` per scene, checked only when graphics are enabled (`validate_script(..., graphics=True)`). Errors use the existing `scenes[i].field: ...` form, so the retry feedback loop works unchanged.

When graphics are enabled, the system prompt gets:

- the extended JSON shape
- the allowed count
- "every graphic must name a real, specific source and year"
- "prefer figures stated in the topic, and cite their source when given"
- "if you are not confident of a figure, do not make a graphic for it"

When graphics are disabled, the prompt text is byte-for-byte the current one; a test asserts this.

### 6. Pipeline wiring and resume

- `STEPS` becomes `script, broll, voiceover, subtitles, graphics, render`.
- `graphics` is placed after `subtitles` because it needs `durations.json`. Placing it before `render` keeps one final render.
- `Workspace` gains `graphic_clip(i)` and `graphic_meta(i)`.
- `done("broll")` counts only footage scenes when graphics are enabled.
- `done("graphics")` returns true when graphics are off or no scene has a graphic. Otherwise it compares each `graphics/scene_NN.json` fingerprint (SHA-256 of canonical JSON: graphic spec, duration, resolution, format, language, brand kit values, and a `GRAPHICS_VERSION` constant) with the expected value.
- `done()` gets the enabled flag and brand settings through an optional `settings` argument. Existing calls without it behave as before.
- An edited graphic changes its fingerprint, so only that clip re-renders. The final MP4 is re-rendered when any graphic clip is newer than it. Finally, `done("render")` also checks that the output is newer than every graphic clip.

### 7. Overlays in the final mix

`render/overlays.ass` holds kicker, source-tag events and the source/kicker box styles (`BorderStyle=3`, brand colours), with timings taken from cumulative scene durations, the same timeline captions use.

In the mix filter graph, the existing `subtitles=` filter for captions is followed by a second `subtitles=render/overlays.ass` (same `fontsdir`) and, if a logo is configured, an `overlay` of the scaled logo input at the logo zone. With no kickers, no graphics and no logo, neither filter is added, and a test asserts the command equals the current one.

ASS values are generated from validated data. Kicker and source strings are escaped for ASS (`\`, `{`, `}`, newlines), and the brand font name reuses the existing font-name pattern check.

### 8. Brand kit

New `Settings` fields: `brand_primary`, `brand_accent`, `brand_text` (`#RRGGBB`), `brand_font`, `brand_logo` (bare file name), `brand_logo_position`.

- **Defaults:** deep navy background `#0F1B2D`, accent `#F2A541`, text `#FFFFFF`, and the caption font.
- **Preflight checks:** the brand font has a file in `assets/fonts/` (family name matched with Pillow's `ImageFont.truetype(...).getname()`); the logo exists in `assets/brand/`; and for Bangla runs with graphics, some font in `assets/fonts/` covers U+0995 (ক), checked by loading it with Pillow and testing the glyph.
- ASS needs `&HBBGGRR` colours, so the brand hex is converted in one helper.

### 9. API and web

- `CreateJob.graphics: bool = False` is stored in options. `runner.command_for` adds `--graphics` when true.
- `GET /api/jobs/{id}/graphics` reads `script.json` through the store's job workspace, returns graphics with display strings formatted by `numbers.py` in the job language, and returns `[]` before a script exists.
- The frontend adds a toggle with the warning, the `graphics` step label, and a "Figures & sources" panel that loads the endpoint once the script step is done.

## Risks / Trade-offs

- **The model invents a figure or a source.** Mitigations: opt-in, a mandatory named source shown on screen, a prompt that prefers user figures and allows skipping uncertain ones, the review panel, and an explicit warning. The residual risk is documented. A future change can add a hard pause before render for figure approval.
- **Frame generation is slow at 1440p.** Pillow draws simple shapes. For bars and lines, frames are recomputed only while animating, and identical hold frames are written once with FFmpeg `-loop`/`tpad=stop_mode=clone`. Measure in task 8.3; the target is under 2× real time at 1080p.
- **libass font fallback silently substitutes a font.** Preflight checks for the brand font and for Bengali coverage, so the common failure is caught early.
- **Overlay and caption collisions after `add-subtitle-options` moves captions.** Only `layout()` decides positions, and its tests cover every caption position that change adds.
- **Graphic scene clips skip B-roll, so turning graphics off on resume needs footage.** `done("broll")` with graphics off counts all scenes, so the missing clips are sourced on resume (covered by a scenario).
- **ASS injection from model text.** Strings are escaped, and kickers and sources have length limits; tested with `{\\an8}`-style input.

## Migration Plan

Additive. Existing workspaces resume unchanged, because `graphics` is complete with no graphic scenes. `.env.example` gains the new settings, commented out. No database change: the job option lives in the existing options JSON. Rollback means removing the code; workspaces with graphics keep their B-roll for footage scenes, and their graphic scenes would need footage on a resume (the same path as graphics off).

## Open Questions

- Should a later change pause before render for figure approval? It depends on `add-clip-review`'s `--stop-before render`.
- Default brand palette: the neutral navy/amber is a placeholder until the user provides a brand.

## Coordination: frame rate

`add-frame-rate-option` made the output rate selectable (24/25/30/60, default 30). Graphic clips must render at `settings.frame_rate`, not a fixed 30 fps, and the clip test must assert the run's rate.
