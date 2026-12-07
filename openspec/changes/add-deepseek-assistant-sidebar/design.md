# Design

## Context
Shell provides signed-in navigation, header and light/dark tokens. NewVideoForm
owns topic/duration/format; OwnMedia owns a raw 8,000-character script. Backend
auth dependencies return AuthContext and SQLAlchemy/Alembic own shared persistence.
The existing same-origin /api rewrite is the API boundary.

## Goals / Non-Goals
Implement the supplied assistant specification in fast_api/ and web/ only.
No chat database, publishing, tools/actions, provider migration or live-key tests.

## Decisions
- Add assistant.py with strict Pydantic bodies, shared language-prompt rules,
  injected async DeepSeek-compatible client and streaming cancellation cleanup.
  ASSISTANT_MODEL defaults empty and falls back to deepseek_model.
- Install routes with the existing current_auth and require_csrf functions. Keep
  require_csrf's return context. Pre-open and prefetch the upstream stream so early
  failures return HTTP 502; after headers use generic error SSE. Close on completion,
  failure and cancellation; never log exception strings or message content.
- Persist only hashed-user request timestamps in assistant_requests via a small
  FastAPI migration. Serialize rate checks with SQLite BEGIN IMMEDIATE or PostgreSQL
  user-row locks, prune expired attempts, enforce 30/600 seconds per user across
  workspaces. Count configured, validated requests; provider failures still consume
  quota. Database stores neither messages nor prompts.
- Browser panel state is scoped to user/workspace, uses guarded storage access,
  AbortController, bounded recent messages and plain React rendering. Code fences
  use pre elements and script actions. A lightweight shared external client store
  carries a one-shot handoff and form context; no content in URLs. Existing forms
  consume handoffs, applying 40 characters/second topic limits and 8,000 script cap.
- Fixed 380 px right sheet overlays desktop content. Below 768 px it is a modal
  full-screen sheet with focus trapping, focus restoration and Escape handling.
  Desktop is non-modal. Header toggles Ctrl+/ on signed-in pages.
- Assistant fetch/stream parsing lives in lib/api.ts with CSRF, incremental UTF-8
  and SSE decoding, distinct HTTP errors and reader cleanup. Preserve the existing
  /api rewrite unless measured streaming verification demonstrates buffering.

## HTTP contract
GET /api/assistant/config: 200 {available:bool,model:str}, or existing 401.
POST /api/assistant/chat: messages [{role:user|assistant,content:str}], language
en|bn, context {page:str,topic:str|null,duration:int|null,format:str|null}.
Context strings are bounded (page 200, topic 5,000, format enum); duration 5–20.
Extra fields/system roles rejected 422. Existing 401/403 auth/CSRF rules apply.
503 {detail:"Assistant is not configured"}; 429 {detail:generic} with Retry-After;
502 {detail:"Assistant is temporarily unavailable. Please try again."}.
200 text/event-stream uses delta/done/error JSON event payloads. Cache-Control:
no-cache, no-transform; X-Accel-Buffering:no. Only public model name is exposed.

## Risks / Trade-offs
Provider errors after SSE headers cannot change HTTP status; the client handles
error events. A long upstream read is cancelled on disconnect. Storage can be
unavailable, so all persistence falls back to memory. Live provider quality and
subjective theme review remain a human task. Tests use injected clients/API mocks.

## Migration Plan
Apply Alembic migration at normal backend startup. Deploy additive routes and UI.
Rollback removes the panel/routes; downgrade drops only assistant request metadata.
Run supplied checks, an incremental proxy experiment and keep human review unticked.
