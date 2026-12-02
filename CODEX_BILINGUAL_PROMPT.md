Implement the OpenSpec change `add-bilingual-language-support` in this repository. It makes Bangla (`bn`) and English (`en`) first-class video languages: the language is chosen per job, voices and ElevenLabs models are checked against it, Bangla numbers are prepared for speech, the spoken language is verified after the voiceover, and Bangla subtitles and file names render correctly. The plan is written and reviewed. Build exactly what it describes.

## Read these first (source of truth)

1. `openspec/changes/add-bilingual-language-support/proposal.md`: scope, out-of-scope items and impact
2. `openspec/changes/add-bilingual-language-support/specs/*/spec.md`: every `#### Scenario` is an acceptance test. Eight files: `language-support` (new), `script-generation`, `voiceover`, `subtitles`, `video-rendering`, `video-jobs`, `web-api`, `web-ui`
3. `openspec/changes/add-bilingual-language-support/design.md`: the language registry, unified voice catalog, validation order, ElevenLabs handling, text normalisation rules, spoken-language check, fonts, slugs, migration
4. `openspec/changes/add-bilingual-language-support/tasks.md`: the ordered checklist you will execute
5. Existing code you build on:
   - `fast_api/pipeline/config.py` (`Settings`, `_coerce_value`, `load()`)
   - `fast_api/pipeline/cli.py` (`parser()`, `settings_overrides()`, `preflight()`, `run_pipeline()`)
   - `fast_api/pipeline/script_gen.py`, `tts.py`, `subtitles.py`, `render.py`, `workspace.py` (`slugify()`, `output_path()`)
   - `fast_api/app/schemas.py` (`CreateJob`), `app/main.py` (`create_job`, `get_options`), `app/options.py` (`OptionService`), `app/runner.py` (`command_for()`)
   - `fast_api/tests/fixtures/fake_pipeline.py`
   - `web/components/studio.tsx` (`NewVideoForm`, `JobView`, `HistoryTable`), `web/lib/types.ts`, `web/lib/api.ts`, `web/tests/*`, `web/e2e/studio.spec.ts`
   - `.env.example`, `README.md`

Do not archive any change.

## Project layout and environment

- **Layout:**
  - All Python code is in `fast_api/`: `pipeline/`, the FastAPI app `app/`, `tests/` and `main.py`.
  - The Next.js frontend is in `web/`.
  - Run data is at the repo root: `.env`, `assets/` (`bgm/`, `fonts/`, `temp/`) and `output/`.
- **OS:** Windows 11, PowerShell. Python venv: `.venv\Scripts\python.exe` at the repo root.
- **Backend tests:** from `fast_api/`: `cd fast_api; ..\.venv\Scripts\python.exe -m pytest`. Keep the suite green.
- **Frontend checks:** from `web/`: `npm test`, `npm run build`, `npx playwright test` (needs ports 8000 and 3000 free).
- **Launcher:** `.\run.ps1` starts the web studio, `.\run.ps1 cli <args>` runs the CLI. `VIDEO_UI_FAKE_PIPELINE=1` gives an offline demo.
- **Secrets:** `.env` holds real API keys. Never print, log or commit them. Add new settings to `.env.example` only. Never edit `.env` unless the user asks.
- **Uncommitted work:** the working tree has uncommitted changes in about 30 files. Do not reset, stash, check out or revert anything. Always read the current file from disk before editing it and build on what is there.

## Coordination with other changes

- `add-saas-auth-tenancy` is in progress: `app/main.py` already uses `current_auth` and `require_csrf`, and jobs are scoped by `workspace_id`. Keep every new or changed endpoint behind the same dependencies (`current_auth` for reads, `require_csrf` for writes). Do not change auth, sessions or tenancy code.
- `add-postgres-job-store` is applied: job options are stored as JSON in Postgres. Store `language` inside the job's options. No migration and no new column.
- `add-clip-review` and `add-temp-retention` may be applied later. Don't touch their areas (`broll.py` candidates, the runner pause logic, retention).

## How to work

- Work through `tasks.md` in order. Tick a task (`- [ ]` → `- [x]`) only after its stated verification passes. Write tests in the same group as the code.
- After each group, run the full `pytest` from `fast_api/`. After group 6, also run `npm test` and `npm run build` from `web/`. Fix failures before moving on.

## Key constraints

- **The job language is the source of truth.** Never infer the language from the voice. Language comes from the request, or else from `Settings.language`. Voices and models are filtered and validated against it.
- **One registry.** Every language fact lives in `fast_api/pipeline/languages.py`: the code, aliases, Whisper code, voice locales, Edge default voice, words per minute and default font. No other module may compare against `"bangla"`, `"English"` or similar strings. Remove the current `"bn" if language.lower() == "bangla"` logic in `subtitles.py`.
- **Backward compatibility.**
  - `LANGUAGE=English`, `LANGUAGE=Bangla` and `--language Bengali` must keep working via aliases.
  - Jobs whose options have no `language` resolve to the configured default when listed, shown or resumed.
  - Existing English behaviour must not change. English prompts, the 150 wpm sizing, Edge defaults and subtitle styling all stay identical, so existing tests that assert them keep passing.
