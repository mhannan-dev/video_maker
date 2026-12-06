# Design

## Context

See proposal.md for motivation and `specs/open-media-search/spec.md` for the behavior contract. The FastAPI pipeline already represents stock videos and photos as `Visual` candidates, applies resolution checks and ranking, downloads only selected items, and records source pages and license URLs. Standard search tries configured providers in order; intelligent search pools and ranks their candidates. The provider registry and render source records are being extended by the active timeline-manifest change, so this change must preserve per-item license details without assuming a single license for an entire provider.

## Goals / Non-Goals

**Goals:**
- Add anonymous, bounded search for Commons and Internet Archive videos and still images.
- Reuse existing candidate ranking, download validation, photo rendering, and source/credits paths.
- Reject unclear rights before ranking; keep item-specific license/attribution metadata.
- Keep existing providers first and avoid new credentials or dependencies.

**Non-Goals:**
- Bulk catalog download, mirroring or indexing; import media only when a job selects it.
- Browser scraping or undocumented Pexels endpoints.
- A new web UI, HTTP route, provider setting, or database schema.
- Automatic legal judgment for arbitrary free-text rights statements.

## Decisions

### Use documented public APIs and bounded requests

- **Wikimedia Commons:** use the Commons MediaWiki Action API at `https://commons.wikimedia.org/w/api.php`, querying namespace 6 with generator search and `filetype:video` for moving footage. Request `imageinfo` URL, dimensions, MIME type and `extmetadata` (license, license URL, artist/creator, and usage terms). Search photos without the video filter. Limit each request to the existing candidate batch size, use the API's continuation only within that bound, and send an identifiable User-Agent with project/contact details.
- **Internet Archive:** use Advanced Search with `mediatype:movies` and the scene query to obtain a small number of identifiers; fetch each item's documented Metadata API JSON at `/metadata/{identifier}`. Select a supported video file or still image from its file list, construct the item download URL from the identifier and URL-encoded filename, and take rights/creator/title metadata from the item record. Do not crawl item pages or fetch every file.
- Reuse `requests` and existing provider timeouts. A provider error or invalid payload becomes an empty batch, as with existing providers.

### Require a conservative per-item commercial rights allowlist

Normalize known license URLs/names to stable IDs. Admit Public Domain/CC0, CC BY and CC BY-SA variants that explicitly permit commercial reuse; reject NonCommercial, NoDerivatives where the pipeline modifies/composes the work, unknown or absent rights, and vague custom text. For Commons, use file-level `LicenseShortName`, `LicenseUrl`, `Artist` and `UsageTerms`; for Internet Archive, inspect the item-level `licenseurl`/rights fields. Do not infer permission from the host, collection name or a missing restriction. Keep the original license URL/name and creator in the `Visual` and persisted source/credits record.

### Preserve current provider order and selection lifecycle

Append Commons and then Internet Archive after Pexels and Pixabay in video search, and after the existing photo providers for photo fallback. Standard mode keeps first-eligible provider behavior; intelligent mode pools all returned candidates and applies the existing weighted ranker. The Pexels/Pixabay video tier remains before photo fallback, and an open-provider photo is only used when the video tier has no eligible result. Download and validate only the selected candidate (or ranked retry candidate after a failed download), never the whole result set. Do not add the providers to cutaway sourcing in this change.

### Keep provenance item-specific

Extend candidate/source serialization to carry `license_name`, `license_url`, `license_id`, creator/author, source page URL, attribution level and provider/item identity. Do not rely only on the current provider-wide `LICENSE_URLS` mapping for Commons or Internet Archive. Keep direct media URLs out of durable source and candidate records, following current behavior.

## Risks / Trade-offs

- **[Rights metadata can be incomplete or user-entered]** → Require explicit recognized item-level terms and skip unknown items; retain provenance for review.
- **[Public API availability and rate limits vary]** → Keep requests bounded, identify the client, use timeouts, and treat outages as empty provider results.
- **[Commons media formats vary]** → Require supported MIME/container types and positive dimensions; let existing FFmpeg validation reject a corrupt selected file and continue ranked fallback.
- **[Internet Archive search may return non-stock documentary material]** → Require the known commercial license gate and use the existing contextual relevance ranking; no claim that a result is editorially suitable is made.
- **[License terms and API behavior may change]** → Keep license normalization explicit, test fixture variants, and document the source API/license links.

## Migration Plan

No database migration or setting migration is required. Add provider mappings and source metadata compatibly; legacy records without per-item license names remain readable. Rollback consists of removing the two providers from the ordered search chain; existing Pexels/Pixabay/Unsplash behavior remains available.
