# Design

## Context

See `proposal.md` for motivation and `specs/sidebar-video-player/spec.md` for the behaviour contract. `/new/video` already fetches `/api/jobs` with `activeRefresh`, renders `NewVideoForm` and a compact `HistoryTable`, and the form's right column (`creative-aside`) currently contains a static `idea-poster` plus the workflow guide. Jobs already expose `status`, `options`, `created_at`, `output_file` and an existing range-capable video route at `/api/jobs/{id}/video` with `?download=1`. The page is a client component, so no server-side changes are needed.

## Goals / Non-Goals

**Goals:**

- Reuse the existing jobs query and video route; add no backend or contract changes.
- Make the newest successful video visible in the same sidebar slot the poster occupies today.
- Keep the player native, accessible and quiet: no autoplay, no hidden audio, no custom scrubber.
- Preserve the current poster and workflow guide when nothing has succeeded.

**Non-Goals:**

- Changing the create-and-navigate flow, job polling, or progress UI.
- Adding playlists, multiple recent videos, thumbnails, transcoding or custom player controls.
- Changing the video API, download behaviour or storage.

## Decisions

### 1. Select the latest success in the page, pass it down

`/new/video` derives `latestJob` from the jobs array it already has: filter to `status === "succeeded"`, require `output_file`, then choose the greatest `created_at` (with `id` as a stable tie-breaker). It passes `latestJob` to `NewVideoForm` as an optional prop. `NewVideoForm` stays usable in tests and in any caller that omits the prop.

Why: one query already exists and already polls while jobs are active. Adding a second fetch or a dedicated endpoint would duplicate state and expand the API for a presentation-only feature.

Alternatives considered: a new `/api/jobs/latest` endpoint (unnecessary contract surface) and selecting inside the form from a jobs prop (couples the form to history data it otherwise does not need).

### 2. Player above the poster

When `latestJob` exists, the sidebar renders a `sidebar-player` card above the inspiration poster; the poster and the workflow guide remain. When it does not exist, the sidebar renders exactly as before.

Why: the poster is also the live preview required by other specs. `add-video-canvases` requires the poster preview to reflect the selected canvas, and `add-subtitle-options` draws the caption preview on it. Replacing it would break both as soon as one video had finished, which the isolated Playwright run showed. Keeping both makes the sidebar taller; the player's frame is height-capped to limit that.

Alternatives considered: replacing the poster (the original decision; it removed the canvas and caption preview), and showing the poster only while the creator edits (hidden state that is hard to predict).

### 3. Native player inside a styled card

Use a normal `<video controls playsInline preload="metadata">` with `aria-label="Latest video"`, sourced from `videoUrl(latestJob.id)`. No `autoPlay`, no background music, no custom controls. The card supplies the modern treatment: rounded frame, soft shadow, subtle gradient, status/ratio pill, title, metadata row, and explicit "Open project" and "Download" links.

Why: the existing project page already uses a native video element, so behaviour and browser support stay consistent. Native controls are keyboard-accessible and avoid reimplementing seeking, captions and fullscreen.

Alternatives considered: a custom control bar (more work, accessibility risk) and an embedded third-party player (new dependency and privacy surface).

### 4. Canvas-aware frame with a safe fallback

The player frame uses the job's `options.format` as a modifier class. Define frame rules for landscape 16:9 and vertical 9:16 now, and include square 1:1, portrait 4:5 and cinema 21:9 so the add-video-canvases work can use them without revisiting this component. Unknown or missing values use the landscape 16:9 frame. Video content uses `object-fit: contain`, is centred, and is height-capped so a tall vertical clip cannot dominate the page.

Why: the shape must match what the creator rendered, but the sidebar is narrow and must stay stable. A modifier plus fallback keeps the component independent of a still-planned format expansion.

Alternatives considered: forcing every video into 16:9 (misleading for vertical) and sizing from intrinsic media metadata (requires a load event and causes layout shift).

### 5. Existing navigation and refresh behaviour

Creating a job still routes to `/jobs/{id}` so the creator can watch progress and the full player. When they return to `/new/video`, the fresh jobs query supplies the newest success. If a success arrives while the creation page remains open, the existing `activeRefresh` poll updates the list and the player follows the newest success.

Why: this matches the selected "after success" behaviour without introducing a second progress experience or changing the create flow.

### 6. No HTTP contract changes

This change adds and changes no routes. It reuses `GET /api/jobs` and `GET /api/jobs/{id}/video` exactly as documented today, including the existing `?download=1` behaviour and range support. There is nothing to add to the frozen contract.

## Risks / Trade-offs

- [Vertical videos are very tall in a 290px sidebar] → Cap the frame height, centre the video and use `object-fit: contain`; verify at the 1250px-width sidebar variant and on mobile.
- [A job is marked succeeded but its file is missing] → Require `output_file` before selecting it; leave the project and download links visible so the creator can investigate.
- [A stale SWR snapshot after returning to the page] → The page revalidates on mount; keep the existing `activeRefresh` polling for in-progress jobs.
- [Format list grows without matching styles] → Provide the five frame classes now and use 16:9 for anything unknown.
- [Playback errors look broken] → Native video exposes the error state while the surrounding title and links remain usable.
- [The sidebar is hidden at the narrow breakpoint today] → Keep that behaviour; the player must not force the aside open or cause horizontal scrolling.

## Migration Plan

1. Add the latest-success selection and optional prop in the page/form.
2. Add the player card and replace the poster only when a success exists.
3. Add the frame/card styles and responsive checks.
4. Add component, e2e and visual coverage.
5. Rollback is code-only: restore the poster path and remove the new prop/styles. No data, API or storage migration is involved.

## Open Questions

None.