- **Validation before any paid call.** Voice/language/model mismatches return `422` from `POST /api/jobs`, with the field names from the `web-api` spec, and fail in CLI `preflight()` before any DeepSeek, stock or TTS request. Never put provider error bodies or API keys in a response or a log. Use `redact()`.
- **ElevenLabs facts must be verified, not guessed.** The design leaves three points to check against the current ElevenLabs API documentation:
  - the `verified_languages` shape in `GET /v2/voices`
  - the `languages` shape in `GET /v1/models`
  - which models accept `language_code`

  If you can reach the docs, cite the page in a code comment next to the constant or parser. If you cannot, be conservative:
  - make the `language_code` model set **empty**, so `language_code` is never sent
  - treat any missing field as "unknown", never "unsupported"
  - write tests for both the present and the absent shape
  - report what you could not confirm
- **Text normalisation affects only what is sent to TTS.** `script.json`, subtitles and the UI keep the original narration. `for_tts()` is a pure function with table-driven tests. Correct Bangla number words matter; if you are unsure of a word form, add it as a test case and list it in the report for the user to confirm.
- **Spoken-language check.**
  - Use Whisper's own `detect_language` on at most the first 30 s.
  - Threshold 0.6.
  - Write the result to `voice_check.json` and skip the check on resume when that file exists.
  - If Whisper is not installed, log a warning and continue.
  - `VERIFY_TTS_LANGUAGE=false` turns it off.
  - The `Finished step voiceover` / `Step voiceover failed` log contract must not change, so the runner keeps parsing progress.
- **Edge voice list once per step.** Fetch the voice list once per step instead of once per scene, and pass it in. Keep the existing retry behaviour.
- **Fonts.**
  - Add Noto Sans Bengali (OFL) font files and `OFL.txt` to `assets/fonts/`. Get them from the official `notofonts` / Google Fonts sources only.
  - If you cannot download them, write the code and tests using a test font fixture or a skipped test, leave the asset part of task 5.2 unticked, and tell the user exactly which files to place where.
  - Add `fontTools` to `fast_api/requirements.txt`, pinned with a range like the other entries.
- **Shaping test (5.3).**
  - Generate the reference frame from a render you have visually checked: conjuncts joined, vowel signs in the right place.
  - Commit it under `fast_api/tests/fixtures/`.
  - Compare with a tolerance, not byte equality.
  - If FFmpeg lacks libass, skip with a clear reason.
  - If the render shows broken shaping (separated conjuncts, misplaced `ি`/`ে`), do not commit that frame as the reference. Report it: the user's FFmpeg build needs libass with HarfBuzz.
- **Slugs.** ASCII only, using today's rules after transliteration. An empty slug falls back to the run's unique identifier, never the shared constant `video`. Existing English output names must be unchanged.
- **API shape migration.** Add the new option fields first. Move the UI to them, then remove the old `voices` / `tts_providers[].voices` fields in the same change, updating both backend and frontend tests. Don't leave both shapes in place.
- **UI.**
  - Order the form fields: language, then provider, then voice.
  - Label the languages "বাংলা (Bangla)" and "English".
  - Changing the language selects that language's default voice.
  - When ElevenLabs has no model supporting the language: show a warning naming the model, disable submit, and keep the form keyboard-accessible.
  - Show the language on the job page and in history.
  - Follow the existing component style in `studio.tsx`. No new UI libraries.
- **Fake pipeline.** `tests/fixtures/fake_pipeline.py` must accept and honour `--language`, so the Playwright demo can show a Bangla job without API calls.
- **Dependencies.** Only `fontTools` (backend). No new frontend packages.
- **OpenSpec files.** Don't edit anything under `openspec/` except:
  - the checkboxes in `openspec/changes/add-bilingual-language-support/tasks.md`
  - the calibration notes that task 7.1 asks you to add to its `design.md`

## Tasks 7.1–7.2 (real calibration)

These use the user's real API keys and cost DeepSeek and stock-API calls.
- Run the Edge TTS calibration (three 60 s Bangla videos), since Edge has no per-character cost.
- Run an ElevenLabs Bangla video **only** if `.env` has an ElevenLabs key and a model that supports Bangla is configured. Otherwise skip that part and say so.
- Record the narration word count, the measured voiceover duration and the implied words per minute for each video.
- Set `bn.words_per_minute` to the median, rounded to the nearest 5, and add the table to `design.md`.
- For 7.2, check each output:
  - extract three frames that contain subtitles and look at them for shaping
  - confirm the spoken-language check passed
  - confirm the file name is transliterated
  - spot-check that numbers were spoken as words, using the TTS input you log at debug level

If you cannot run these safely, leave 7.1 and 7.2 unticked and say why.

## When the plan is wrong or unclear

If a scenario can't be met as written, or the design conflicts with the existing code, don't silently change behaviour. Implement the closest faithful version, leave the task unticked, and report the conflict with a suggested change to the spec or design.

## Final report

- Ticked and unticked tasks, with the reason for each unticked one
- The last lines of the full `pytest`, `npm test`, `npm run build`, `npx playwright test` and `openspec validate add-bilingual-language-support --strict`
- ElevenLabs findings: which API fields and models you confirmed (with doc links), and what you left conservative
- Calibration table (video, voice, words, seconds, wpm) and the chosen `bn.words_per_minute`
- The shaping result: whether Bangla subtitles rendered correctly with the user's FFmpeg, with the reference frame path
- Any Bangla number words you were unsure of, for the user to confirm
- What the user should do next:
  - optionally set `LANGUAGE=bn` or `en` in `.env`
  - optionally set `ELEVENLABS_MODEL_ID_BN` to a Bangla-capable model
  - then `.\run.ps1` and create a Bangla video from the studio
