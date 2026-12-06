# Design

## Context

- **The form.** The new-video form is `NewVideoForm` in `web/components/studio.tsx`. All its controls are always visible.
- **Script generation.** `pipeline/script_gen.generate_script(topic, settings, workspace)` asks DeepSeek for a script, validates it (scene count, word target), and writes `script.json` into the job workspace.
- **Creator scripts.** The existing creator-script path (`custom-media`) accepts `script: {title, scenes:[{narration, visual_keyword}]}` on `POST /api/jobs`. That narration is spoken word for word, and the length comes from the script.

## Goals / Non-Goals

**Goals:**
- Fewer decisions before a first video, without removing any option.
- Let a creator catch script mistakes before any footage, voice or render work.
- Reuse the existing job contract. The only new HTTP surface is the draft route.

**Non-Goals:**
- Saving settings in the browser, or user-defined presets.
- Regenerating one scene, or AI rewriting of edited text.
- Pausing a running job for review. Clip review is a separate change (`add-clip-review`).

## Decisions

### 1. `POST /api/scripts/draft` (frozen-contract description)
- **Auth:** session cookie `vm_session` plus the CSRF header, the same as `/api/scripts/split`.
  - No session: `401`.
  - Bad or missing CSRF: `403`.
- **Request** (JSON, unknown fields rejected):
  - `topic`: string, 1 to 5000 characters after trimming, and at most `min(5000, floor(duration × 40))`.
  - `duration`: number, default 15, within the job duration limits.
  - `language`: `"bn"`, `"en"` or `null`.
- **Responses:**
  - **200:** `{"title": string ≤200, "scenes": [{"narration": string ≤2000, "visual_keyword": string ≤60}]}`, 1 to 40 scenes. Model-only fields such as `key_text` are dropped, so the result is a valid `CreatorScript`.
  - **422:** the standard field-error format (`detail[].loc`, for example `["body","topic"]`).
  - **409** `{"detail": "Script drafting needs DEEPSEEK_API_KEY. Write your own script instead."}` when the key is missing.
  - **409** `{"detail": "The script could not be drafted. Try again or write your own script."}` for any generation failure. The provider error is logged redacted and never returned.
- **Fake mode** (`VIDEO_UI_FAKE_PIPELINE=1`): a deterministic draft with the minimum scene count for the duration. No provider is called.
- **Settings:** the drafting settings are `Settings.load(.env)` with `target_duration`, `language` and `effects_mode="off"` replaced. Effects fields would be dropped anyway, so they are not requested.
- **Alternative considered:** a job that pauses after the script step. Rejected because it needs a new job status, resume rules and a migration. The creator-script path already does the rest.

### 2. `compose_script` split
`generate_script` becomes `compose_script(topic, settings, client=None) -> script` plus a write to `workspace.script`. The prompt, validation and retries are unchanged. The route and the pipeline therefore make identical drafts.

### 3. A reviewed script is a creator script
- **On submit:** the form sends `script: cleanDraft(draft)` (trimmed) and no `topic`, and keeps every other option.
- **What changes for the job:** it follows the custom-media path. Narration is word for word, the length is set by the script, and the script step is not re-run.
- **Effects:** key text and cutaway keywords are not generated for creator scripts today. This is accepted, and a later change can add them.
- **Length control:** while a draft is shown, the duration radios are replaced by "Set by your script.", the same as for own scripts.
- **Draft lifetime:** a topic edit discards the draft, because it no longer matches.
- **Own script wins:** when "Write your own script" is on, the review button is hidden, because the topic box is hidden too.

### 4. Presets are client-side defaults
- **Where they live:** presets are static data in `web/lib/presets.ts`.
- **What a preset sets:** form state only. The job request shape is unchanged, so the server needs no preset concept and no business rule moves into the frontend.
- **Limits:** the server still validates every value. `nearestDuration` and the offered-canvas check keep a preset from choosing a value the server would reject.

### 5. Advanced fold
- **Markup:** `<details className="advanced-settings">` holds resolution, frame rate, stock search and unmatched visuals.
- **Open state:** `open = userOpened || problem`. `problem` covers intelligent search not ready, or server errors for `stock_search_mode` or `frame_rate`, so a hidden error can't block the creator.
- **What stays visible:** voice, music, effects, canvas, length and subtitles, because they shape every video.

## Risks / Trade-offs

- [Reviewed videos lose key-text and cutaway effects] → Documented above. The subtle zoom and fades still apply.
- [Each draft costs one DeepSeek call] → Drafting is optional and runs only on a click. Nothing is saved, so a discarded draft costs only that call.
- [Playwright tests that touch advanced controls must open the fold first] → Updated in `e2e/studio.spec.ts`.

## Migration Plan

- No data migration. Existing jobs and requests are unchanged.
- Rollback: revert the web and route changes. `compose_script` is behaviour-neutral.
