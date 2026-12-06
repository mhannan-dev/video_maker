# Add advisory script quality hints

## Why

The Studio supports AI drafted scripts, pasted scripts split into scenes, and scene-specific creator footage, but creators get no feedback when narration pacing or visual keywords may produce weak footage. Add non-blocking, rule-based guidance before rendering.

## What changes

- FastAPI returns advisory hints alongside draft and split scripts and exposes an authenticated, CSRF-protected script-check endpoint for live edits.
- Rules use the existing Bengali and English speaking rates, scene timing limits, and local footage search. They cover pacing, total duration, visual keyword quality and repetition, local matches, and Bengali digits.
- The web Studio displays hints beside the relevant scene fields, summarizes warning tips, checks edited scenes with debounce, and keeps video creation available while hints are present.
- The Bangla guide gains practical script-writing advice.

## Scope

Only `fast_api/` and `web/` change. Hints are advisory; they do not rewrite creator narration, require an AI key, block rendering, or trigger online media search.
