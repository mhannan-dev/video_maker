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
B-roll. For user-provided media, document only the supported `Use YouTube Audio Library music`
flow: select an MP3, enter the track details and required attribution, then use `Import and select
track`. Do not suggest users can enter a custom script or upload video clips. Continue through
video settings, creation, progress, and opening or downloading the finished job.

A dynamic help service or generalized localization framework was rejected: the guide has one
user-requested language style and describes an existing web flow, so static content has no API
or dependency cost.

### Keep guide navigation separate from the creation preview

Limit sidebar changes to the navigation list and route-active state. Keep the existing `NewVideoForm`
aside and workflow content intact; the in-flight `add-sidebar-video-player` change owns that
creation-page preview area. Likewise, this guide's code-switching is UI copy only and does not
implement or modify the generated-video language behavior in `add-bilingual-language-support`.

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
