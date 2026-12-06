# Open stock media providers

The pipeline can search Wikimedia Commons and Internet Archive without API keys. It uses their public APIs, makes bounded keyword searches, and downloads an item only after that item has been selected for a scene. The providers are last in the video search order (after configured Pexels and Pixabay) and come after existing providers in photo fallback. They are available to standard and intelligent stock search.

## APIs and request limits

- Wikimedia Commons: `https://commons.wikimedia.org/w/api.php` (MediaWiki Action API). Requests are limited to 10 results per query and identify the client with a User-Agent.
- Internet Archive: `https://archive.org/advancedsearch.php` for at most 10 item identifiers, followed by `https://archive.org/metadata/{identifier}` for each candidate. Requests use the same timeout and identifying User-Agent.

Timeouts, errors, empty pages and malformed API payloads are treated as provider misses so the remaining providers and configured visual fallbacks can continue. Search does not mirror or bulk-download either library.

## Eligible file types and rights

Supported Commons video MIME types are WebM, MP4 and Ogg video; supported still image types are JPEG, PNG and WebP. Internet Archive files must use MP4, WebM, OGV/OGG, MOV or MKV for video, or JPEG, PNG or WebP for photos. Items also need a valid HTTPS source page and media URL, positive dimensions, and at least the configured minimum short-side resolution.

Rights checks are per item. The pipeline accepts explicit Public Domain/CC0 and CC BY or CC BY-SA 2.0, 2.5, 3.0 or 4.0 declarations. It rejects NonCommercial, NoDerivatives, missing, unknown and free-text-only rights. CC BY and CC BY-SA require creator and license attribution in the source record. Public Domain/CC0 attribution is requested when available. Do not interpret an API search result or a provider's public status as a license grant; verify the item page before publishing when rights are unclear.

## Attribution records

Selected items retain the provider, item ID, creator, source page, license name/ID/URL and attribution level. Direct media URLs are not written into durable source records. Existing Pexels, Pixabay and Unsplash behavior and credentials remain unchanged.
