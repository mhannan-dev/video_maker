# Default Generate Videos to Full HD

## Why

The rendering pipeline already uses 1080p by default, but the web options endpoint and create-job schema use 720p. Aligning these defaults gives Generate Videos the expected Full HD output whether they are created in the studio or through the API.

## What changes

- `/api/options` reports `1080p` as the default resolution for Generate Videos.
- A create-job request that omits `resolution` uses `1080p`.
- The web form continues to initialize its resolution from `/api/options`, so it selects Full HD automatically.
- 720p and 1440p remain available as explicit choices.

## Scope

This change updates `fast_api/` and documents the existing web behavior in `web/`. It does not change resolution presets, rendering dimensions, or existing jobs.
