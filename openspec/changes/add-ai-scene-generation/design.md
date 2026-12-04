# Design

## Context

See proposal.md - Why. The Phase 1 path is the Python pipeline and FastAPI reference backend plus the Next.js studio. Visual source records already distinguish video, photo, and text-card items; rendering and job source APIs already consume these records.

## Goals / Non-Goals

**Goals:**
- Run Replicate image or video predictions only for unmatched scenes when the creator opts in.
- Keep model/provider choices configurable, credentials server-side, output files local, and fallback behavior deterministic.
- Keep generated footage silent and use existing photo/video rendering paths.
- Bound provider usage to at most three generated scenes per job by default, with an environment override.

**Non-Goals:**
- User-uploaded model credentials, reference-image generation, prompt editing, regeneration UI, provider billing estimates, or a new job-queue service.
- Replacing stock search, the script/image prompt generation model, narration, or music.
- Changes to frozen APIs.

## Decisions

### Use Replicate's official-model HTTP API

Use the existing `requests` dependency against `POST /v1/models/{owner}/{name}/predictions`, then poll the returned prediction URL until success/failure or a bounded timeout. Split and validate model IDs as `owner/name`; allow only the `api.replicate.com` API host. Keep token/model values in environment configuration and redact authorization data from all exception/log output. The API's `Prefer: wait=60` can reduce polling for quick models, but polling remains necessary for long video jobs. No webhook is needed because generation runs inside the existing background job worker.

Alternatives considered: Replicate's SDK adds a dependency without adding required behavior; direct calls to individual image/video vendors couple settings and code to multiple credentials. Replicate keeps one token and lets operators configure model IDs.

Default models: `black-forest-labs/flux-schnell` for images and `google/veo-3.1-fast` for video. Image input includes prompt, canvas aspect ratio, one output, and WebP output. Video input includes prompt, canvas aspect ratio, eight-second duration, and disabled generated audio. Output is trimmed/scaled through the existing video render normalization. Model IDs remain environment-configurable because provider catalog and model support can change.

### Preserve deterministic source order and bound usage

Keep current video/photo stock tiers first. If no unique usable stock visual is found, try the selected AI mode, then create a text card when enabled; if cards are disabled, keep existing generic keyword search/error behavior. Attempt generation for no more than `AI_MAX_SCENES` unmatched scenes per job (default `3`). This bounds automatic provider calls without changing stock results or introducing generation costs for ordinary jobs.

For image mode, emit the existing photo source kind with `provider: "replicate"` and model metadata; for video mode, emit video kind with the same provider metadata. Add no fabricated license or source URL. UI displays `AI image · <model>` or `AI video · <model>` and does not show stock license links.

### Validate and retain output before recording it

Accept only HTTPS URLs from `replicate.delivery` (including subdomains), stream downloads with a size bound, verify content type and non-empty body, then store in `clips/scene_NN.jpg` or `.mp4` atomically. The provider may expire output URLs, so download immediately after success. A failed prediction/download must not leave a valid sources manifest or mark B-roll complete. Video output audio is stripped during the existing scene normalization. Provider timeout defaults to 15 minutes; status polling uses bounded backoff and raises a safe error on terminal failure.

### API contract remains additive and backward-compatible

- `GET /api/options` remains `200`; add `visual_generation: { modes: ["off", "image", "video"], default: "off", configured: boolean, image_model: string, video_model: string, max_scenes: integer }`. Never return a token.
- `POST /api/jobs` remains `202` for a valid request; add optional `visual_generation_mode: "off" | "image" | "video"`, defaulting to `off`. Persist it with job parameters and pass it through to the CLI.
- `GET /api/jobs/{id}/sources` remains `200`; generated sources use existing `kind` and `provider` fields and add optional `model` and `generation_mode`. Nullable columns preserve this metadata in database-backed history; existing rows migrate with null values.
- The web app sends requests only through `web/lib/api.ts` and the existing `/api` proxy.

Add nullable `model` and `generation_mode` columns to `job_sources` in a forward-only Alembic migration. Job parameters already support JSON fields, so no `jobs` table migration is needed. CLI-only use reads the same environment settings.

### Keep mode visible but do not block fallback

The studio exposes all modes and indicates when the provider is not configured; selecting a mode never guarantees success. At runtime, absent configuration and provider errors produce a warning without secrets and continue to the next configured fallback. The user-visible UI copy must mention that generated scenes can incur charges from the configured provider and that the three-scene default limit applies.

## Risks / Trade-offs

- **[Provider latency can make a job slow]** → Generate only unmatched scenes, poll with a deadline, and cap generated scenes per job.
- **[Model identifiers/input schemas may change]** → Keep model IDs configurable, cover request construction with fixtures, and fail into normal fallback.
- **[Remote output URLs can target unsafe destinations or expire]** → Restrict URL hosts, require HTTPS, bound downloads, and download immediately.
- **[Generated output may be unsuitable]** → Validate media type and probe video; on invalid output continue to cards or the existing no-result error.
- **[Video generation may include unwanted sound]** → Request `generate_audio: false` and strip source audio during normalization.
- **[Provider errors may contain credentials or request details]** → Never log request headers/bodies; sanitize and redact response errors.

## Migration Plan

1. Add optional environment settings, the additive source-metadata migration, and API fields with defaults that preserve stock-only behavior.
2. Deploy FastAPI and web together; set a server-side Replicate token before enabling generated modes in the UI.
3. Existing jobs default to stock-only and existing source records need no migration.
4. Roll back by setting `VISUAL_GENERATION_MODE=off` for CLI jobs or redeploying prior code; stored generated files remain ordinary workspace artifacts and can be removed with normal retention cleanup.

## Open Questions

None. Model IDs, poll timeout, and per-job generation cap are specified defaults with environment overrides where appropriate.
