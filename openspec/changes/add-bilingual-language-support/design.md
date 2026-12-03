# Design

## Context

See proposal.md for why. How the current code handles language:
- `pipeline/config.py`: `Settings.language: str = "English"`, free text, loaded from `.env` or `--language`.
- `app/main.py` `create_job`: stores `settings.language` (global), not a request field. `CreateJob` has no language.
- `app/options.py`: Edge voices are listed as `{name, locale, gender}`; ElevenLabs voices as `{name: voice_id, label, locale: labels.language or "Multilingual", gender}`. No model information.
- `pipeline/script_gen.py`: `word_target = duration * 150 / 60`; prompt says "Write narration in {language}".
- `pipeline/tts.py`: Edge checks only that the voice exists; ElevenLabs posts `{text, model_id}`.
- `pipeline/subtitles.py`: `"bn" if language.lower() == "bangla" else language.lower()`.
- `pipeline/render.py`: `SUB_FONT` default `Arial`; fonts copied from `assets/fonts/` (empty today).
- `pipeline/workspace.py` `slugify()`: keeps `[a-zA-Z0-9]` only.

## Goals / Non-Goals

**Goals:** language is chosen once per job and is never guessed from the voice; voice, model and language are checked against each other before any paid API call; Bangla video works end to end (script length, voice, readable subtitles, file name); existing jobs and `.env` files keep working.

**Non-Goals:** script-aligned subtitles, code-switching controls, pronunciation dictionaries, languages beyond `bn`/`en`, a dual-language timeline.

## Decisions

### The job language is the source of truth, not the voice
ElevenLabs voices are multilingual: the same voice speaks Bangla or English depending on the model, the text and `language_code`. Inferring language from a voice would be wrong for them. So the language is an explicit job option, and voices are filtered and validated against it.
*Alternative:* derive language from the Edge voice locale. Rejected: it does not work for ElevenLabs and makes the UI order backwards.

### Bangla is the default language

The built-in default for `Settings.language` is `bn`. Narration is standard Bangladeshi Bangla (শুদ্ধ বাংলা, not regional dialect or Kolkata usage), with English as a per-job choice. The form opens on Bangla and lists English as the other option.

- `TTS_VOICE` is a default only for the language its locale belongs to. `TTS_VOICE=en-US-AriaNeural` is the English default. A `bn` job without a voice uses the registry default `bn-BD-NabanitaNeural`, rather than being rejected for a locale mismatch. The same rule applies the other way round.
- `GET /api/options` returns `default_language` and a default voice per language, so the form can switch languages without guessing.
- Upgrading: an operator `.env` that already says `LANGUAGE=English` keeps English, because configuration wins over the built-in default. The README tells operators to set `LANGUAGE=bn` (or delete the line) to switch.
- Old web jobs keep their stored language. Before this change, `create_job` stored `settings.language` (for example "English"), which resolves through the alias table, so resumed history doesn't silently switch to Bangla.

### Language registry
```python
# pipeline/languages.py
@dataclass(frozen=True)
class Language:
    code: str            # "bn" | "en" (ISO 639-1)
    name: str            # "Bangla" | "English"
    prompt_name: str     # wording used in the script prompt
    whisper: str         # Whisper language code
    locales: tuple       # voice locales accepted, e.g. ("bn-BD", "bn-IN")
    edge_default: str    # "bn-BD-NabanitaNeural" | "en-US-AriaNeural"
    words_per_minute: int  # bn: 110 (calibrated in task 6.2), en: 150
    font: str            # family name of the default subtitle font
    aliases: tuple       # ("bangla", "bengali", "বাংলা") | ("english",)

def resolve(value: str) -> Language  # code or alias, case-insensitive; ValueError otherwise
```
`Settings.language` stores the resolved code. `--language` and `LANGUAGE` accept codes or aliases, so existing `.env` files with `LANGUAGE=English` keep working.

### Unified voice catalog
`app/voices.py` (new) builds:
```json
{"provider":"edge","voice_id":"bn-BD-NabanitaNeural","label":"Nabanita",
 "locale":"bn-BD","languages":["bn"],"gender":"Female","models":[]}
{"provider":"elevenlabs","voice_id":"…","label":"…","locale":"",
 "languages":["multilingual"],"gender":"…","models":[]}
```
- Edge: `languages = [Locale.split("-")[0]]`, kept only when that code is in the registry. Other Edge voices are hidden from the studio (the CLI still accepts any Edge voice for English jobs).
- ElevenLabs voices: `GET /v2/voices`. When a voice has `verified_languages`, `languages` is the set of their `language` codes and `models` the set of `model_id`s; otherwise `["multilingual"]`.
- ElevenLabs models: `GET /v1/models`, cached 24 h with the voices (same key-hash cache as today). Kept: `model_id`, `can_do_text_to_speech`, `languages[].language_id`, and whether the model supports `language_code` (see below).
- Field names are taken from the ElevenLabs API docs at apply time. If a field is missing from a response, treat the information as unknown, not as unsupported, and log once.

`GET /api/options` returns `languages: [{code, name}]`, `default_language`, voice lists per provider in this shape, and `elevenlabs_models: [{model_id, languages}]`. The old fields (`voices`, `tts_providers[].voices`) stay until the UI is migrated, then are removed in the same change.

