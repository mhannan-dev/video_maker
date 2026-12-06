# Add a YouTube Studio workflow

## Why

Creators currently produce videos in the Studio but must switch to YouTube Studio and separate notes to manage channel performance, production sheets, and uploads. This change adds a workspace-scoped YouTube connection and a production dashboard so creators can prepare, review, upload, and measure videos from one workflow.

## What changes

- Add a Google OAuth 2.0 connection for a YouTube channel, securely store encrypted refreshable credentials, and expose connection status.
- Add a production-sheet importer that validates JSON, saves projects, and presents the outline as an editable checklist and teleprompter.
- Add resumable video uploads with title, description, tags, and a private-by-default privacy setting.
- Show 28-day channel analytics and recent uploaded videos.
- Add a Next.js YouTube dashboard and connect, import, and upload flows using the existing `/api` proxy.

## Scope

Only `fast_api/` and `web/` are in scope for the current phase. The API remains the reference implementation and all project and credential records belong to the authenticated workspace. Add database migrations and tests for supported SQLite and PostgreSQL databases. Do not edit `rust_api/` or `laravel_rust_api/`.

## Out of scope

- Publishing automatically on a schedule, editing or deleting existing YouTube videos, comments, monetization, and multi-channel management per workspace.
- Replacing the app's existing authentication or storing Google client secrets in a database or browser.
- Promising production access before the Google Cloud project enables the YouTube Data and Analytics APIs and completes any required OAuth consent-screen verification.

## Acceptance

An authenticated creator can connect a channel, create and revisit a production project, upload a rendered video for review, and see channel analytics and recent videos. OAuth tokens remain encrypted at rest and refresh automatically. Upload visibility defaults to private; hints and unavailable third-party data never expose credentials or another workspace's records.
