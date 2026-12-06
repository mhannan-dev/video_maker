# Design

## Context

FastAPI owns workspace authentication, CSRF validation, SQLAlchemy/Alembic persistence, and the video job store. The Next.js app calls the backend only through `web/lib/api.ts` and the `/api` rewrite. The browser uses `vm_session` and `vm_csrf`; existing API responses avoid disclosing secrets. Alembic revision `0005_media_usage_and_licences` is current, so this change's schema migration is `0006_youtube_studio` with `down_revision = "0005_media_usage_and_licences"`.

## Decisions

### OAuth routing and session binding

- FastAPI routes are `GET /auth/youtube/login` and `GET /auth/youtube/callback`; Next.js rewrites `/api/auth/youtube/:path*` through the same-origin `/api` proxy to those backend routes. `YOUTUBE_REDIRECT_URI` is the public web origin plus `/api/auth/youtube/callback`.
- Login requires the existing authenticated session. Store a hashed, one-use state transaction with workspace id, initiating session id, and expiry; use a short-lived, HttpOnly, SameSite=Lax transaction cookie. Callback verifies state and that the original session cookie still resolves to the same session before exchanging the code.
- Request offline access with the four scopes in the spec. The UI sees only connection metadata (channel id/name and connection status), never Google credentials.

### Credential storage

- Store one credential row per workspace with channel metadata, encrypted serialized Google credentials, created/updated timestamps, and optional last refresh timestamp. Encrypt the complete credential payload (including refresh token) with Fernet using `YOUTUBE_TOKEN_ENCRYPTION_KEY`; fail closed if the key is missing or invalid. Add `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REDIRECT_URI`, and `YOUTUBE_TOKEN_ENCRYPTION_KEY` to `.env.example` only.
- Build a `youtube_service.py` around `google-auth-oauthlib`, `google-api-python-client`, and `google-auth-httplib2`. Refresh expired credentials under a workspace-scoped service boundary and persist refreshed token state. Redact OAuth errors and never log authorization codes, tokens, or client secrets.
- Add explicit disconnect with CSRF that deletes the encrypted credential. Do not implement multi-channel selection in this change.

### Project records

- Add a `production_projects` table in revision 0006 with UUID id, workspace foreign key, validated JSON production-sheet body, selected title, checklist state, and timestamps. Add a workspace/updated-at index and cascade deletion with workspace.
- Pydantic request schemas limit field lengths/counts and reject extra keys. Responses expose only the project data needed by the UI. `POST`, `GET`, and `PATCH` return 201, 200, and 200; unknown or foreign project ids return 404.

### Upload flow

- `POST /api/youtube/upload` uses multipart form fields `file`, `title`, `description`, `tags` (JSON string array), and `privacy_status` (default `private`). Stream the file to a workspace-scoped temporary path under the configured temp root, enforce a documented request size limit compatible with the web proxy, then use `MediaFileUpload(..., resumable=True)` with retry/backoff for retryable server/network failures. Delete the temporary file in `finally`.
- Run blocking Google client calls in a worker thread. Validate extension/content type, title and metadata lengths, and privacy enum before beginning the external upload. Do not persist raw video or OAuth tokens in project records. The result contains YouTube id, URL, privacy status, and processing status only.
- The UI selects a local rendered file and shows upload progress, retryable error state, and the resulting YouTube Studio URL. Public visibility requires an explicit user choice in the form.

### Analytics and recent video reads

- Query YouTube Analytics API with `startDate` and `endDate` covering the last 28 complete days, metrics `views,estimatedMinutesWatched,subscribersGained,subscribersLost`, and channel `channel==MINE`. Compute hours as minutes / 60 and net subscriber change as gained minus lost.
- Find the channel's uploads playlist with Data API `channels.list`, fetch the latest 10 playlist entries, then hydrate view counts and thumbnails with `videos.list`. Return stable zero/empty states when a channel has no uploads. The dashboard displays metric cards and the five newest videos; it doesn't call Google directly.

### Frontend

- Add a YouTube dashboard route and nav link plus `Dashboard`, `JsonImporterModal`, and `UploadForm` components. All API requests use `web/lib/api.ts`; file upload uses its CSRF-aware XHR helper extended for YouTube upload and progress.
- Dashboard refresh is explicit or on page entry; errors show a reconnect/retry action. The importer validates JSON on the server, then displays title options, hook, script/teleprompter, visual-editing checklist, thumbnail idea, description, hashtags, and CTA. Checklist and title choice persist through PATCH.
- Existing video generation and public API authentication behavior remain unchanged.

## Security and operational constraints

- Never place real credentials in the repository or print them. Setup instructions belong in `.env.example` and a setup guide. Add the packages `google-auth-oauthlib`, `google-api-python-client`, `google-auth-httplib2`, and `cryptography` to FastAPI requirements; no new frontend package is required.
- Google OAuth consent configuration, enabling YouTube Data API v3 and YouTube Analytics API, redirect URI registration, user verification, quota, and live channel review are human setup/review tasks. Unit/API tests use mocked Google services and require no live keys.
- Only `fast_api/` and `web/` are active in Phase 1.
