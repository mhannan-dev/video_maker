# Proposal

## Why
Creators need a helper for video ideas, hooks and scripts without leaving the studio.
Assistant replies should flow directly into existing topic and own-script controls.

## What Changes
- Add a signed-in right-side DeepSeek streaming chat panel with desktop/mobile layouts.
- Add authenticated, CSRF-protected config/chat endpoints with server-owned prompts,
  bounded messages, per-user throttling and generic provider errors.
- Reuse Bangladeshi Bangla prompt rules and existing DeepSeek configuration; add optional
  empty ASSISTANT_MODEL. Keep chat content out of server persistence and logs.
- Keep client session history and transfer topics/scripts through a shared client store.
- Add offline tests, proxy streaming checks and one explicitly deferred human review.

## Capabilities
### New Capabilities
- `studio-assistant`: Private, bounded, streaming video-help chat and form handoff.
### Modified Capabilities
None.

## Impact
Only `fast_api/`, `web/`, non-secret `.env.example`, and this OpenSpec change.
FastAPI owns the small rate-limit migration. No new provider, npm dependency,
real-key acceptance call, frozen-backend change, commit or archive.
