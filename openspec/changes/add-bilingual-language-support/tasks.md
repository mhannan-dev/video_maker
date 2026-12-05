# Tasks

## 1. Language registry and configuration

- [x] 1.1 Create `fast_api/pipeline/languages.py` with the `Language` dataclass, the `bn` and `en` entries from design.md and `resolve()` (codes and aliases, case-insensitive, `ValueError` listing `bn`/`en`); tests for every alias, unknown values and whitespace; verify `cd fast_api; pytest tests/test_languages.py` passes
- [x] 1.2 Make `Settings.language` store the resolved code (default `bn`), accept legacy names from `.env` and `--language`, and add `VERIFY_TTS_LANGUAGE` (bool, default true), `SUB_FONT_BN` and `ELEVENLABS_MODEL_ID_BN` (optional); update `.env.example` to `LANGUAGE=bn` and remove the hard-coded English `TTS_VOICE` (an unset voice means the language's registry default); make `TTS_VOICE` apply only to the language its locale belongs to; tests for precedence and legacy values; verify `pytest tests/test_config.py tests/test_cli.py` passes

## 2. Text normalisation and file names

- [x] 2.1 Create `fast_api/pipeline/text_normalize.py` with `for_tts(text, language)`: Bangla/ASCII digits, lakh/crore grouping, decimals, `%`, `৳`, years 1000–2100; `en` returns text unchanged; table-driven tests (at least 30 cases, including 0, 100, 101, 1,00,000, 1,00,00,000, 3.5, 20%, ৳500, 2026, numbers inside words left alone); verify `pytest tests/test_text_normalize.py` passes
- [x] 2.2 Add Bengali-to-ASCII transliteration to `slugify()` and make empty slugs fall back to the run's unique identifier; tests for `ঢাকার যানজট`, mixed Bangla-English titles, and an all-symbol title; verify `pytest tests/test_workspace.py` passes

## 3. Script generation

- [x] 3.1 Use `Language.words_per_minute` and `Language.prompt_name` in `generate_script()`; add the Bangla prompt rules (standard Bangladeshi Bangla, numbers as spoken, English visual keywords); tests asserting the prompt text and word targets for both languages; verify `pytest tests/test_script_gen.py` passes

## 4. Voiceover

- [x] 4.1 Edge: fetch the voice list once per step, reject a voice whose locale is not in `Language.locales`, default to `Language.edge_default` when no voice is set; tests for the call count, mismatch error text and default; verify `pytest tests/test_tts.py` passes
- [x] 4.2 ElevenLabs: choose the model (per-language override first), fail before any request when cached model data shows no support, send `language_code` only for the documented enforcement models (constant set checked against the current ElevenLabs API docs and cited in a code comment); tests with mocked HTTP for each case; verify tests pass
- [x] 4.3 Pass narration through `for_tts()` before both providers; tests that the TTS call receives normalised text while `script.json` is unchanged; verify tests pass
- [x] 4.4 Add the spoken-language check after `voiceover()`: Whisper `detect_language` on the first 30 s, threshold 0.6, result saved to `voice_check.json`, skipped on resume when present, warning when Whisper is missing, off with `VERIFY_TTS_LANGUAGE=false`; tests with a mocked detector for pass, fail, low-confidence and missing-Whisper cases; verify tests pass

## 5. Subtitles and rendering

- [x] 5.1 Use `Language.whisper` in `transcribe()`; tests for `bn`, `en` and legacy names; verify `pytest tests/test_subtitles.py` passes
- [x] 5.2 Add Noto Sans Bengali (OFL) and `OFL.txt` to `assets/fonts/`; choose the subtitle font from `SUB_FONT_BN`/`SUB_FONT`/`Language.font`; add a preflight check for a font with U+0995 (using `fontTools`, added to `requirements.txt`) for `bn` jobs with subtitles; tests for font selection and the preflight failure; verify `pytest tests/test_render.py tests/test_cli.py` passes
- [ ] 5.3 Add a render integration test that burns `ক্ষমতা ও স্বাস্থ্য` into a 1 s clip and compares a frame with a committed reference image (tolerance-based); skip with a clear reason when FFmpeg lacks libass; document in the README that libass must be built with HarfBuzz; verify `pytest tests/test_render_integration.py` passes. All 15 integration cases skipped in this environment, so the render comparison remains unconfirmed.

## 6. API, runner and UI

- [x] 6.1 Create `fast_api/app/voices.py` building the unified catalog for Edge and ElevenLabs (verified languages, models from `GET /v1/models`, 24 h cache keyed by API-key hash, unknown fields treated as unknown); extend `GET /api/options` with `languages`, `default_language`, the new voice shape and `elevenlabs_models`; tests with fixture responses, including missing fields and an unreachable service; verify `pytest tests/api` passes
- [x] 6.2 Add `language: Literal["bn","en"] | None` to `CreateJob`; validate voice/model against language in `create_job` and return the `422` errors from the spec; store `language` in job options; runner passes `--language <code>` (old jobs fall back to the configured default); tests for each spec scenario; verify `pytest tests/api` passes
- [x] 6.3 UI: language select first (Bangla / English), voice list filtered by language, default voice on change, ElevenLabs model warning with submit disabled, language shown on the job page and history; update `types.ts`/`api.ts`, then remove the old option fields from the API and the UI together; component tests for each spec scenario; verify `cd web; npm test; npm run build` pass
- [ ] 6.4 Extend the Playwright demo flow with a Bangla job (Bangla topic, Bangla voice) and check the language appears on the job page; make the fake pipeline honour `--language`; verify `npx playwright test` passes

## 7. Calibration, docs and verification

- [ ] 7.1 With real keys, generate three 60 s Bangla videos with Edge (`bn-BD-NabanitaNeural`, `bn-BD-PradeepNeural`) and, if available, one with an ElevenLabs model that supports Bangla; record narration word counts and measured durations, set `bn.words_per_minute` to the measured median, and note the results in design.md
- [ ] 7.2 Watch each calibration video: confirm the spoken language, correct number reading, readable Bangla subtitles with joined conjuncts, and a transliterated file name; record findings
- [ ] 7.3 README: choosing the language, Bangla voices, ElevenLabs model requirements, `VERIFY_TTS_LANGUAGE`, `SUB_FONT_BN`, the bundled font licence, and the FFmpeg/libass requirement; verify the documented commands run as written
- [ ] 7.4 Run the full `pytest`, `npm test`, `npm run build` and `openspec validate add-bilingual-language-support --strict`; verify all pass

## Workflow follow-up

- Archive after `build-faceless-video-pipeline` and `add-web-ui` (this change MODIFIES `script-generation`, `voiceover`, `subtitles` and `video-rendering`, and ADDs to `video-jobs`, `web-api` and `web-ui`).
- Next change: `add-script-aligned-subtitles` (subtitle text from the script, timings from TTS word boundaries or ElevenLabs timestamps; Whisper only for user-recorded audio).
