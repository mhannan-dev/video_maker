Refactor the Next.js frontend in `web/` for readability and maintainability **without changing what it does or how it looks**. Today most components and the whole stylesheet are written as minified single lines:
- `web/components/studio.tsx` has 22 lines over 200 characters, the longest 1,271
- `web/components/audio-library.tsx` has a 1,655-character line
- `web/app/globals.css` has a 9,837-character line

Code review and diffs are close to useless, and the upcoming `add-bilingual-language-support` change will edit the new-video form heavily. This is a pure refactor: formatting, file structure and small internal extractions only.

## Read these first

1. `web/AGENTS.md`: this Next.js version has breaking changes. Read the relevant guide in `web/node_modules/next/dist/docs/` before changing any Next.js-specific code (pages, layout, `next.config.ts`). Leave the `nextjs-agent-rules` block in `AGENTS.md` as it is.
2. All files under `web/components/`, `web/app/` and `web/lib/`, plus `web/app/globals.css`
3. The tests that pin current behaviour:
   - `web/tests/*.test.tsx` and `web/tests/api.test.ts`
   - `web/e2e/studio.spec.ts`
   - `web/playwright.config.ts` and `web/vitest.config.mts`
4. `web/package.json`, `web/eslint.config.mjs`, `web/tsconfig.json`

## Environment

- **OS:** Windows 11, PowerShell. Node.js 20+ with npm. Run every command from `web/`.
- **Checks:** `npm test` (Vitest), `npm run build`, `npm run lint`, `npx playwright test`. Playwright needs ports 8000 and 3000 free, and starts the studio in offline demo mode via `VIDEO_UI_FAKE_PIPELINE=1`, as configured in `playwright.config.ts`.
- **Uncommitted work:** the repository has uncommitted changes, some of them in `web/`. Do not reset, stash, check out or revert anything. Read each file from disk before editing it.
- **Scope:** touch only `web/`. Do not change anything in `fast_api/`, `rust_api/`, `openspec/`, `assets/`, `.env` or `run.ps1`.

## Hard rules (no behaviour or visual change)

- **Same output.** Keep exactly the same:
  - rendered DOM structure where tests or CSS depend on it
  - CSS class names, visible text, `aria-*` attributes, `role`s, `id`/`htmlFor` pairs and `data-*` attributes
  - routes, API calls (paths, methods, bodies, headers including the CSRF header), polling intervals and SWR options
- **Same look.** No colour, spacing, font, layout or animation changes. When you split or reorder CSS, keep the cascade order of rules that target the same elements.
- **Tests are the contract.** Do not change any assertion in `web/tests/` or `web/e2e/`. The only allowed test edits are import paths, if a test imports something you moved. Prefer keeping the old import paths working (see the barrel files below), so even that is unnecessary.
- **Dependencies.** Allowed new devDependencies: `prettier` and `eslint-config-prettier`. Nothing else. No new runtime dependencies or UI libraries. Keep `swr`.
- **No new features.** Do not add the language picker or any other feature, even where the code now makes it easy.

## Phase 0: Baseline (before any edit)

1. Run `npm test`, `npm run build`, `npm run lint` and `npx playwright test`. Record each result. If something already fails, record it and continue. Don't fix pre-existing failures unless the fix is pure formatting or typing, and report them.
2. Capture visual baselines. Add a temporary Playwright script, e.g. `web/e2e/visual-baseline.spec.ts`, that runs against the demo studio (signing in the same way `studio.spec.ts` does) and saves full-page screenshots to `web/test-results/visual-baseline/`:
   - Generate Video page, landscape and vertical selected
   - history page with jobs
   - setup page
   - a running job page
   - a succeeded job page with the video and sources
   - a failed job page with the log open

   Use a fixed viewport of 1440×900 plus one 390×844 mobile shot of the Generate Video page. Disable animations when capturing.

## Phase 1: Formatting only

1. Add Prettier:
   - `web/.prettierrc.json` with `{"printWidth": 100, "singleQuote": false, "semi": true, "trailingComma": "all", "bracketSpacing": false}`. `bracketSpacing: false` keeps the existing `{a,b}` import style and reduces churn.
   - `web/.prettierignore` covering `.next`, `node_modules`, `test-results`, `playwright-report`, `package-lock.json`, `next-env.d.ts` and `public`.
   - Scripts `"format": "prettier --write ."` and `"format:check": "prettier --check ."`.
2. Add `eslint-config-prettier` as the last entry in `eslint.config.mjs`, so ESLint and Prettier don't fight.
3. Run `npm run format`. Make **no other edits in this phase**, so phase 1 is a pure formatting diff that the user can review and commit on its own.
4. Run all checks from phase 0. They must match the baseline.

## Phase 2: Split components

Target structure. Keep `components/studio.tsx` and `components/shell.tsx` as **re-export barrels**, so existing imports in pages and tests keep working.

