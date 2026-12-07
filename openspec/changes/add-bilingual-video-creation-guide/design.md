# Design

## Context

See `proposal.md` for motivation and `specs/video-creation-guide/spec.md` for the behavior
contract. The signed-in app shell in `web/components/shell.tsx` owns sidebar navigation and uses
the current pathname to mark links active. The app already has a `/new/video` page and a
creation-page aside that another in-flight change plans to use for the latest-video player.
There is no UI translation framework; the requested mixed-language content is limited to this
guide.

## Goals / Non-Goals

**Goals:**

- Add a stable route inside the existing authenticated shell and a keyboard-accessible sidebar
  entry that works at desktop and mobile breakpoints.
- Keep guide instructions aligned with current form labels and the actual job flow.
- Use Bangla script with English technical terms and exact English control labels in naturally
  code-switched sentences.

**Non-Goals:**

- Translating the rest of the studio, adding a language picker, or changing the video's narration
  language.
- Adding a new backend route, dynamic help API, persistence, or a guide editor.
- Adding controls for custom voiceover scripts or user-uploaded video clips.
- Replacing or restyling the creation-page aside or its planned video player.

## Decisions

### Dedicated guide route linked from the existing sidebar

Add a static `/guide` page and one `Video guide` item to the existing sidebar links. Use the
current pathname to mark it active. Keep the route under the normal app shell so it follows the
existing signed-in access behavior. Give the icon-only mobile navigation an explicit accessible
name.

An inline expandable sidebar manual was rejected because the sidebar is already narrow and
collapses to icon navigation on mobile. A dedicated page gives the instructions enough room and
does not compete with the creation-page aside.

### Static content with mixed-language copy

Author a short, numbered workflow in the page itself. Each step pairs an English control label
with a Bangla explanation in the same instruction; do not make separate English/Bangla columns
or a language toggle. Keep exact UI labels in English so users can locate the corresponding
controls. Explain that entering a topic automatically produces the script, narration, and stock
B-roll. Document the supported `Your own media` script, recording and scene-clip inputs, plus
`Use YouTube Audio Library music`: select an MP3, enter track details and attribution, then
use `Import and select track`. Continue through
video settings, creation, progress, and opening or downloading the finished job.

A dynamic help service or generalized localization framework was rejected: the guide has one
user-requested language style and describes an existing web flow, so static content has no API
or dependency cost.

### Keep guide navigation separate from the creation preview

Limit sidebar changes to the navigation list and route-active state. Keep the existing `NewVideoForm`
aside and workflow content intact; the in-flight `add-sidebar-video-player` change owns that
creation-page preview area. Likewise, this guide's code-switching is UI copy only and does not
implement or modify the generated-video language behavior in `add-bilingual-language-support`.

### Worked own-script example (December 2026 patch)

Place a static, selectable zinc narration and field/value table before the general steps.
Explain `Idea`, `Look and sound`, `Extras`, script splitting, English keywords and optional
scene clips. Separate ElevenLabs API voice generation from uploading an existing ElevenLabs
MP3, whose voice replaces generated TTS. Explain narration-based length and stock-first AI
fallback without promising an entirely generated film. Use a short factual food-source example
with a linked NIH source, avoiding unverified diagnosis or treatment claims. Tables/pre text
must wrap at 375 px, and reading the guide must remain free of forms and API mutations.

## Risks / Trade-offs

- [Guide wording drifts from the form] → Reuse exact visible control names and test the required
  workflow topics and navigation.
- [Mobile icon-only link is unclear to assistive technology] → Add an explicit accessible name and
  verify the guide link remains keyboard reachable.
- [Mixed wording is harder to scan] → Keep each step short, numbered, and focused on one action.

## Migration Plan

Add the guide route and sidebar link as a frontend-only change. There is no data or API migration;
rollback removes the route and link without affecting jobs or the creation flow.

## Open Questions

None.
