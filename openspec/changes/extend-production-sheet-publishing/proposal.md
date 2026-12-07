## Why

A production sheet plans a video but says nothing about where and how it will be published. Creators publish the same idea to YouTube, Facebook and Instagram, as a Reel, a Short or a long video, narrated by ElevenLabs or by their own voice. Today they keep the publishing title, target platforms, video type, voiceover script and meta tags somewhere else.

## What Changes

- The production sheet gains optional publishing fields:
  - `publish_title`: the final title used when publishing (at most 100 characters, YouTube's title limit). When absent, the selected working title is used.
  - `platforms`: one or more of `youtube`, `facebook`, `instagram`. Default `["youtube"]`.
  - `video_type`: `reel`, `short` or `long`. Default `short`.
  - `voiceover_provider`: `elevenlabs`, `edge` (Microsoft Edge TTS) or `own_recording`. Optional.
  - `voiceover_script`: the narration text to record or send to a TTS voice (at most 8,000 characters, the same limit as an own script). Optional.
  - `meta_tags`: keyword tags for the upload, separate from hashtags. At most 500 characters in total (YouTube's tag limit), each at most 100.
- `description` stays optional.
- Friendly input is accepted and normalized: case is ignored; "Reels", "Shorts", "long video" map to the types; "Eleven Labs", "my voice" map to providers; platforms and meta tags may be a comma-separated string.
- The YouTube dashboard shows a Publishing section on each project card: publishing title, platforms, video type with its canvas, voiceover provider, meta tags; and shows the voiceover script in the teleprompter.
- The JSON importer's hint and example include the new fields.

## Capabilities

### New Capabilities

### Modified Capabilities
None in `openspec/specs/` (no archived specs yet). This adds requirements alongside `add-youtube-studio-workflow` → `youtube-studio`, "Manage workspace production projects", which is not yet archived.

## Impact

- `fast_api/app/schemas.py` (`ProductionSheet`), `fast_api/tests/api/test_youtube_projects_api.py`.
- `web/lib/types.ts`, `web/components/youtube-dashboard.tsx`, `web/components/json-importer-modal.tsx`, `web/tests/youtube-dashboard.test.tsx`.
- No database migration: the sheet is stored as JSON. Projects saved before this change have none of the new fields and keep working; the dashboard treats them as defaults.
- Not in scope: posting to Facebook or Instagram, or creating a video job from a sheet.