```
web/components/
  icon.tsx                      Icon (moved from shell.tsx)
  shell.tsx                     Shell, BackendBanner (+ re-export Icon)
  audio-library.tsx             AudioLibraryImport (formatted, split internally if long)
  studio.tsx                    barrel: re-exports everything below
  studio/
    labels.ts                   stepLabels, statusLabels, step descriptions
    badge.tsx                   Badge
    intro.tsx                   Intro
    setup-warning.tsx           SetupWarning
    setup-list.tsx              SetupList
    history-table.tsx           HistoryTable
    new-video/
      new-video-form.tsx        NewVideoForm: state + submit, composes the fields below
      topic-field.tsx
      duration-picker.tsx
      format-picker.tsx
      resolution-select.tsx
      voice-picker.tsx          provider select + voice select (the bilingual change will extend this)
      music-picker.tsx          BGM select, attribution, AudioLibraryImport
      subtitles-select.tsx
      creative-aside.tsx        poster preview + workflow guide
    job/
      job-view.tsx              JobView: composes the sections below
      job-header.tsx            intro, badge, cancel/resume actions
      progress-panel.tsx
      failure-notice.tsx
      video-panel.tsx
      attribution-panel.tsx
      sources-table.tsx
      job-log.tsx
```

Rules for the split:
- **Field components are presentational.** They receive values, `onChange` handlers and `errors[field]` as props. Keep the form state and `submit()` in `NewVideoForm`.
- **One small hook is allowed.** You may extract `useVoiceSelection(providers, defaults)` for the provider/voice state and the "reset voice to the provider default" behaviour. No other state changes.
- **Types.** Give every component explicit prop types, and don't use `any`. Put the shared prop types for form fields in `new-video/types.ts` if they're used in more than one file.
- **Inline styles.** `style={{padding:24}}` and `style={{width:"100%",marginTop:12}}` in `JobView` may move into existing or new CSS classes only if the computed style is identical. Otherwise leave them.
- **Pages.** Apply the same treatment to `app/page.tsx`, `app/jobs/page.tsx`, `app/jobs/[id]/page.tsx` and `app/setup/page.tsx`. Format them, and extract the inline `onAction` handler in the job page into a named function.
- **`lib/api.ts` and `lib/types.ts`.** Format only, and keep every exported name.
- **Exports.** Use named exports, matching the current style, and add no default exports except where Next.js requires them for pages and layout.

After the split, run `npm test`, `npm run build`, `npm run lint` and `npm run format:check`.

## Phase 3: Stylesheet

1. Format `app/globals.css` with Prettier.
2. Organise it with section comments, without reordering rules across sections when they target the same elements:
   - tokens and base
   - shell and navigation
   - page intro
   - panels
   - form fields
   - format and duration options
   - creative aside
   - history table
   - job page
   - sources
   - setup
   - banners and warnings
   - responsive
3. Optional: move sections into files under `app/styles/`, imported from `globals.css` in the same order after `@import "tailwindcss";`. Do this only if the build and the visual comparison prove nothing changed.
4. Don't rename classes, remove "unused" rules or merge duplicates. A dead-CSS cleanup is a separate change. Instead, list rules you believe are unused in the report.

## Phase 4: Lint and verification

1. Fix the `npm run lint` errors that the refactor exposes, using real fixes like typing or hook dependencies. Don't disable rules globally. A single-line `eslint-disable-next-line` needs a comment explaining why.
2. Run the visual check again: rerun the baseline script into `web/test-results/visual-after/` and compare each pair. Use Playwright's `toHaveScreenshot` with `maxDiffPixelRatio: 0.001`, or a pixel diff. Any difference is a bug in the refactor: fix it rather than updating the baseline.
3. Delete the temporary visual spec and the screenshot folders when done. Don't commit screenshots.
4. Final checks, all from `web/`:
   - `npm run format:check`
   - `npm run lint`
   - `npm test`
   - `npm run build`
   - `npx playwright test`
5. Confirm no line in `web/components`, `web/app` or `web/lib` exceeds 120 characters, except long string literals or URLs, which you should list. On PowerShell:
   ```
   Get-ChildItem -Recurse -Include *.ts,*.tsx,*.css components,app,lib | Select-String -Pattern '^.{121,}$'
   ```
6. Confirm only `web/` files changed (`git status --short`).

## If something can't be done without a behaviour change

Stop that part, keep the original code for it, and report the exact place and why. Do not adjust tests or screenshots to make a change pass.

## Final report

- Baseline results versus final results for every check, including any pre-existing failures
- The new file tree under `web/components/`, with line counts
- Files changed in phase 1 (formatting only) versus phases 2–4, so the user can commit them separately
- The visual comparison result for each screenshot pair
- Any lint suppressions with reasons, any remaining long lines, and CSS rules you believe are unused
- Anything you left unrefactored and why
