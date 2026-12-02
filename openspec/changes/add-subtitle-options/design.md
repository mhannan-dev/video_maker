# Design

## Context

See `proposal.md` and `specs/`.

Captions flow as follows today. `pipeline/subtitles.transcribe` runs Whisper with `word_timestamps=True`, groups the words into cues with `chunk_words(max_words=SUB_MAX_WORDS, max_duration=3.0)`, and writes `subtitles.srt`. `render.render_video` copies it to `render/subs.srt`. `mix_command` burns it with `subtitles=render/subs.srt:force_style='FontName=…,FontSize=…,PrimaryColour=…,Outline=2,Alignment=2,MarginV=20':fontsdir=render/fonts`. FontSize is in libass's default reference height for SRT (PlayResY 288), so it scales with resolution.

The working tree (uncommitted, another contributor) already adds `subtitles_enabled` in four places:

- `Settings`, `SUBTITLES_ENABLED`, `--no-subtitles` and `CreateJob`
- `runner.command_for`
- skipping the step in `run_pipeline`
- the `null` video filter in `mix_command`, plus a select on the form

This change builds on that code.

## Goals / Non-Goals

**Goals:**

- Per-job control of caption look, placement, density and delivery, with defaults that reproduce today's output exactly.
- Change density or highlight timing without re-running Whisper.
- An SRT deliverable for platform closed captions.

**Non-Goals:**

- Caption translation, caption text editing, re-styling finished videos, free-form colour pickers, animated caption entrances, or emoji/keyword emphasis.

## Decisions

### 1. Keep the SRT + `force_style` path for `outline` and `box`; use ASS only for `highlight`

`outline` and `box` differ only in style fields: `BorderStyle=1, Outline=2` versus `BorderStyle=3, Outline=6, BackColour=&H80000000`. Both stay on the current `subtitles=render/subs.srt:force_style=…` filter. Default settings therefore produce the identical filter string, which a test asserts byte for byte against the current `subtitle_filter` output.

`highlight` needs per-word colour, which SRT cannot express. For each cue and each word interval inside it, the render writes `render/subs.ass` with one `Dialogue` event showing the full cue text, with the active word wrapped in `{\c&H…&}…{\c}`. Gaps between words show the cue with no highlight. The ASS header uses `PlayResY: 288` with matching `PlayResX` for the aspect ratio, so sizes match the SRT path. Event text escapes `\`, `{` and `}`.

**Why:** it changes nothing for existing users, and it limits ASS generation, the riskiest part, to the one style that needs it. Karaoke tags (`\k`) were considered. They sweep colour across syllables and look different between libass versions, while explicit per-word events are deterministic and testable.

### 2. Option mapping

| Option | Values | Mapping |
|---|---|---|
| position | bottom / middle / top | `Alignment` 2 / 5 / 8; `MarginV` 20 / 0 / 20 |
| size | small / medium / large | `FontSize` 18 / 24 / 32; unset → `SUB_FONT_SIZE` |
| color | white / yellow | `PrimaryColour` `&H00FFFFFF` / `&H0000FFFF`; unset → `SUB_COLOR` |
| highlight color | yellow / green / cyan | `&H0000FFFF` / `&H0000FF00` / `&H00FFFF00` |
| words | 1–8 | `chunk_words(max_words=…)`; unset → `SUB_MAX_WORDS` |

New settings and `.env` keys: `SUB_STYLE`, `SUB_POSITION`, `SUB_SIZE` (optional preset; overrides `SUB_FONT_SIZE` when set), `SUB_TEXT_COLOR` (optional preset; overrides `SUB_COLOR` when set), `SUB_HIGHLIGHT_COLOR` and `BURN_SUBTITLES`. Each has a CLI flag:

- `--subtitle-style`
- `--subtitle-position`
- `--subtitle-size`
- `--subtitle-color`
- `--subtitle-highlight-color`
- `--subtitle-words` (overrides `SUB_MAX_WORDS`)
- `--no-burn-subtitles`

Each flag uses argparse `choices`, so invalid values are usage errors. A single helper builds `force_style` from settings, so the API, the CLI and `.env` paths cannot drift.

### 3. `words.json` and re-chunking at render

`transcribe` additionally writes `words.json`: a list of `{word, start, end}` objects, filtered by the same finiteness rules `chunk_words` uses. Its default chunking writes `subtitles.srt` as today, and records the `max_words` it used in `words.json` metadata (`{"max_words": 6, "words": [...]}`).

At render:

- **Highlight style, or a requested words value different from the recorded one, with `words.json` present:** cues are rebuilt from `words.json` and written to `render/subs.srt` (or `render/subs.ass`).
- **`words.json` missing:** fall back to copying `subtitles.srt` and using `outline` style, with a `WARNING` log line naming the missing word timestamps.
- **Default:** copy `subtitles.srt` exactly as today.

### 4. SRT deliverable and burn-in

When subtitles are enabled, the render writes the final caption cues as SRT to `output/<stem>.srt`, beside the MP4, with the same atomic write. With `burn_subtitles=false`, the mix graph uses the `null` video filter (the working tree's path for subtitles off) and no `fontsdir` copy is needed. The SRT is still written.

- `Workspace.output_srt(output_dir)` mirrors `output_path`.
- `done("render")` requires both files when subtitles are enabled. It takes the flag through the same optional `settings` argument that `add-data-graphics` introduces; without it, behaviour is unchanged.
- The existing `--cleanup` and `add-temp-retention` behaviour never touch `output/`.

### 5. API and web

- `CreateJob` gains the optional fields, as `Literal`/`conint(ge=1, le=8)` with `None` defaults. `extra="forbid"` stays.
- `runner.command_for` appends a flag only for fields present in the options, so old jobs and default jobs produce today's command.
- `GET /api/jobs/{id}/subtitles` resolves the job, then `workspace.output_srt`, and returns `FileResponse(media_type="text/plain; charset=utf-8", filename=<stem>.srt)`, or `404`.
- `/api/options` gains a `captions` block with the presets and defaults read from `Settings`.
- **Frontend:**
  - Replace the working tree's single select with a Subtitles fieldset whose controls hide when subtitles are off. Only changed fields are sent: the defaults come from options, and fields equal to the defaults are omitted.
  - Add a caption chip on the idea poster, positioned and styled with CSS classes per style/position/size/colour.
  - Add Download SRT and a settings line on job detail.

## Risks / Trade-offs

- **The highlight ASS diverges visually from the SRT styles.** The ASS header uses the same font, size scale, outline and margins, and a rendering test compares the style lines. Task 7.3 adds a human viewing check.
- **Very fast speech with highlight produces many events.** That is about one event per word, roughly 150 per minute, which is trivial for libass.
- **Top-positioned captions collide with `add-data-graphics` kicker or logo zones.** That change's `layout()` takes the caption position and moves its overlays, and its tests cover all three positions.
- **Bangla word boundaries from Whisper may split mid-word.** Highlight then colours a fragment. This is acceptable for beta. The word list is what Whisper returns, and outline/box are unaffected.
- **Two contributors edit the same files.** The in-progress `subtitles_enabled` work must land first. This change's tasks start by verifying it, and they modify, rather than duplicate, the form select.

## Migration Plan

Additive. Existing jobs have no caption fields, so they produce the same command and video. Existing workspaces without `words.json` render as before; only the highlight style or a changed words value hits the logged fallback. A finished run gains an SRT only when it is re-rendered. `.env.example` gains the new keys, commented out.

## Open Questions

- Should `highlight` become the default for vertical videos? Shorts creators often expect it. It is kept off until the user decides.
