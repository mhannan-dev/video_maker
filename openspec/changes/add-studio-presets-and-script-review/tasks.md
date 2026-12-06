# Tasks

## 1. Backend draft route

- [x] 1.1 Split `compose_script(topic, settings, client=None)` out of `pipeline/script_gen.generate_script`. Keep the prompt, validation and retries, and keep `generate_script` writing `workspace.script`. Verify that `tests/test_script_gen.py` still passes unchanged. (2026-12-06: `tests/test_script_gen.py` + `tests/api/test_scripts_api.py`: 39 passed)
- [x] 1.2 Add the `DraftScript` schema and `POST /api/scripts/draft` with the auth, request, response, 409 and fake-mode rules in design.md decision 1. Verify with `tests/api/test_scripts_api.py`:
  - 409 without a key, naming `DEEPSEEK_API_KEY`;
  - 200 with only creator-script fields, and settings carrying duration, language and `effects_mode="off"`;
  - a provider failure gives 409 with no URL in the body;
  - each 422 case;
  - 401 and 403;
  - fake mode is deterministic and never calls the provider.
  - (2026-12-06: 6 new draft tests, 39 passed together with the script-gen tests)

## 2. Web: presets and advanced fold

- [x] 2.1 Add `web/lib/presets.ts` (four presets and `nearestDuration`) and the "Start from a preset" row in `NewVideoForm`. Verify with vitest: the Short preset sets vertical, 15 s, subtle and highlight; an edit after a preset is submitted; Calm picks the nearest allowed length and turns effects and subtitles off. (2026-12-06: vitest `tests/studio.test.tsx`)
- [x] 2.2 Move resolution, frame rate, stock search and unmatched visuals into the folded "Advanced settings" section, which opens by itself for a problem. Verify with vitest that it is closed by default, holds all four controls, and is open when intelligent search is not ready. Update the Playwright tests that use these controls. (2026-12-06: vitest passed; `e2e/studio.spec.ts` opens the fold first)

## 3. Web: script review

- [x] 3.1 Add `components/script-review.tsx` (editable title, narration, keyword, remove scene, discard, `draftProblem`, `cleanDraft`) and the "Review script first" flow in `NewVideoForm`. Verify with vitest:
  - the draft request body is correct;
  - the edited, trimmed script is submitted without a topic;
  - an empty keyword blocks creation with "Give scene 2 a visual keyword.";
  - removing a scene works;
  - a topic edit discards the draft;
  - a draft failure is shown and the topic flow still submits.
  - (2026-12-06: vitest studio, own-media and guide: 89 passed)
- [x] 3.2 Add a Playwright test with the fake API: preset, then review script first, then edit scene 1, then create. The request has no topic, has the edited narration and a vertical format, and the job finishes. (2026-12-06: `npx playwright test e2e/studio.spec.ts e2e/custom-media.spec.ts`. The studio tests passed, including the new one. The custom-media tests failed only without FFmpeg on PATH, and 3 passed with FFmpeg on PATH.)

## 4. Checks

- [x] 4.1 Run `npm run lint`, `npx tsc --noEmit -p .` and `openspec validate add-studio-presets-and-script-review --strict`. (2026-12-06: lint clean, tsc clean, validate valid)
- [ ] 4.2 Human review: in the real studio with a DeepSeek key, draft a Bangla and an English script, edit them, make both videos, and confirm that the narration matches the edits.