### Validation (server, before enqueue)
In `create_job`, after schema validation:
1. `language = body.language or settings.language`.
2. Find `(provider, voice)` in the catalog. Unknown voice → `422 voice`. If the catalog is unavailable (offline), allow only the configured default voice for the language.
3. Edge: `language in voice.languages`, else `422 voice: "This voice speaks <locale>, not <language>"`.
4. ElevenLabs: voice languages contain the language or `multilingual`; and the model (`ELEVENLABS_MODEL_ID`, or a per-language override `ELEVENLABS_MODEL_ID_BN`) lists the language when model data is known. Otherwise `422 tts_provider` naming the model.
5. When `body.voice` is omitted, use the registry default for Edge, or the configured ElevenLabs voice.

The CLI runs the same checks in `preflight()` using `pipeline/languages.py` and an offline-safe subset (registry locale match for Edge; model check only when cached data exists in the workspace).

### Synthesis
- Edge: unchanged API. `voice` must have a locale in `Language.locales`; checked in `_synthesize` using the voice list it already fetches. That list is fetched once per run instead of once per scene.
- ElevenLabs: payload `{text, model_id}` plus `language_code: <code>` when the model supports language enforcement. Which models do is read from the API docs at apply time and kept as a constant set in `tts.py` with a test; sending it to a model that rejects it would fail with 400/422, so the set must be conservative.
- Text sent to TTS goes through `text_normalize.for_tts(text, language)`. The scene audio file names and `durations.json` are unchanged.

### Bangla text normalisation (`pipeline/text_normalize.py`)
For `bn` only; `en` returns the text unchanged.
- Bangla digits `০–৯` and ASCII digits with lakh/crore grouping (`১,২৫,০০০`, `125000`) → words (`এক লাখ পঁচিশ হাজার`).
- Decimals (`৩.৫` → `তিন দশমিক পাঁচ`), percent (`২০%` → `বিশ শতাংশ`), `৳N` → `N টাকা`.
- Four-digit numbers between 1000 and 2100 standing alone are read as years (`২০২৬` → `দুই হাজার ছাব্বিশ`).
- Anything not matched is left as is. Pure function, table-driven tests.

### Spoken-language check
After `voiceover()`, when `VERIFY_TTS_LANGUAGE` is true (default) and Whisper is importable:
- load the configured Whisper model (already a dependency), run `detect_language` on the first 30 s of `voiceover.wav`;
- if the top language is not `Language.whisper` and its probability is ≥ 0.6, fail the step: `Voiceover language check failed: expected bn, detected en (0.92)`;
- if Whisper is not installed, log a warning and continue.
This costs a few seconds and catches the expensive case (wrong-language voice reaching render). The check result is saved in `durations.json`'s sibling `voice_check.json` so resume does not repeat it.

### Script sizing and prompt
- `word_target = duration * Language.words_per_minute / 60`; the ±30% tolerance stays.
- Bangla prompt additions: write in standard Bangladeshi Bangla (চলিত ভাষা), write numbers as they should be spoken, keep `visual_keyword` in English (stock search is English-only), no English sentences in narration unless the topic needs a term.
- Word counting splits on whitespace for both languages (Bangla uses spaces between words), so the validator is unchanged.

### Fonts
- Ship Noto Sans Bengali (OFL) variable or Regular+Bold in `assets/fonts/` with `OFL.txt`. Default `Language.font` for `bn` is its family name; for `en` it stays as today's default unless `SUB_FONT` is set.
- `SUB_FONT` in `.env` remains a global override; a new optional `SUB_FONT_BN` overrides only Bangla.
- Preflight for a `bn` job with subtitles: at least one font file in `assets/fonts/` must contain Bengali glyphs (check with `fontTools` cmap for U+0995 "ক"). Otherwise fail with a message naming the folder.
- Correct shaping depends on FFmpeg's libass being built with HarfBuzz. The render test (task 5.3) renders a known conjunct string and compares against a reference frame; the README documents the FFmpeg build requirement.

### File names
`slugify()` transliterates Bengali characters to ASCII using a small built-in table (consonants, vowels, signs; conjuncts follow from the hasanta rule), then applies today's ASCII rules. If the result is empty, the caller uses the run's unique suffix or job ID, never the constant `video`.

## Risks / Trade-offs

- ElevenLabs language data is incomplete for many voices → treated as `multilingual`, so the model check plus the spoken-language check carry the safety. Accepting this rather than blocking most voices.
- Whisper `detect_language` on `base` can misread short or noisy audio → the 0.6 probability threshold plus the off switch. A false failure costs one resume with the check off.
- Edge TTS is an unofficial service; this change does not address that. A later change can add Azure Speech with the same catalog shape.
- 110 wpm for Bangla is a starting value. Task 6.2 calibrates it with real Edge and ElevenLabs output.

## Migration

- `.env`: `LANGUAGE=English` / `Bangla` keep working via aliases. Suggested new value: `LANGUAGE=en`.
- Jobs without `options.language` resolve to the configured default when listed or resumed.
- No database migration: language is stored inside the job's options JSON.
