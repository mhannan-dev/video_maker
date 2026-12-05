# Tasks

## 1. Settings and preflight

- [x] 1.1 Add `fallback_photos` and `fallback_cards` (bool, default true; add both to the boolean coercion set), plus `card_background` (`#1F2433`) and `card_text_color` (`#FFFFFF`), to `Settings` in `fast_api/pipeline/config.py`. Validate the colours as `#RRGGBB`, with an error naming the setting. Verify new `tests/test_config.py` cases: the defaults, `.env` overrides, `FALLBACK_CARDS=false`, and `CARD_BACKGROUND=navy` raising an error that names `CARD_BACKGROUND`.
- [x] 1.2 Document the four settings in `.env.example`, and mark `FALLBACK_KEYWORD` as "used only when FALLBACK_CARDS=false". Verify that `tests/test_config.py::test_env_example_matches_all_settings_fields` passes.
- [x] 1.3 Change preflight in `pipeline/cli.py` to require the libass subtitles filter when `subtitles_enabled or fallback_cards`, with a message naming libass. Verify `tests/test_cli.py`: cards on with subtitles off and no libass fails preflight, and cards off with subtitles off and no libass passes.

## 2. Sourcing: photos, tiers, cards

- [x] 2.1 Rename `Clip` to `Visual` with a `kind` field, and add `search_pexels_photos` / `search_pixabay_photos` with the endpoints, parameters, rendition-size rule and `safesearch` from design.md. Verify `tests/test_broll.py` with fixture JSON: the request parameters, orientation mapping, the Pexels rendition URL carrying a width or height of 1.5Ã— the output, Pixabay `largeImageURL`, ranking, and skipping malformed items.
- [x] 2.2 Rewrite `source_scene` to use the tier order from design.md (video kw â†’ photo kw â†’ video first word â†’ photo first word â†’ card; generic keyword tiers only when cards are off; duplicate queries skipped). Remove used-clip reuse. Verify `tests/test_broll.py` with mocked searches for each spec scenario:
  - a video was found
  - a photo is used before the broader video search
  - a text card is the last resort
  - cards on never search "nature"
  - cards off searches "nature", then fails
  - only used clips left gives a card
  - both settings off
- [x] 2.3 Update `source_broll` and `download()`:
  - Photos are saved to `clips/scene_NN.jpg`, and a non-`image/*` response is treated as unusable.
  - Card records are written per design.md (`provider: "generated"`, no file or licence).
  - Every record carries `kind`.
  - The per-scene INFO fallback lines and the "N of M scenes used text cards" WARNING are logged.

  Verify `tests/test_broll.py` asserts the `sources.json` contents for a mixed video/photo/card job, plus the log lines.
- [x] 2.4 Add `Workspace.visual(index)` and update `done("broll")` per design.md (a record without `kind` means video; card records need no file). Verify `tests/test_workspace.py`: a mixed workspace is done, a missing photo file is not done, and an old-format workspace is still done.

## 3. Render

- [x] 3.1 Move the font copy to `render/fonts` before pass 1. Add `photo_command(...)` (loop, scale to 1.5Ã—, crop, zoompan with four motions chosen by `index % 4`, `fps=settings.frame_rate`) and `card_command(...)` (lavfi `color` source plus `subtitles=render/card_NN.ass`), and a builder for `card_NN.ass` (PlayRes, centred style, colour conversion, fade, text cleaning, and the 60-character first-sentence rule). Dispatch on `Workspace.visual(index)` in `render_video`. Verify `tests/test_render.py`:
  - the argument lists for each kind
  - consecutive photo scenes get different motions
  - the `.ass` content, including `&H00BBGGRR` colours and removal of `{}\`
  - the text rule: a short sentence is kept whole, and the Bangla sample from the spec is cut to â‰¤ 60 characters ending with "â€¦"
  - video scenes are byte-identical to the current command
- [x] 3.2 Extend `tests/test_render_integration.py` (integration-marked, skipped without FFmpeg and libass) to render one video scene, one generated landscape photo in a vertical 720p job, and one Bangla text card. Verify with ffprobe that each segment and the output have the expected size, frame rate and duration. Verify that the photo segment's first and last frames differ (compare frame checksums), that the card segment's frames are not a single solid colour, and that the concat still uses stream copy. Run `pytest -m integration tests/test_render_integration.py` with FFmpeg on `PATH` and record the result and the render time. (Not verified: FFmpeg/libass are unavailable in this environment; all 15 integration cases skipped.)

## 4. Database and API

- [x] 4.1 Add Alembic migration `0003_add_source_kind` (`job_sources.kind`, `String(16)`, not null, server default `video`) and `JobSourceRecord.kind`. Store and return `kind` in `JobStore.replace_sources` / `sources()`. Verify `tests/api/test_db.py`: upgrade from `0002` keeps existing source rows with `kind` `video`, downgrade removes the column, and a mixed `sources.json` round-trips its kinds.
- [x] 4.2 Verify `GET /api/jobs/{id}/sources` returns `kind` for every record, as in design.md (card items have provider `generated` and no `file` or `license_url`), and that an older job reports `video`. Add the cases to `tests/api/test_api.py`, update the fake pipeline fixture so it can emit a card record, and verify that the full `pytest` run (from `fast_api/`) passes.

## 5. Web UI

- [x] 5.1 Add `kind` to `Source` in `web/lib/types.ts` and widen `provider` to include `"generated"`. Label rows in "Behind the footage" in `web/components/studio.tsx`: "Photo" for photos, and "Text card Â· no footage found" with no links for cards. Verify `web/tests/studio.test.tsx` cases for a video row, a photo row with a licence link, and a card row without links.
- [x] 5.2 Document the fallback order and the four settings in README.md, replacing the description of the generic fallback keyword. Verify by reading the diff.
- [x] 5.3 Verify that `npm test` (from PowerShell), `npm run lint`, `npm run build` and `npx playwright test` pass in `web/`. Report any failure that comes from outside this change rather than editing it.

## 6. Integration and review

- [x] 6.1 Run `openspec validate add-visual-fallbacks --strict` and verify that it passes.
- [x] 6.2 Add a one-line coordination note to the design.md of `add-clip-review` (photo and card records; a swap sets `kind: "video"`) and of `add-data-graphics` (share the libass text helper). Verify by reading both diffs.
- [ ] 6.3 Human review: in the real pipeline, run a topic whose keywords are known to be rare (for example a specific Bangladeshi local subject). Check that photo scenes move smoothly without jitter, that cards are readable and correctly shaped in Bangla and English, that no footage repeats, and that "Behind the footage" labels match what was rendered.
