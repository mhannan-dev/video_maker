# Design

## Context

See proposal.md. Outputs currently share a timestamp/title namespace, retention reads old JSON state,
and worker flags encode only negative booleans. Completion checks mostly inspect file existence.

## Goals / Non-Goals

Goals: fix all seven reproduced defects without changing the frontend contract or requiring providers.
Non-goals: new generation features, language support, schema changes or automated repair of overwritten videos.

## Decisions

- Include the entire workspace/job identifier in new output names. Existing saved HTTP filenames remain
  downloadable if unambiguous; shared legacy filenames fail closed. No automatic media deletion/renaming.
- Write a managed marker for saved database jobs and backfill it before coordinated cleanup. Generic CLI retention skips
  managed workspaces. API retention holds the store lock and checks authoritative succeeded state for each
  deletion, preventing worker transitions during pruning. Failed database checks fail closed.
- Add explicit subtitle enable/disable and random music CLI overrides; selecting a file enables music.
  Resolve new random selections at submission, saving none when empty and copying credits for actual tracks.
  Resolve legacy random selections and persist the selected track/credits before starting their worker attempt.
- Store public narration settings plus script inputs after successful speech generation. Store audio digest
  and caption settings after successful transcription. Validate these on resume, invalidate downstream stages
  before regeneration, and include narration/caption settings in render fingerprints. Legacy unverified
  intermediates may regenerate once; unchanged verified artifacts reuse normally. Pruned jobs reuse matching
  output, otherwise recreate directories and rebuild stages. Fingerprints contain no keys.
- HTTP paths/status/envelopes remain unchanged: POST /api/jobs returns 201 with the same options shape;
  empty random music resolves to bgm=none. GET /api/jobs/{id}/video returns 404 for ambiguous legacy output;
  normal inline/download and range behavior remain unchanged. Authentication and CSRF stay unchanged.

## Risks / Trade-offs

- Legacy overwritten files cannot be recovered automatically; ambiguous downloads are withheld.
- Legacy CLI completion discovery may need regeneration under the new output naming convention.
- Holding the store lock during deletion briefly delays job mutations; cleanup runs infrequently.
- Old intermediate fingerprints require one regeneration to establish verifiable provenance.

## Migration Plan

Restart only the reference backend. Existing persisted filenames remain readable when unique.
Retention marks database-managed directories before considering deletion. No database migration is required.
