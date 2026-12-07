# Proposal

## Why

Creators do not have an in-product guide explaining how to make a video. A concise, mixed
English-Bangla guide in the studio can make the creation flow easier to follow without changing
the language of generated videos.

## What Changes

- Add a `Video guide` link to the signed-in sidebar that opens a dedicated `/guide` page.
- Explain the Generate Video flow in mixed English-Bangla wording, retaining exact English labels for
  controls users must find in the interface.
- Explain that the topic is used to automatically generate the story/voiceover script, narration,
  and stock B-roll, then cover video settings, creating a job, following progress, and finding the
  finished video.
- Show how to import supported background music from YouTube Audio Library and include required
  attribution. Explain the now-supported own-script, voice-recording and scene-clip workflow.
- Add a worked zinc-video example with exact field/value pairs, selectable narration, scene
  keywords, ElevenLabs generation and an alternative existing-MP3 upload path.
- Keep the guide responsive and accessible, and preserve the existing creation-sidebar player
  and workflow layout.
- Change `web/` only. Do not change generated narration language, APIs, job behavior, or add a
  language selector.

## Capabilities

### New Capabilities

- `video-creation-guide`: In-product, mixed English-Bangla instructions for creating and finding a video.

### Modified Capabilities

None.

## Impact

- `web/components/shell.tsx`: add the sidebar navigation link and active state.
- `web/app/guide/page.tsx` and related styling: provide the guide content and responsive layout.
- Web navigation and guide component tests; no backend, API, or dependency changes.
- This is separate from `add-bilingual-language-support`, which governs the language of generated
  videos, and additive to `add-sidebar-video-player`, which concerns the creation-page preview.
