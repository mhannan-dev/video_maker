# Proposal

## Why

After a video finishes, the creation page still shows a static inspiration poster, and the finished video is only visible on the project page. Bringing the latest successful video into the creation sidebar makes the studio feel alive and lets creators replay or download their newest story without hunting through history.

## What Changes

- On `/new/video`, show a styled video player in the creation sidebar for the newest successful job instead of the inspiration poster.
- Include native playback controls, the project title, canvas ratio, resolution, duration, an open-project link and a download link.
- Keep the existing inspiration poster and workflow guide when no successful video exists yet.
- Reuse the existing `/api/jobs` list and `/api/jobs/{id}/video` route; do not add or change backend endpoints or database fields.
- Add responsive, accessible player styling, component tests and a visual/e2e check. No autoplay.
- Touch `web/` only.

## Capabilities

### New Capabilities

- `sidebar-video-player`: playback and context for the latest successful video in the creation sidebar.

### Modified Capabilities

## Impact

- `web/app/new/video/page.tsx`: pass the newest successful job to the creation form.
- `web/components/studio.tsx`: render the sidebar player or the existing poster.
- `web/app/globals.css` and `web/app/theme.css`: modern player card, aspect ratios and responsive styling.
- `web/tests/studio.test.tsx`, `web/e2e/studio.spec.ts`, `web/e2e/visual-baseline.spec.ts`: coverage for player visibility and layout.
- No changes to `fast_api/`, `rust_api/`, `laravel_rust_api/`, the database, or existing HTTP contracts.
