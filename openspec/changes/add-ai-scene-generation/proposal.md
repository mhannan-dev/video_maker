# Proposal

## Why

Stock footage and still-photo search cannot always find suitable visuals for a scene. Letting creators opt into AI-generated scene visuals gives them an alternative while preserving the current stock search and text-card fallbacks.

## What Changes

- Add an opt-in scene visual mode: stock search only, AI image fallback, or AI video fallback.
- Integrate Replicate predictions using configurable image and video model identifiers; default to Flux Schnell for images and Google Veo 3 for video.
- Download completed model outputs into the job workspace and render them as scene photos or videos.
- Expose the mode and provider readiness through the FastAPI options and job creation API, then add matching controls and source labels in the web studio.
- Keep missing credentials, model errors, and unsupported outputs on the existing deterministic photo/card fallback path with clear job logs.

## Capabilities

### New Capabilities
- `ai-scene-generation`: Opt-in AI image or video creation for scenes with reliable local storage, source provenance, and deterministic fallback behavior.

### Modified Capabilities
- None.

## Impact

- `fast_api/`: configuration, Replicate client, scene sourcing, pipeline CLI, API schemas/options/job runner, source records, tests, and documentation.
- `web/`: API types, job form, options display, tests, and documentation.
- Uses the existing `requests` dependency; no provider SDK is required. Adds `REPLICATE_API_TOKEN`, `REPLICATE_IMAGE_MODEL`, and `REPLICATE_VIDEO_MODEL` environment settings. Adds nullable model and generation-mode metadata to job source records through an additive migration; selected mode is captured with the existing job configuration.
