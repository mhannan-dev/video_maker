# Verification — 2026-12-04

The studio preserves the selected standard/intelligent mode in create requests,
honours the install default, blocks unprepared intelligent search while retaining
standard mode, identifies the job mode (legacy jobs display standard), and exposes
all five ranking components with their weights and metadata limitations.

Checks completed:

- Full FastAPI suite: 428 passed, 14 integration tests deselected. Two existing
  SQLite datetime-adapter deprecation warnings.
- Web component suite: 61 passed across seven files.
- `npm run lint` and `npm run build`: passed.
- Full isolated Playwright suite: seven passed, including saved frame rate,
  intelligent mode and expandable score explanation. Visual screenshots were
  regenerated. The visual test's ambiguous Project log text selector was changed
  to the log panel's summary element.
- Local embedding plus FFmpeg integration suite: 12 passed, including real
  English/Bangla semantic ranking using the prepared local E5 model.
- Both changes' strict OpenSpec validation and all 22 changes' strict validation:
  passed. Existing informational archive warnings concern missing main specs.

Live DeepSeek/Pexels/Pixabay acceptance was not run. Browser acceptance uses the
explicitly labelled offline fake pipeline; it does not prove live search quality.
Real local embeddings were exercised independently without provider requests.

The default-port browser attempt stopped at the fake-mode guard because existing
servers were live. Subsequent browser verification uses separate ports 8126/3126,
an isolated frontend copy, and a SQLite database under `.tools/stock-fps-e2e`.
The local runner is `.tools/stock-fps-playwright.config.ts`.
