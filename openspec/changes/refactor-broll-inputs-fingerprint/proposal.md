# Proposal

## Why

Whether the B-roll step can be reused on resume depends on the same settings being described identically in three hand-written places:

- `stock_search.broll_inputs()` writes `broll_inputs.json`.
- `Workspace.done("broll")` rebuilds the expected dict from the render options.
- `render.render_fingerprint()` repeats the provider, fallback and AI-generation fields.

If any of them drifts, the stored inputs never match. B-roll then reruns on every resume: it downloads all footage again and, with AI generation on, pays the provider again.

This has already happened once. When visual fallbacks were added, `done("broll")` did not mirror the new fields and every resume rebuilt B-roll. Each new B-roll setting has to be added to all three places, so the bug comes back easily.

## What Changes

- Add one function, `broll_settings(settings)`, that returns every settings-derived B-roll input. It covers the search options, available providers, visual fallbacks, AI generation and the effects marker.
- `broll_inputs(script, settings)` becomes `{"script": script, **broll_settings(settings)}`.
- `render_fingerprint(settings)` builds its `stock_search`, `visual_fallbacks` and `ai_generation` entries from `broll_settings(settings)` instead of repeating the fields. The stored fingerprint keeps exactly its current keys and values, so finished workspaces still match and are not re-rendered.
- `Workspace.done("broll")` stops rebuilding the expected inputs from render options. It receives the B-roll settings from the caller and compares `broll_inputs.json` with `{"script": script, **broll_settings}`.
- Resume is unchanged:
  - A workspace with no `broll_inputs.json` in standard mode without subtle effects still counts as done, as today.
  - Footage, fill clips and cutaways are still checked on disk.
- No change to HTTP routes, the database, job options, CLI flags, `.env` settings or the web app.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This is a pure refactor: the resume and rendering behaviour described by existing specs does not change. The change sets `skip_specs: true`.

## Impact

- **Folders:** only `fast_api/` (Phase 1 allows `fast_api/` and `web/`). No changes in `web/`, `rust_api/` or `laravel_rust_api/`.
- **Code:**
  - `fast_api/pipeline/stock_search.py`: new `broll_settings`, simpler `broll_inputs`.
  - `fast_api/pipeline/render.py`: `render_fingerprint` reuses `broll_settings`.
  - `fast_api/pipeline/workspace.py`: `done()` gains a `broll_options` argument, and the hand-built broll dict is removed.
  - `fast_api/pipeline/cli.py`: passes `broll_options` to `done()`.
- **Tests:**
  - New characterization tests pin the current fingerprint and `broll_inputs` output.
  - Tests that call `done("broll", render_options=…)` (`test_effects.py`, `test_stock_search.py`) pass `broll_options` instead.
- **Compatibility:** existing workspaces keep their stored `broll_inputs.json` and `render_fingerprint.json`. Both must still match after the refactor, so no job re-downloads footage or re-renders because of this change.
- **Coordination:** another agent is working on B-roll (`add-ai-scene-generation`, and possibly `add-coqui-piper-tts-fallbacks`). Apply this change only when no other agent is editing `broll.py`, `stock_search.py`, `render.py` or `workspace.py`.
