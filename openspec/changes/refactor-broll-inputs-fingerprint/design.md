# Design

## Context

See proposal.md for the motivation. These are the current facts that constrain the approach:

- **Render fingerprints are compared whole.** `Workspace.render_matches()` compares the stored `render_fingerprint.json` with `render_fingerprint(settings)` using dict equality. Any added, removed or renamed key makes every finished workspace look stale, and the next resume re-renders it.
- **The fingerprint has no script.** `broll_inputs(script, settings)` includes the script. `render_fingerprint(settings)` takes settings only.
- **`done()` has several callers.**
  - `pipeline/cli.py` passes `render_options=render_fingerprint(settings)` for every step.
  - `app/jobs.py` and the fake pipeline call `done(step, output_dir)` with no options, only to show step status.
  - Tests call `done("broll", …, render_options=…)` directly.
- **When inputs are compared today.** The B-roll check runs only if `broll_inputs.json` exists, or if search mode is intelligent, or if effects are subtle. A legacy standard-mode workspace without the file therefore stays done.
- **Group shapes differ.** In `broll_inputs.json`, `providers` sits at the top level and `visual_fallbacks` holds `photos`, `cards` and `keyword`. In the render fingerprint, `visual_fallbacks` also holds `card_background`, `card_text_color` and `providers`.

## Goals / Non-Goals

**Goals:**
- Each settings-derived B-roll input is defined once.
- Stored `broll_inputs.json` and `render_fingerprint.json` files from before the change still match when the settings are unchanged.
- `done("broll")` decides reuse the same way it does today, for every caller.

**Non-Goals:**
- Changing which settings invalidate B-roll or the render.
- Changing the shape of either stored file.
- Merging the B-roll and render fingerprints into one record.
- Refactoring the effects-cutaway, fill-clip or visual-file checks inside `done("broll")`.

## Decisions

### 1. `broll_settings(settings)` is the single definition

Add `broll_settings(settings)` to `pipeline/stock_search.py`. It returns the current `broll_inputs()` body without `script`:

- `format`, `resolution` and `search`
- `providers`
- `visual_fallbacks` (`photos`, `cards`, `keyword`)
- `ai_generation`
- the optional `effects: "subtle"` marker

`broll_inputs(script, settings)` returns `{"script": script, **broll_settings(settings)}`. The written file has the same keys and values as today.

**Alternative:** define it in `workspace.py`. Rejected: the workspace module must not import settings-aware search code, and `stock_search.py` already owns `search_options` and `broll_inputs`.

### 2. The render fingerprint reuses the groups without changing its shape

`render_fingerprint(settings)` calls `broll_settings(settings)` once and builds its three entries from the result:

- `stock_search` = `b["search"]`
- `ai_generation` = `b["ai_generation"]`
- `visual_fallbacks` = `{**b["visual_fallbacks"], "card_background": …, "card_text_color": …, "providers": b["providers"]}`

The values are identical to today, so `render_matches()` keeps returning true for existing workspaces. Key order is irrelevant because the comparison is dict equality.

**Alternative:** embed the whole B-roll dict in the fingerprint under a new key. Rejected for two reasons:
- It changes the stored shape, so every finished job would re-render on its next resume.
- The fingerprint has no script to put in it.

### 3. `done()` takes B-roll settings explicitly

The signature becomes `done(step, output_dir=None, render_options=None, broll_options=None)`.

- **Expected inputs.** For `broll`, the expected dict is `{"script": script, **broll_options}`. It replaces the dict that is currently assembled by hand from `render_options`.
- **When the check runs.** Unchanged: the inputs are compared only when `broll_inputs.json` exists, or `broll_options["search"]["mode"] == "intelligent"`, or `broll_options.get("effects") == "subtle"`.
- **Without `broll_options`.** No input comparison runs, as today when `render_options` is absent. The status-only callers (`app/jobs.py`, the fake pipeline) stay unchanged.
- **Other checks.** The subtle-effects cutaway check keeps reading `render_options["effects_mode"]`, as it does today (see Non-Goals).
- **The CLI.** `pipeline/cli.py` passes `broll_options=broll_settings(settings)` wherever it passes `render_options`.

**Alternative:** pass `Settings` into `done()`. Rejected: it couples the workspace to configuration, and the API calls `done()` without any settings.

**Alternative:** derive the B-roll dict from the render fingerprint with a mapping function. Rejected: the mapping would be a second definition, which is exactly the problem this change removes.

### 4. Characterization tests before the refactor

Before the code moves, add tests that pin today's output as literal dicts:
- `render_fingerprint()` for default settings, intelligent search with subtle effects, cards off with a custom keyword, and AI image mode with a token.
- `broll_inputs()` for the same settings.

Add one end-to-end check: a workspace whose stored files were written from those literals stays `done("broll")` and `render_matches()` under the refactored code. The tests must pass before and after the refactor.

## Risks / Trade-offs

- **A shape change slips in unnoticed** and finished jobs re-render. The literal characterization tests fail on any key or value difference.
- **A caller keeps passing B-roll data only through `render_options`** and silently loses the input check. Mitigation:
  - Tests that relied on `render_options` for the B-roll check (`test_effects.py`, `test_stock_search.py`) are updated to pass `broll_options`.
  - A new test asserts that the CLI's resume path rebuilds B-roll when a B-roll setting changes and reuses it when nothing changes.
- **Concurrent agents.** Another agent may be editing `broll.py`, `stock_search.py`, `render.py` or `workspace.py`. Apply this change only when no one else is working on those files, and re-run the full suite immediately before ticking.
- **Trade-off.** `done()` gains one more optional argument. That is accepted, because it makes the B-roll inputs an explicit dependency instead of something reverse-engineered from the render fingerprint.
