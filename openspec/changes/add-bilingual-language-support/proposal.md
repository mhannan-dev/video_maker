# Proposal

## Why

The product's primary target is Bangla and English videos, but language is effectively English-only today:

- The video language comes from `.env` (`LANGUAGE`), not from the job, so every video in the studio uses the same language (`app/main.py` copies `settings.language` into each job).
- Language and voice are chosen independently. A user can pick a Bangla Edge voice and get an English script, or the reverse, and nothing catches it.
- ElevenLabs voices are mostly multilingual, so the language actually spoken depends on the model (and optionally `language_code`), not the voice. The default model `eleven_multilingual_v2` may not support Bangla at all, and the pipeline never checks.
- Language is a free-text name ("Bangla", "English"). Only the exact word "Bangla" maps to Whisper's `bn`; "Bengali" or "বাংলা" silently break transcription.
- Script sizing assumes 150 words per minute for every language, which over-sizes Bangla narration.
- No Bangla-capable font ships in `assets/fonts/` and the default subtitle font is Arial, so Bangla subtitles render with an unpredictable fallback font or missing glyphs.
- Output file names drop all Bangla characters, so every Bangla video is named `..._video.mp4`.

## What Changes

- A single **language registry** (`pipeline/languages.py`) with two supported codes, `bn` and `en`. Each entry holds the display name, the prompt wording, the Whisper code, accepted voice locales, default voices, a default subtitle font and a words-per-minute rate. Everything else reads language facts from here.
- **Bangla by default**: the built-in default language is `bn`, standard Bangladeshi Bangla (শুদ্ধ বাংলা). English is chosen per job on the form, or set as the install default with `LANGUAGE=en`.
- **Per-job language**: `CreateJob` gains `language: "bn" | "en"` (default from config). The runner passes `--language <code>`; the CLI accepts codes and the legacy names ("English", "Bangla", "Bengali") for compatibility.
- **Language-aware voice catalog**: `GET /api/options` returns voices for both providers in one shape: `{provider, voice_id, label, locale, languages[], gender, models[]}`.
  - Edge: language from the voice `Locale` (`bn-BD` → `bn`).
  - ElevenLabs: languages from the voice's `verified_languages` when present, otherwise marked `multilingual`; model languages from `GET /v1/models`, cached.
- **Server-side validation** on job creation: the voice must support the job language (or be multilingual), and for ElevenLabs the configured model must list the language. Mismatches return `422` naming the field.
- **Explicit language at synthesis**: ElevenLabs requests send `language_code` when the model supports language enforcement; Edge voices must match the job locale.
- **Bangla text preparation** before TTS: Bangla and ASCII digits, `৳`, percentages and years are expanded to Bangla words using the lakh/crore system. The script stays unchanged; only the text sent to TTS is normalised.
- **Spoken-language check**: after the voiceover, the first 30 s is checked with Whisper language detection. A mismatch fails the voiceover step with a clear error before render time is spent. It can be turned off with `VERIFY_TTS_LANGUAGE=false`.
- **Per-language script sizing and prompt**: words per minute comes from the registry (Bangla starts at 110 and is calibrated during apply). The Bangla prompt asks for standard Bangladeshi Bangla, numbers written for speech, and English visual keywords.
- **Bangla fonts**: an OFL Bangla font family ships in `assets/fonts/`, and the subtitle font defaults per language. Preflight fails a Bangla job when no Bengali-capable font is available.
- **Bangla-safe file names**: `slugify()` transliterates Bangla to ASCII so names stay readable; it falls back to the job ID, never to a shared constant.
- **UI**: the new-video form asks for language first, then provider, then a voice list filtered to that language.

Out of scope (separate changes):
- Subtitles built from the script text plus TTS word timings instead of Whisper transcription (`add-script-aligned-subtitles`).
- Mixed-language (code-switched) narration controls, dialect choice beyond voice locale, pronunciation dictionaries, more languages.
- Dual-language projects (one timeline, two voice tracks).

## Capabilities

### New Capabilities
- `language-support`: the language registry, accepted codes and aliases, voice/model language resolution, Bangla TTS text normalisation and the spoken-language check.

### Modified Capabilities
- `script-generation`: language from the job, per-language words per minute and prompt.
- `voiceover`: voice must match the job language; ElevenLabs model and `language_code`; normalised text; language check.
- `subtitles`: transcription language from the registry code.
- `video-rendering`: per-language default subtitle font; Bangla-safe output names.
- `video-jobs`: language is a job option.
- `web-api`: `language` on job creation; language-aware options; validation.
- `web-ui`: language picker and filtered voice list.

## Impact

- Backend: new `fast_api/pipeline/languages.py` and `fast_api/pipeline/text_normalize.py`; changes to `config.py`, `cli.py`, `script_gen.py`, `tts.py`, `subtitles.py`, `render.py`, `workspace.py`, and `app/schemas.py`, `app/main.py`, `app/options.py`, `app/runner.py`.
- Frontend: `web/components/studio.tsx`, `web/lib/types.ts`, `web/lib/api.ts` and their tests.
- Assets: Bangla font files (OFL) and their licence text in `assets/fonts/`.
- Config: `LANGUAGE` accepts `bn`/`en` (old names still work) and defaults to `bn`; `.env.example` ships `LANGUAGE=bn`. An existing `.env` that says `LANGUAGE=English` keeps English until the operator changes it; new `VERIFY_TTS_LANGUAGE`; `SUB_FONT` becomes an override rather than the only default.
- External calls: one cached `GET /v1/models` per day when ElevenLabs is configured; no extra Edge calls.
- Existing jobs: jobs without `options.language` are treated as the configured default, so history and resume keep working.
- Depends on `build-faceless-video-pipeline` and `add-web-ui`. Works alongside `add-postgres-job-store` (language lives in the job options JSON; no migration needed) and `add-saas-auth-tenancy`.
