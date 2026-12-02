# Design

## Context

The script prompt currently asks for an accurate explainer, an approximate word target, and roughly even narration across a duration-based scene count. B-roll search uses a keyword per scene and prefers unused clips; rendering fits each clip to its scene's voiceover duration and concatenates the scenes. See [proposal.md](./proposal.md) and [specs/video-storytelling/spec.md](./specs/video-storytelling/spec.md).

## Goals / Non-Goals

**Goals:**
- Make each script and its scene sequence feel intentionally composed while preserving the existing script shape and duration constraints.
- Use broadly applicable conventions across common platforms rather than tracking transient, platform-specific trends.

**Non-Goals:**
- Add platform selection, new script fields, new rendering effects, or external dependencies.
- Claim or imply that generated work was authored by a person.

## Decisions

- Refine the script-generation instructions to request an engaging opening, a coherent progression, a satisfying close, conversational language, scene-specific visual keywords, and varied beat lengths where the target duration permits. Keep existing language, word-count, scene-count, and JSON validation contracts; avoid brittle automatic checks for subjective writing quality.
- Keep each scene's existing `visual_keyword` as the footage-search input. B-roll sourcing already avoids reusing a clip when an unused candidate is available, so focus this change on more concrete, narration-specific keywords rather than adding a second visual-planning format.
- Keep scene timing derived from each scene's synthesized voiceover. Vary the narration lengths to shape pacing, while the existing render stage continues to fit each clip to its narration and cut at scene boundaries. This is simpler and more reliable than introducing arbitrary fixed timings or a new transition system.
- Verify prompt requirements with focused unit tests and retain a human review of representative generated videos, since naturalness and editorial quality cannot be established by structural tests alone.

## Risks / Trade-offs

- [The language model may follow style guidance inconsistently] → Test the prompt contract and review generated examples across multiple topics and durations before tuning it.
- [More varied scene lengths may make some narration beats feel rushed] → Preserve the current target word rate and scene-duration range, and review short and longer examples.
- [Stock-footage availability may force generic or repeated clips] → Continue preferring distinct candidates and treat limited provider results as a known constraint rather than adding fragile search behavior.

## Migration Plan

No persisted data or API contract changes are needed. New runs use the revised prompt; saved scripts and resumed jobs retain their existing content. Rollback consists of reverting the prompt and related test changes.
