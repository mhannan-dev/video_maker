# Proposal

## Why

The video pipeline currently relies on stock providers whose search results may require API credentials. Wikimedia Commons and Internet Archive have public discovery APIs that can broaden the available footage for the project's business, finance, trade and logistics topics. Their media has varied reuse terms, so the pipeline must inspect and retain each item's rights information instead of treating every result as free to use.

## What Changes

- Add bounded video and image search providers for Wikimedia Commons and Internet Archive to the FastAPI media pipeline.
- Make results available through the existing standard and intelligent stock-search flows, with existing providers retaining precedence and existing quality ranking applied across candidates.
- Require usable media URLs, minimum resolution, and a known commercial-use license before selecting a result; preserve creator, source page, license name/URL, and attribution requirements in provenance and credits.
- Treat unavailable, malformed, or rights-unclear results as provider misses; keep provider requests bounded and send an identifying User-Agent where required.
- Add mocked API tests and provider documentation. No new web route or backend setting is required.

## Capabilities

### New Capabilities
- `open-media-search`: Search Wikimedia Commons and Internet Archive for video and image assets, apply technical and rights eligibility checks, and preserve source/license attribution.

### Modified Capabilities
- None.

## Impact

- **Folders:** `fast_api/` only (provider clients, sourcing/provenance, tests, and documentation).
- **External services:** Wikimedia Commons MediaWiki API and Internet Archive search/metadata APIs; no API keys are needed.
- **Dependencies:** Reuse the existing HTTP client; no new Python dependency is planned.
- **Web/API contract:** No route or request/response changes. Existing video/photo fallback and candidate ranking flows consume the additional providers.
- **Rights:** Search results are not automatically reusable. Only items whose returned license/rights metadata passes an explicit commercial-use allowlist can be selected; unclear cases are skipped.
