# Tasks

## 1. Public API clients and rights parsing

- [x] 1.1 Add bounded Wikimedia Commons video/photo search and result parsing, including dimensions, supported MIME, creator, source page and item license metadata; verify fixture tests cover valid, malformed, restricted and unknown-license results (`tests/test_open_media_providers.py`: 10 passed).
- [x] 1.2 Add bounded Internet Archive Advanced Search plus per-item metadata/file selection for video and photos; verify fixture tests cover supported formats, URL encoding, missing files, API errors and license allowlist behavior (`tests/test_open_media_providers.py`: 18 passed).
- [x] 1.3 Add shared license normalization and conservative commercial-use eligibility for recognized PD/CC0/CC BY/CC BY-SA licenses; verify tests reject NC, ND, unknown and missing rights and preserve required attribution fields (`tests/test_open_media_providers.py`: 10 passed).
- [x] 1.4 Document API endpoints, request bounds/User-Agent behavior and license eligibility rules in FastAPI provider documentation; verify the documented endpoints and policy match the implementation and specs (`fast_api/docs/open-stock-providers.md`; provider test suite 18 passed).

## 2. B-roll pipeline integration

- [x] 2.1 Add Commons and Internet Archive after the existing configured providers for video sourcing and after existing photo providers for photo fallback; verify standard-mode tests preserve current precedence and only use photos after video search has no eligible result (`tests/test_open_media_providers.py -k "standard or photo"`: 10 passed).
- [x] 2.2 Include both public providers in intelligent candidate pooling and existing ranking while enforcing minimum resolution and download validation; verify ranking, duplicate filtering and failed-download fallback tests pass (`tests/test_open_media_providers.py -k intelligent`: 5 passed; `tests/test_stock_search.py`: 20 passed).
- [x] 2.3 Persist item-specific provider identity, creator, page URL, license name/ID/URL and attribution in source records and generated credits without persisting direct media URLs; verify source/credits tests cover each provider and legacy records (`tests/test_open_media_providers.py -k "source or credits"`: 5 passed).
- [x] 2.4 Verify public API failures and empty results safely continue to the other providers, photo/text/AI fallbacks, and do not expose raw provider responses or URLs in logs; run focused provider and B-roll tests (`tests/test_open_media_providers.py tests/test_broll.py tests/test_stock_search.py`: 110 passed; malformed Archive payloads now return no candidates).

## 3. Integration verification

- [x] 3.1 Run the full FastAPI pytest suite and strict OpenSpec validation; record the passing test counts and validate the new change (full suite: 1179 passed, 27 deselected; `openspec validate add-open-media-search-providers --strict` and `openspec validate --all --strict`: passed).
