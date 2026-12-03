# Proposal

## Why

The generation audit reproduced cross-workspace output collisions, deletion of active intermediates,
installation settings overriding saved choices, stale resumed speech/captions, and missing music credits.

## What Changes

- Make new output names unique per job and refuse ambiguous legacy video downloads.
- Guard managed-workspace retention using database state and worker coordination.
- Pass both subtitle states and all music modes explicitly to the CLI.
- Track narration/caption input fingerprints and invalidate dependent output when inputs change.
- Resolve random music to a saved track or explicit silence at submission, including attribution.

## Capabilities

### New Capabilities
- `generation-integrity`: Output ownership, safe cleanup, deterministic job execution and dependency-aware resume.

### Modified Capabilities
None: the main specification inventory is empty. This change hardens the in-flight generation contracts.

## Impact

Implementation touches `fast_api/`, with browser regressions in `web/e2e/`; the web app retains its API contract.
No new dependencies, database migrations, secrets, frozen-backend changes, commits or archives.
